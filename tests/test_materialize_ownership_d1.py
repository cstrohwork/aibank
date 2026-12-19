from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import sqlite3
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

try:
    from materialize_ownership_d1 import materialize
    from ownership_store import export_snapshot, load_filing, open_store
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership snapshot") from error


STAGING_SCHEMA = """
    CREATE TABLE ownership_releases (
        release_id TEXT PRIMARY KEY, manifest TEXT, audit TEXT, report_period TEXT,
        published_at TEXT, status TEXT
    );
    CREATE TABLE ownership_positions (
        release_id TEXT, lane TEXT, security_id TEXT, reporter_id TEXT, reporter_name TEXT,
        report_period TEXT, shares TEXT, value_usd TEXT, accession TEXT, source_row INTEGER,
        filing_date TEXT, source_url TEXT,
        PRIMARY KEY (release_id, lane, security_id, accession, source_row)
    );
    INSERT INTO ownership_releases VALUES ('retained','prior','prior','2026-09-30','2026-12-19','active');
"""


class MaterializeOwnershipTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.snapshot = self.root / "snapshot"
        self.period = date(2026, 9, 30)
        self.release_date = date(2026, 12, 19)
        with open_store(":memory:") as db:
            base = {
                "manager_cik": "1", "manager_name": "O'Reilly", "report_date": str(self.period),
                "source": "https://www.sec.gov/Archives/edgar/data/1/sample.txt",
            }
            for n, form, amendment, amount in (
                (1, "13F-HR", None, "10.00"),
                (2, "13F-HR/A", "RESTATEMENT", "20.25"),
                (3, "13F-HR/A", "NEW HOLDINGS", "30.75"),
            ):
                load_filing(db, {
                    **base, "accession": f"0000000001-26-{n:06}", "form": form,
                    "amendment_type": amendment, "filing_date": f"2026-11-{n:02}",
                    "holdings": [{"cusip": "49271V100", "shares": 10, "share_type": "SH", "value_usd": amount}],
                }, str(n) * 64)
            load_filing(db, {
                "accession": "0000000002-26-000001", "form": "NPORT-P",
                "registrant_cik": "2", "registrant_name": "Registrant",
                "series_id": "S000000123", "fund_name": "Fund",
                "report_date": str(self.period), "filing_date": "2026-11-02",
                "source": "https://www.sec.gov/Archives/edgar/data/2/sample.txt",
                "holdings": [{"cusip": "49271V100", "balance": "1.25", "balance_units": "NS",
                              "asset_category": "EC", "reported_value_usd": "8.123456789012345678"}],
            }, "4" * 64)
            db.execute("INSERT INTO entities VALUES ('cik:0001418135')")
            db.execute("""
                INSERT INTO issuer_observations VALUES
                    ('cusip:49271V100','cik:0001418135','2026-09-30','fixture','observed_mapping_only')
            """)
            export_snapshot(db, self.snapshot)
        self.pin = hashlib.sha256((self.snapshot / "manifest.json").read_bytes()).hexdigest()

    def build(self, name, *, max_rows=10, pin=None, tickers=("KDP",)):
        return materialize(
            self.snapshot, pin or self.pin, self.root / name, period=self.period,
            release_date=self.release_date, tickers=tickers, max_rows=max_rows,
        )

    def test_effective_rows_exact_provenance_and_retry_safety(self):
        first = self.build("first")
        second = self.build("second", max_rows=3)
        self.assertEqual(first, second)
        audit = json.loads((self.root / "first" / "audit.json").read_bytes())
        self.assertEqual(first["coverage"], {"firm:KDP": 2, "fund:KDP": 1})
        self.assertEqual(audit["filings"], {
            "0000000001-26-000002": "2" * 64, "0000000001-26-000003": "3" * 64,
            "0000000002-26-000001": "4" * 64,
        })
        sql = (self.root / "first" / "stage.sql").read_text()
        self.assertEqual(sql, (self.root / "second" / "stage.sql").read_text())
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript(STAGING_SCHEMA)
        # A partial upload is repaired by retrying the whole staged write set.
        db.executescript("\n".join(sql.splitlines()[:2]))
        db.executescript(sql)
        db.executescript(sql)
        self.assertEqual(
            db.execute("SELECT release_id FROM ownership_releases WHERE status='active'").fetchall(),
            [("retained",)],
        )
        rows = db.execute("""
            SELECT lane, reporter_id, reporter_name, value_usd, source_row FROM ownership_positions
            ORDER BY lane, accession
        """).fetchall()
        self.assertEqual(rows, [
            ("firm", "cik:0000000001", "O'Reilly", "20.250000000000", 1),
            ("firm", "cik:0000000001", "O'Reilly", "30.750000000000", 1),
            ("fund", "series:S000000123", "Fund", "8.123456789012345678", 1),
        ])
        # An import retry cannot repair or mutate a generation that is active.
        db.execute("UPDATE ownership_releases SET status='retired' WHERE release_id='retained'")
        db.execute("UPDATE ownership_releases SET status='active' WHERE release_id=?", [first["release_id"]])
        db.execute("DELETE FROM ownership_positions WHERE lane='fund'")
        db.executescript(sql)
        self.assertEqual(db.execute("SELECT count(*) FROM ownership_positions").fetchone(), (2,))

    def test_rejects_budget_bad_pin_and_unresolved_issuer_before_writing(self):
        for name, expected, kwargs in (
            ("budget", "budget exceeded", {"max_rows": 2}),
            ("pin", "checksum differs", {"pin": "9" * 64}),
            ("issuer", "unresolved issuer identity", {"tickers": ("AAPL",)}),
        ):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, expected):
                self.build(name, **kwargs)
            self.assertFalse((self.root / name).exists())
