import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

try:
    from materialize_ownership_d1 import stage_chunks, stage_statements
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required by the materializer module") from error

from plan_ownership_d1_transition import plan_transitions
from verify_ownership_d1_readback import readback_queries, verify_readback, verify_staging_identity


class D1OwnershipReleaseRehearsal(unittest.TestCase):
    def test_page_indexes_preserve_keyset_results_and_avoid_temporary_sort(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        fixtures = ROOT / "ownership-pilot"
        for script in (ROOT / "scripts" / "ownership_d1_pilot.sql", fixtures / "stage-release.sql",
                       fixtures / "stage-positions.sql", fixtures / "expanded-20261219" / "stage.sql"):
            db.executescript(script.read_text())
        release = "expanded-20261219-89fa457013ac"
        fund = db.execute("SELECT reporter_id FROM ownership_positions WHERE release_id=? AND lane='fund' LIMIT 1",
                          (release,)).fetchone()[0]
        pages = []
        for selector, key, index in (("security_id", "cusip:49271V100", "ownership_issuer_page"),
                                     ("reporter_id", fund, "ownership_reporter_page")):
            scope = (f"SELECT accession,source_row,shares,value_usd,source_url FROM ownership_positions "
                     f"WHERE release_id=? AND lane=? AND {selector}=? AND report_period=?")
            order = " ORDER BY accession,source_row LIMIT ?"
            params = (release, "fund", key, "2026-09-30")
            first = db.execute(scope + order, (*params, 2)).fetchall()
            self.assertEqual(len(first), 2)
            cursor = first[-1][:2]
            continuation = scope + " AND (accession,source_row) > (?,?)" + order
            remainder = db.execute(continuation, (*params, *cursor, 2)).fetchall()
            self.assertTrue(remainder)
            pages.extend(((scope + order, (*params, 2), first, index),
                          (continuation, (*params, *cursor, 2), remainder, index)))

        migration = (ROOT / "scripts" / "ownership_d1_page_indexes.sql").read_text()
        for _ in range(2):
            db.executescript(migration)
        self.assertEqual(db.execute("SELECT count(*) FROM ownership_positions").fetchone(), (58,))
        for query, bindings, expected, index in pages:
            with self.subTest(index=index, continuation=len(bindings) > 5):
                self.assertEqual(db.execute(query, bindings).fetchall(), expected)
                plan = " ".join(row[3] for row in db.execute("EXPLAIN QUERY PLAN " + query, bindings))
                self.assertIn(index, plan)
                self.assertNotIn("TEMP B-TREE", plan)

    def test_interrupted_candidate_readback_activation_and_durable_rollback(self):
        baseline = "expanded-20261219-89fa457013ac"
        retained = "pilot-20261219-07dcc223a7ab"
        published = ROOT / "ownership-pilot" / "expanded-20261219"
        data = (published / "audit.json").read_bytes()
        source = json.loads(data)
        audit = {
            "period": source["period"], "release_date": "2026-12-19",
            "manifest_sha256": hashlib.sha256(data).hexdigest(),
            "rows": source["rows"],
            "coverage": {"firm:NVDA": 5, "fund:NVDA": 8, "firm:KDP": 1,
                         "fund:KDP": 8, "firm:AAPL": 6, "fund:AAPL": 8},
        }
        pin = hashlib.sha256(json.dumps(audit, sort_keys=True).encode()).hexdigest()
        candidate = "canonical-" + pin
        with TemporaryDirectory() as temp:
            db = sqlite3.connect(Path(temp) / "rehearsal.sqlite")
            self.addCleanup(db.close)
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            for path in (ROOT / "scripts" / "ownership_d1_pilot.sql",
                         ROOT / "ownership-pilot" / "stage-release.sql",
                         ROOT / "ownership-pilot" / "stage-positions.sql", published / "stage.sql"):
                db.executescript(path.read_text())
            db.execute("UPDATE ownership_releases SET status='retired' WHERE release_id=?", (retained,))
            db.execute("UPDATE ownership_releases SET status='active' WHERE release_id=?", (baseline,))
            db.commit()

            def readback(phase="staged"):
                queries = readback_queries(candidate, audit, 5, retained=(baseline, source), phase=phase)
                observed = [{"success": True, "results": [dict(row) for row in db.execute(query)]}
                            for query in queries]
                return verify_readback(audit, pin, baseline, observed, 5, retained_audit=source, phase=phase)

            def active():
                return db.execute("SELECT release_id FROM ownership_releases WHERE status='active'").fetchone()[0]

            def positions():
                return [tuple(row) for row in db.execute(
                    "SELECT * FROM ownership_positions ORDER BY release_id, lane, accession, source_row"
                )]

            def apply(statements):
                with db:
                    db.execute("BEGIN")
                    for statement in statements:
                        db.execute(statement["sql"], statement["params"]).fetchall()

            before = positions()
            self.assertEqual(len(before), 58)
            chunks = list(stage_chunks(stage_statements(audit, candidate, pin), 4096))
            db.executescript(chunks[0].decode())
            with self.assertRaisesRegex(ValueError, "staged positions differ"):
                readback()
            self.assertEqual(active(), baseline)
            for chunk in chunks + chunks:
                db.executescript(chunk.decode())
            receipt = readback()
            self.assertEqual(receipt["verified_rows"], 36)
            self.assertEqual(receipt["verified_retained_rows"], 36)
            queries = readback_queries(candidate, audit, 5, retained=(baseline, source))
            reordered = [{"success": True, "results": [dict(row) for row in db.execute(query)]}
                         for query in queries]
            # The two sets of position signatures match, so a replay must still fail on the release ID.
            reordered[-9:-1] = reordered[1:9]
            with self.assertRaisesRegex(ValueError, "retained readback page 1 belongs to another release"):
                verify_readback(audit, pin, baseline, reordered, 5, retained_audit=source)
            self.assertEqual(sum(receipt["coverage"].values()), 36)
            staged = positions()
            self.assertEqual(len(staged), 94)
            self.assertEqual([row for row in staged if row[0] != candidate], before)

            for label, release in (("staged", candidate), ("retained", baseline)):
                # A same-count mutation in either generation invalidates the receipt.
                db.execute("SAVEPOINT altered")
                db.execute("UPDATE ownership_positions SET value_usd='0' WHERE release_id=?", (release,))
                with self.assertRaisesRegex(ValueError, label + " positions differ"):
                    readback()
                db.execute("ROLLBACK TO altered")
                db.execute("RELEASE altered")

            plan = plan_transitions(
                receipt, candidate_rows=audit["rows"], retained_rows=source["rows"],
                candidate_dates=(audit["period"], audit["release_date"]), retained_dates=(source["period"], None),
            )
            for column, audited_value in (("report_period", audit["period"]), ("published_at", audit["release_date"])):
                with db:
                    db.execute(f"UPDATE ownership_releases SET {column}='2026-06-30' WHERE release_id=?", (candidate,))
                with self.assertRaisesRegex(sqlite3.OperationalError, "malformed JSON"):
                    apply(plan["activate"])
                self.assertEqual(active(), baseline)
                with db:
                    db.execute(f"UPDATE ownership_releases SET {column}=? WHERE release_id=?",
                               (audited_value, candidate))

            def alter_one(release):
                row = db.execute(
                    "SELECT rowid, value_usd FROM ownership_positions WHERE release_id=? LIMIT 1", (release,)
                ).fetchone()
                with db:
                    db.execute("UPDATE ownership_positions SET value_usd='0' WHERE rowid=?", (row[0],))
                return row

            def restore(row):
                with db:
                    db.execute("UPDATE ownership_positions SET value_usd=? WHERE rowid=?", (row[1], row[0]))

            for release in (candidate, baseline):
                old = alter_one(release)
                with self.assertRaisesRegex(sqlite3.OperationalError, "malformed JSON"):
                    apply(plan["activate"])
                self.assertEqual(active(), baseline)
                restore(old)

            apply(plan["activate"])
            self.assertEqual(active(), candidate)
            activated = readback("activated")
            self.assertEqual(activated["verified_rows"], 36)
            self.assertEqual(activated["verified_retained_rows"], 36)
            retained_pin = hashlib.sha256(data).hexdigest()
            receipt["reviewed_retained_audit_sha256"] = retained_pin
            activated["reviewed_retained_audit_sha256"] = retained_pin
            verify_staging_identity(activated, receipt)
            for column in ("source_database_sha256", "audit_sha256"):
                old_pin = db.execute(f"SELECT {column} FROM ownership_releases WHERE release_id=?", (baseline,)).fetchone()[0]
                with db:
                    db.execute(f"UPDATE ownership_releases SET {column}=? WHERE release_id=?",
                               ("f" * 64, baseline))
                observed = readback("activated")
                observed["reviewed_retained_audit_sha256"] = retained_pin
                with self.assertRaisesRegex(ValueError, f"differs from staging receipt: retained_{column}"):
                    verify_staging_identity(observed, receipt)
                with db:
                    db.execute(f"UPDATE ownership_releases SET {column}=? WHERE release_id=?", (old_pin, baseline))
            with self.assertRaisesRegex(ValueError, "staging readback receipt"):
                plan_transitions(readback("activated"))
            with self.assertRaisesRegex(ValueError, "active release does not match"):
                readback("rolled-back")
            old = alter_one(baseline)
            with self.assertRaisesRegex(sqlite3.OperationalError, "malformed JSON"):
                apply(plan["rollback"])
            self.assertEqual(active(), candidate)
            restore(old)

            damaged = tuple(db.execute(
                "SELECT * FROM ownership_positions WHERE release_id=? LIMIT 1", (candidate,)
            ).fetchone())
            with db:
                db.execute(
                    "DELETE FROM ownership_positions WHERE release_id=? AND lane=? AND accession=? AND source_row=?",
                    (damaged[0], damaged[1], damaged[8], damaged[9]),
                )
            self.assertEqual(len(positions()), len(staged) - 1)
            with db:
                db.execute("UPDATE ownership_releases SET report_period='2026-06-30' WHERE release_id=?", (baseline,))
            with self.assertRaisesRegex(sqlite3.OperationalError, "malformed JSON"):
                apply(plan["rollback"])
            self.assertEqual(active(), candidate)
            with db:
                db.execute("UPDATE ownership_releases SET report_period=? WHERE release_id=?",
                           (source["period"], baseline))
                db.execute("UPDATE ownership_releases SET report_period='2026-06-30' WHERE release_id=?", (candidate,))
            apply(plan["rollback"])
            self.assertEqual(active(), baseline)
            restored = readback("rolled-back")
            restored["reviewed_retained_audit_sha256"] = retained_pin
            verify_staging_identity(restored, receipt)
            with self.assertRaisesRegex(ValueError, "expected a staging receipt"):
                verify_staging_identity(restored, activated)
            self.assertEqual(restored["active_release_id"], baseline)
            self.assertEqual(restored["verified_retained_rows"], 36)
            self.assertNotIn("verified_rows", restored)
            self.assertEqual([row for row in positions() if row[0] == baseline],
                             [row for row in before if row[0] == baseline])
            self.assertEqual(len(positions()), len(staged) - 1)
            with db:
                db.execute("INSERT INTO ownership_positions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", damaged)
            db.close()
            db = sqlite3.connect(Path(temp) / "rehearsal.sqlite")
            self.addCleanup(db.close)
            self.assertEqual(active(), baseline)
            self.assertEqual(positions(), staged)
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
