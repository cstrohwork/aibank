from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from verify_ownership_d1_readback import POSITION_COLUMNS, read_audit, readback_queries, verify_audit_coverage, verify_readback


class OwnershipD1ReadbackTests(unittest.TestCase):
    def setUp(self):
        self.audit = {
            "manifest_sha256": "c" * 64,
            "period": "2026-09-30", "release_date": "2026-12-19",
            "coverage": {"firm:NVDA": 1, "fund:NVDA": 1},
            "rows": [
                ["firm", "cusip:67066G104", "cik:0000000001", "Manager", "2026-09-30",
                 "5.000000000000", "100.000000000000", "0000000001-26-000001", 1,
                 "2026-11-02", "https://www.sec.gov/Archives/edgar/data/1/firm.txt"],
                ["fund", "cusip:67066G104", "series:S000000001", "Fund", "2026-09-30",
                 "6.000000000000000000", "8.123456789012345678", "0000000002-26-000002", 2,
                 "2026-11-03", "https://www.sec.gov/Archives/edgar/data/2/fund.txt"],
            ],
        }
        self.payload = json.dumps(self.audit, sort_keys=True).encode()
        self.pin = hashlib.sha256(self.payload).hexdigest()
        self.release = "canonical-" + self.pin
        self.active = "expanded-20261219-89fa457013ac"
        db = self.db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.executescript("""
            CREATE TABLE ownership_releases (release_id TEXT PRIMARY KEY, status TEXT,
                report_period TEXT, published_at TEXT, source_database_sha256 TEXT, audit_sha256 TEXT);
            CREATE TABLE ownership_positions (release_id TEXT, lane TEXT, security_id TEXT,
                reporter_id TEXT, reporter_name TEXT, report_period TEXT, shares TEXT,
                value_usd TEXT, accession TEXT, source_row INTEGER, filing_date TEXT, source_url TEXT);
        """)
        db.executemany("INSERT INTO ownership_releases VALUES (?, ?, ?, ?, ?, ?)", [
            (self.release, "staged", self.audit["period"], self.audit["release_date"],
             self.audit["manifest_sha256"], self.pin),
            (self.active, "active", self.audit["period"], self.audit["release_date"], "d" * 64, "e" * 64),
            ("older", "retired", self.audit["period"], self.audit["release_date"], "d" * 64, "f" * 64),
        ])
        db.executemany("INSERT INTO ownership_positions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       [(self.release, *row) for row in self.audit["rows"]])
        self.results = self.read_results()
        self.releases = self.results[0]["results"]
        self.positions = self.results[1]["results"]

    def verify(self):
        return verify_readback(self.audit, self.pin, self.active, self.results)

    def read_results(self, page_size=250):
        return [{"success": True, "results": [dict(row) for row in self.db.execute(query)]}
                for query in readback_queries(self.release, self.audit, page_size)]

    def test_rejects_implicit_publication_dates_before_audited_filings(self):
        for release_date, error in (("2026-09-29", "release date precedes the reporting period"),
                                    ("2026-11-02", "position was filed after the release date")):
            with self.subTest(release_date=release_date), self.assertRaisesRegex(ValueError, error):
                verify_audit_coverage(dict(self.audit, release_date=release_date))
        self.assertEqual(verify_audit_coverage(dict(self.audit, release_date="2026-11-03")), self.audit["coverage"])

    def test_returns_release_pins_and_counts_after_exact_sql_readback(self):
        self.assertEqual(set(self.positions[0]), {*POSITION_COLUMNS, "release_id"})
        self.positions[0]["shares"] = "5"
        self.assertEqual(self.verify(), {
            "release_id": self.release, "retained_release_id": self.active,
            "audit_sha256": self.pin, "source_database_sha256": self.audit["manifest_sha256"],
            "retained_audit_sha256": "e" * 64, "retained_source_database_sha256": "d" * 64,
            "verified_rows": 2, "coverage": self.audit["coverage"],
        })

    def test_rejects_coverage_redistributed_at_the_same_total(self):
        self.audit["coverage"] = {"firm:NVDA": 2, "fund:NVDA": 0}
        with self.assertRaisesRegex(ValueError, "coverage differs from position counts"):
            self.verify()
        self.audit["coverage"] = {"firm:NVDA": 1, "fund:AAPL": 1}
        with self.assertRaisesRegex(ValueError, "outside the declared coverage scope"):
            self.verify()

    def test_rejects_inconsistent_distinct_counts_and_exclusion_totals(self):
        details = {"position_rows": 1, "distinct_reporters": 1, "distinct_filings": 1}
        self.audit["coverage_detail"] = {scope: details.copy() for scope in self.audit["coverage"]}
        self.assertEqual(self.verify()["verified_rows"], 2)
        self.audit["coverage_detail"]["fund:NVDA"]["distinct_filings"] = 2
        with self.assertRaisesRegex(ValueError, "reporter or filing coverage differs"):
            self.verify()
        self.audit["coverage_detail"]["fund:NVDA"]["distinct_filings"] = 1

        outcomes = {"published": 1, "normalized_rows": 2, "superseded": 1, "missing_baseline": 0,
                    "ambiguous_revision": 0, "ineligible_instrument": 0,
                    "ineligible_quantity_or_value": 0, "unverified_provenance": 0}
        self.audit["scope_reconciliation"] = {scope: outcomes.copy() for scope in self.audit["coverage"]}
        self.assertEqual(self.verify()["verified_rows"], 2)
        self.audit["scope_reconciliation"]["fund:NVDA"]["normalized_rows"] = 3
        with self.assertRaisesRegex(ValueError, "reconciliation does not balance"):
            self.verify()

    def test_rejects_changed_rows_even_with_equal_counts(self):
        for field, value in (
            ("value_usd", "8.123456789012345677"), ("source_row", 3),
            ("source_url", "https://www.sec.gov/Archives/edgar/data/2/other.txt"),
        ):
            original = self.positions[1][field]
            self.positions[1][field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "1 missing, 1 unexpected"):
                self.verify()
            self.positions[1][field] = original
        self.positions[1] = deepcopy(self.positions[0])
        with self.assertRaisesRegex(ValueError, "1 missing, 1 unexpected"):
            self.verify()

    def test_rejects_unpinned_or_incomplete_readback(self):
        with self.assertRaisesRegex(ValueError, "active release"):
            verify_readback(self.audit, self.pin, "older", self.results)
        self.positions.pop()
        with self.assertRaisesRegex(ValueError, "1 missing, 0 unexpected"):
            self.verify()
        self.results[1]["success"] = False
        with self.assertRaisesRegex(ValueError, "all ordered position pages"):
            self.verify()

    def test_checks_recorded_manifest_and_audit_digests(self):
        staged = next(row for row in self.releases if row["status"] == "staged")
        for field in ("audit_sha256", "source_database_sha256"):
            with self.subTest(field=field):
                original = staged[field]
                staged[field] = "0" * 64
                with self.assertRaisesRegex(ValueError, "metadata does not match"):
                    self.verify()
                staged[field] = original

    def test_retained_release_must_supply_both_digests(self):
        active = next(row for row in self.releases if row["status"] == "active")
        active["audit_sha256"] = ""
        with self.assertRaisesRegex(ValueError, "active release is missing"):
            self.verify()

    def test_rejects_release_metadata_drift_after_the_position_pages(self):
        queries = readback_queries(self.release, self.audit, 1)
        self.assertEqual(queries[0], queries[-1])
        results = self.read_results(1)
        with self.db:
            self.db.execute("UPDATE ownership_releases SET status='retired' WHERE release_id=?", (self.active,))
            self.db.execute("UPDATE ownership_releases SET status='active' WHERE release_id=?", (self.release,))
        results[-1]["results"] = [dict(row) for row in self.db.execute(queries[-1])]
        with self.assertRaisesRegex(ValueError, "release metadata changed during D1 readback"):
            verify_readback(self.audit, self.pin, self.active, results, 1)

    def test_range_readback_rejects_truncated_reordered_and_unexpected_rows(self):
        results = self.read_results(1)
        self.assertEqual(verify_readback(self.audit, self.pin, self.active, results, 1)["verified_rows"], 2)
        with self.assertRaisesRegex(ValueError, "all ordered position pages"):
            verify_readback(self.audit, self.pin, self.active, results[:-1], 1)
        with self.assertRaisesRegex(ValueError, "differ on page 1"):
            verify_readback(self.audit, self.pin, self.active, [results[0], results[2], results[1], results[3]], 1)
        for after in (False, True):
            row = list(self.audit["rows"][1 if after else 0])
            row[7] = "9999999999-26-999999" if after else "0000000000-26-000001"
            with self.subTest(after=after), self.db:
                self.db.execute("INSERT INTO ownership_positions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                (self.release, *row))
                with self.assertRaisesRegex(ValueError, f"page {2 if after else 1}: 0 missing, 1 unexpected"):
                    verify_readback(self.audit, self.pin, self.active, self.read_results(1), 1)
                self.db.execute("DELETE FROM ownership_positions WHERE accession=?", (row[7],))

    def test_rejects_ambiguous_or_unbounded_query_plans(self):
        for size in (0, 251):
            with self.subTest(size=size), self.assertRaisesRegex(ValueError, "page size"):
                readback_queries(self.release, self.audit, size)
        audit = {**self.audit, "rows": self.audit["rows"] * 2}
        with self.assertRaisesRegex(ValueError, "unique position keys"):
            readback_queries(self.release, audit)

    def test_rejects_bad_input_digest_and_release_id(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "audit.json"
            path.write_bytes(self.payload)
            self.assertEqual(read_audit(path, self.pin), self.audit)
            with self.assertRaisesRegex(ValueError, "checksum differs"):
                read_audit(path, "a" * 64)
        with self.assertRaisesRegex(ValueError, "canonical staging release"):
            readback_queries("other", self.audit)
