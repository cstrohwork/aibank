from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from plan_ownership_d1_transition import plan_transitions, plan_verified_transitions
from verify_ownership_d1_readback import POSITION_COLUMNS, TICKER_BY_SECURITY, readback_queries, verify_readback


class OwnershipD1TransitionTests(unittest.TestCase):
    def setUp(self):
        self.active = "pilot-20261219-07dcc223a7ab"
        self.candidate = "canonical-" + "a" * 64
        self.receipt = {
            "audit_sha256": "a" * 64, "release_id": self.candidate,
            "retained_release_id": self.active, "verified_rows": 36,
            "verified_retained_rows": 22,
            "source_database_sha256": "b" * 64,
            "retained_audit_sha256": "c" * 64, "retained_source_database_sha256": "d" * 64,
            "coverage": {"firm:NVDA": 5, "fund:NVDA": 8, "firm:KDP": 1,
                         "fund:KDP": 8, "firm:AAPL": 6, "fund:AAPL": 8},
        }
        self.plan = plan_transitions(self.receipt)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE ownership_releases (
                release_id TEXT PRIMARY KEY,
                status TEXT CHECK (status IN ('active', 'staged', 'retired')),
                audit_sha256 TEXT NOT NULL, source_database_sha256 TEXT NOT NULL
            );
            CREATE UNIQUE INDEX sole_active ON ownership_releases(status) WHERE status='active';
            CREATE TABLE ownership_positions (release_id TEXT, source_row INTEGER,
                PRIMARY KEY (release_id, source_row));
        """)
        self.db.executemany("INSERT INTO ownership_releases VALUES (?, ?, ?, ?)", [
            (self.active, "active", "c" * 64, "d" * 64),
            (self.candidate, "staged", "a" * 64, "b" * 64),
        ])
        self.db.executemany("INSERT INTO ownership_positions VALUES (?, ?)",
                            [(release, i) for release, count in ((self.active, 22), (self.candidate, 36))
                             for i in range(1, count + 1)])
        self.db.commit()

    def batch(self, name):
        # SQLite transaction models the single atomic D1 batch.
        with self.db:
            self.db.execute("BEGIN")
            for statement in self.plan[name]:
                self.db.execute(statement["sql"], statement["params"]).fetchall()

    def current(self):
        return self.db.execute("SELECT release_id FROM ownership_releases WHERE status='active'").fetchall()

    def test_activate_and_roll_back_without_mutating_positions(self):
        before = self.db.execute("SELECT * FROM ownership_positions ORDER BY 1, 2").fetchall()
        self.batch("activate")
        self.assertEqual(self.current(), [(self.candidate,)])
        with self.assertRaisesRegex(sqlite3.OperationalError, "malformed JSON"):
            self.batch("activate")
        self.assertEqual(self.current(), [(self.candidate,)])
        self.batch("rollback")
        self.assertEqual(self.current(), [(self.active,)])
        self.assertEqual(self.db.execute("SELECT * FROM ownership_positions ORDER BY 1, 2").fetchall(), before)

    def test_incomplete_stage_leaves_prior_release_active(self):
        with self.db:
            self.db.execute("DELETE FROM ownership_positions WHERE release_id=? AND source_row=36",
                            (self.candidate,))
        with self.assertRaisesRegex(sqlite3.OperationalError, "malformed JSON"):
            self.batch("activate")
        self.assertEqual(self.current(), [(self.active,)])

    def test_older_period_cannot_activate_but_a_new_period_can_roll_back(self):
        june = ("2026-06-30", "2026-12-19")
        september = ("2026-09-30", "2026-12-19")
        with self.assertRaisesRegex(ValueError, "report period predates the current release"):
            plan_transitions(self.receipt, candidate_dates=june, retained_dates=september)
        self.assertEqual(self.current(), [(self.active,)])

        self.db.execute("ALTER TABLE ownership_releases ADD COLUMN report_period TEXT")
        self.db.execute("ALTER TABLE ownership_releases ADD COLUMN published_at TEXT")
        self.db.executemany("UPDATE ownership_releases SET report_period=?, published_at=? WHERE release_id=?",
                            [(*june, self.active), (*september, self.candidate)])
        self.db.commit()
        self.plan = plan_transitions(self.receipt, candidate_dates=september, retained_dates=june)
        self.batch("activate")
        self.assertEqual(self.current(), [(self.candidate,)])
        self.batch("rollback")
        self.assertEqual(self.current(), [(self.active,)])
        self.assertEqual(self.db.execute("SELECT report_period FROM ownership_releases WHERE status='active'").fetchone(),
                         (june[0],))

    def test_same_period_historical_cutoff_can_stage_but_cannot_activate(self):
        for cutoff_field in ("filed_through", "known_through"):
            with self.subTest(cutoff=cutoff_field):
                self.assert_same_period_historical_cutoff_stays_staged(cutoff_field)

    def assert_same_period_historical_cutoff_stays_staged(self, cutoff_field):
        retained_id = "expanded-20261219-89fa457013ac"
        fixture = ROOT / "ownership-pilot" / "expanded-20261219"
        retained_path = fixture / "audit.json"
        retained_bytes = retained_path.read_bytes()
        retained = json.loads(retained_bytes)
        retained_pin = hashlib.sha256(retained_bytes).hexdigest()
        cutoff = "2026-11-20"
        rows = [row for row in retained["rows"] if row[9] <= cutoff]
        coverage = {}
        for lane, security, *_ in rows:
            key = f"{lane}:{TICKER_BY_SECURITY[security]}"
            coverage[key] = coverage.get(key, 0) + 1
        audit = {"period": retained["period"], "release_date": "2026-12-19",
                 cutoff_field: cutoff, "manifest_sha256": retained_pin,
                 "rows": rows, "coverage": coverage}
        if cutoff_field == "known_through":
            audit["accepted_at_epoch_us"] = {
                row[7]: int(datetime.fromisoformat(row[9] + "T18:00:00").replace(
                    tzinfo=timezone.utc).timestamp()) * 1_000_000 for row in rows
            }
            audit["missing_acceptance_source_rows"] = dict.fromkeys(coverage, 0)
        payload = json.dumps(audit, sort_keys=True).encode()
        pin = hashlib.sha256(payload).hexdigest()
        release_id = "canonical-" + pin

        with TemporaryDirectory() as tmp:
            audit_path = Path(tmp) / "historical-audit.json"
            audit_path.write_bytes(payload)
            db = sqlite3.connect(":memory:")
            self.addCleanup(db.close)
            db.row_factory = sqlite3.Row
            db.executescript((ROOT / "scripts" / "ownership_d1_pilot.sql").read_text())
            db.executescript((fixture / "stage.sql").read_text())
            db.execute("UPDATE ownership_releases SET status='active' WHERE release_id=?", (retained_id,))
            db.execute("INSERT INTO ownership_releases VALUES (?,?,?,?,?,'staged')",
                       (release_id, retained_pin, pin, audit["period"], audit["release_date"]))
            columns = ", ".join(POSITION_COLUMNS)
            db.execute(f"INSERT INTO ownership_positions SELECT ?, {columns} FROM ownership_positions "
                       "WHERE release_id=? AND filing_date<=?", (release_id, retained_id, cutoff))
            queries = readback_queries(release_id, audit, 5, retained=(retained_id, retained))
            results = [{"success": True, "results": [dict(row) for row in db.execute(sql)]} for sql in queries]
            receipt = verify_readback(audit, pin, retained_id, results, 5, retained_audit=retained)
            self.assertEqual((receipt["verified_rows"], receipt["verified_retained_rows"]), (21, 36))
            receipt["reviewed_retained_audit_sha256"] = retained_pin

            with patch("plan_ownership_d1_transition.verify_pinned_originals", return_value={}) as originals:
                with self.assertRaisesRegex(ValueError, "historical cutoff"):
                    plan_verified_transitions(receipt, audit_path, pin, retained_path, retained_pin, [])
                originals.assert_not_called()
            self.assertEqual(db.execute("SELECT release_id FROM ownership_releases WHERE status='active'")
                             .fetchone()[0], retained_id)

    def test_declared_zero_in_an_active_lane_requires_an_exact_review(self):
        retained_path = ROOT / "ownership-pilot" / "expanded-20261219" / "audit.json"
        retained_bytes = retained_path.read_bytes()
        retained = json.loads(retained_bytes)
        retained_pin = hashlib.sha256(retained_bytes).hexdigest()
        emptied = "firm:KDP"

        def scope(row):
            lane, security, *_ = row
            return f"{lane}:{TICKER_BY_SECURITY[security]}"

        rows = [row for row in retained["rows"] if scope(row) != emptied]
        coverage = dict(Counter(map(scope, rows)))
        coverage.update({emptied: 0, "fund:SPGI": 0})
        audit = {"period": retained["period"], "release_date": "2026-12-22",
                 "manifest_sha256": "b" * 64, "rows": rows, "coverage": coverage}
        payload = json.dumps(audit).encode()
        pin = hashlib.sha256(payload).hexdigest()
        readback = {
            **self.receipt, "audit_sha256": pin, "release_id": "canonical-" + pin,
            "retained_release_id": "expanded-20261219-89fa457013ac",
            "verified_rows": len(rows), "verified_retained_rows": len(retained["rows"]),
            "reviewed_retained_audit_sha256": retained_pin, "coverage": coverage,
        }
        with TemporaryDirectory() as tmp:
            candidate = Path(tmp) / "audit.json"
            candidate.write_bytes(payload)

            def plan(*reviewed):
                return plan_verified_transitions(readback, candidate, pin, retained_path, retained_pin, [],
                                                 reviewed_empty_scopes=reviewed)

            with patch("plan_ownership_d1_transition.verify_pinned_originals", return_value={}) as originals:
                with self.assertRaisesRegex(ValueError, "empties active ownership scopes without review: firm:KDP"):
                    plan()
                for unrelated in ("fund:KDP", "fund:SPGI"):
                    with self.subTest(scope=unrelated), self.assertRaisesRegex(ValueError, "not newly empty"):
                        plan(emptied, unrelated)
                originals.assert_not_called()
                verified = plan(emptied)
                originals.assert_called_once()
        self.assertEqual(verified["issuer_lane_coverage"]["retained"][emptied], 1)
        self.assertEqual(verified["issuer_lane_coverage"]["candidate"][emptied], 0)
        self.assertEqual(verified["issuer_lane_coverage"]["reviewed_empty_scopes"], [emptied])
        self.assertTrue(verified["rollback"])

    def test_postcondition_rolls_back_failed_second_update(self):
        self.db.executescript("""
            CREATE TRIGGER skip_stage_activation BEFORE UPDATE ON ownership_releases
            WHEN OLD.status='staged' AND NEW.status='active'
            BEGIN SELECT RAISE(IGNORE); END;
        """)
        with self.assertRaisesRegex(sqlite3.OperationalError, "malformed JSON"):
            self.batch("activate")
        self.assertEqual(self.current(), [(self.active,)])

    def test_activation_requires_rollback_rows_but_rollback_tolerates_candidate_row_count_drift(self):
        with self.db:
            self.db.execute("DELETE FROM ownership_positions WHERE release_id=? AND source_row=22",
                            (self.active,))
        with self.assertRaisesRegex(sqlite3.OperationalError, "malformed JSON"):
            self.batch("activate")
        self.assertEqual(self.current(), [(self.active,)])
        with self.db:
            self.db.execute("INSERT INTO ownership_positions VALUES (?, 22)", (self.active,))
        self.batch("activate")
        with self.db:
            self.db.execute("DELETE FROM ownership_positions WHERE release_id=? AND source_row=36",
                            (self.candidate,))
        self.batch("rollback")
        self.assertEqual(self.current(), [(self.active,)])
        self.assertEqual(self.db.execute("SELECT count(*) FROM ownership_positions WHERE release_id=?",
                                         (self.active,)).fetchone(), (22,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM ownership_positions WHERE release_id=?",
                                         (self.candidate,)).fetchone(), (35,))

    def test_incomplete_retained_release_leaves_candidate_active(self):
        self.batch("activate")
        with self.db:
            self.db.execute("DELETE FROM ownership_positions WHERE release_id=? AND source_row=22",
                            (self.active,))
        with self.assertRaisesRegex(sqlite3.OperationalError, "malformed JSON"):
            self.batch("rollback")
        self.assertEqual(self.current(), [(self.candidate,)])

    def test_rejects_a_receipt_with_inconsistent_pins_or_coverage(self):
        for fields in ({"audit_sha256": "b" * 64}, {"verified_rows": 35},
                       {"retained_release_id": self.candidate}, {"retained_audit_sha256": ""},
                       {"verified_retained_rows": None}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                plan_transitions({**self.receipt, **fields})

    def test_rejects_candidate_provenance_drift_at_same_count(self):
        with self.db:
            self.db.execute("UPDATE ownership_releases SET source_database_sha256=? WHERE release_id=?",
                            ("e" * 64, self.candidate))
        with self.assertRaisesRegex(sqlite3.OperationalError, "malformed JSON"):
            self.batch("activate")
        self.assertEqual(self.current(), [(self.active,)])

    def test_rejects_retained_provenance_drift_before_rollback(self):
        self.batch("activate")
        with self.db:
            self.db.execute("UPDATE ownership_releases SET audit_sha256=? WHERE release_id=?",
                            ("e" * 64, self.active))
        with self.assertRaisesRegex(sqlite3.OperationalError, "malformed JSON"):
            self.batch("rollback")
        self.assertEqual(self.current(), [(self.candidate,)])
