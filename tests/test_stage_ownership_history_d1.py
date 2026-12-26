from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
try:
    from materialize_ownership_d1 import materialize
    from ownership_store import export_snapshot, load_filing, open_store
    from stage_ownership_history_d1 import stage
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for historical ownership fixtures") from error


class HistorySidecarTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.period = date(2026, 3, 31)
        self.snapshot = self.root / "snapshot"
        with open_store(":memory:") as db:
            for day, acceptance, form, suffix, value in (
                ("2026-05-27", "2026-05-27T20:30:00.123456+00:00", "13F-HR", "000001", "64"),
                ("2026-08-05", "2026-08-05T13:02:00+00:00", "13F-HR/A", "000002", "72"),
            ):
                accession = "0000000123-26-" + suffix
                document = {
                    "accession": accession, "form": form, "report_date": self.period.isoformat(),
                    "filing_date": day, "accepted_at": acceptance, "manager_cik": "0000000123",
                    "manager_name": "History fixture", "amendment_type": "RESTATEMENT",
                    "source": f"https://www.sec.gov/Archives/edgar/data/123/{accession}.txt",
                    "holdings": [{"cusip": "49271V100", "class": "COM", "shares": value,
                                  "value_usd": "340", "share_type": "SH", "issuer": "KDP"}],
                }
                load_filing(db, document, sha256(accession.encode()).hexdigest())
            db.execute("INSERT INTO entities VALUES ('cik:0001418135')")
            db.execute("""
                INSERT INTO issuer_observations VALUES
                    ('cusip:49271V100','cik:0001418135',DATE '2026-04-01','fixture','observed_mapping_only')
            """)
            export_snapshot(db, self.snapshot)
        self.source = sha256((self.snapshot / "manifest.json").read_bytes()).hexdigest()

    def create_stage(self, label, cutoff):
        output = self.root / label
        audit = materialize(self.snapshot, self.source, output, period=self.period,
                            release_date=cutoff, known_through=cutoff,
                            tickers=["KDP"], max_rows=10, max_chunk_bytes=80_000)
        return output, audit["audit_sha256"]

    def test_disabled_replay_preserves_original_and_amended_dates(self):
        before, early = self.create_stage("before", date(2026, 5, 27))
        after, late = self.create_stage("after", date(2026, 8, 5))
        with sqlite3.connect(":memory:") as db:
            for schema in ("ownership_d1_pilot.sql", "ownership_d1_history.sql"):
                db.executescript((ROOT / "scripts" / schema).read_text())
            for folder, pin, view in [(before, early, "knowledge_as_of"), (after, late, "latest_restated")]:
                out = self.root / view
                receipt = stage(self.snapshot, folder / "audit.json", pin, out, view=view,
                                max_rows=1, max_chunk_bytes=80_000)
                self.assertFalse(receipt["enabled"])
                self.assertEqual(receipt["source_rows"], 1)
                self.assertEqual(receipt, stage(self.snapshot, folder / "audit.json", pin, out, view=view,
                                               max_rows=1, max_chunk_bytes=80_000))
                for path in sorted(folder.glob("stage-*.sql")):
                    db.executescript(path.read_text())
                for path in sorted(out.glob("history-*.sql")):
                    db.executescript(path.read_text())
                    db.executescript(path.read_text())
            self.assertEqual(db.execute("SELECT SUM(enabled) FROM ownership_history_releases").fetchone(), (0,))
            rows = db.execute("""
                SELECT knowledge_date,initial_public_filing_date,last_position_update_filing_date,source_revision,accepted_at
                FROM ownership_history_source_dates ORDER BY knowledge_date
            """).fetchall()
            self.assertEqual(rows, [
                ("2026-05-27", "2026-05-27", None, "original", "2026-05-27T20:30:00.123456+00:00"),
                ("2026-08-05", "2026-05-27", "2026-08-05", "replace", "2026-08-05T13:02:00+00:00"),
            ])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM ownership_releases WHERE status='active'").fetchone(),
                             (0,))

    def test_stale_latest_and_mismatched_acceptance_leave_no_sidecar(self):
        early, pin = self.create_stage("early", date(2026, 5, 27))
        out = self.root / "sidecar"
        with self.assertRaisesRegex(ValueError, "latest complete knowledge day"):
            stage(self.snapshot, early / "audit.json", pin, out, view="latest_restated",
                  max_rows=1, max_chunk_bytes=80_000)
        audit = json.loads((early / "audit.json").read_bytes())
        key, = audit["accepted_at_epoch_us"]
        audit["accepted_at_epoch_us"][key] += 1
        changed = json.dumps(audit, sort_keys=True).encode()
        path = self.root / "changed.json"
        path.write_bytes(changed)
        with self.assertRaisesRegex(ValueError, "acceptance instants differ"):
            stage(self.snapshot, path, sha256(changed).hexdigest(), out, view="knowledge_as_of",
                  max_rows=1, max_chunk_bytes=80_000)
        self.assertFalse(out.exists())

    def test_sidecar_replay_rejects_drift_in_positions_evidence_and_release(self):
        folder, pin = self.create_stage("before", date(2026, 5, 27))
        output = self.root / "history"
        receipt = stage(self.snapshot, folder / "audit.json", pin, output, view="knowledge_as_of",
                        max_rows=1, max_chunk_bytes=80_000)
        candidate = "".join(path.read_text() for path in sorted(output.glob("history-*.sql")))
        for change, preload in [
            ("UPDATE ownership_positions SET value_usd='341'", False),
            ("UPDATE ownership_positions SET source_url='other'", False),
            ("UPDATE ownership_releases SET audit_sha256='other'", False),
            ("UPDATE ownership_history_source_dates SET accepted_at='2026-05-27T20:31:00Z'", True),
            ("UPDATE ownership_history_releases SET cutoff_date='2026-05-28'", True),
            ("UPDATE ownership_history_releases SET enabled=1", True),
        ]:
            with self.subTest(change=change), sqlite3.connect(":memory:") as db:
                for schema in ("ownership_d1_pilot.sql", "ownership_d1_history.sql"):
                    db.executescript((ROOT / "scripts" / schema).read_text())
                for path in sorted(folder.glob("stage-*.sql")):
                    db.executescript(path.read_text())
                if preload:
                    db.executescript(candidate)
                db.execute(change)
                before = db.execute("SELECT * FROM ownership_history_source_dates").fetchall()
                with self.assertRaises(sqlite3.IntegrityError):
                    db.executescript(candidate)
                self.assertEqual(db.execute("SELECT * FROM ownership_history_source_dates").fetchall(), before)
                self.assertEqual(db.execute("SELECT release_id FROM ownership_releases").fetchone(),
                                 (receipt["release_id"],))


if __name__ == "__main__":
    unittest.main()
