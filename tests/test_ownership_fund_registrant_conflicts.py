from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    import ownership_store as store
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership shadow store") from error


class FundRegistrantConflictTests(unittest.TestCase):
    def setUp(self):
        self.db = store.open_store(":memory:")
        self.addCleanup(self.db.close)

    def load(self, ordinal, registrant, series, report, filed, **fields):
        doc = {
            "accession": f"0000000001-26-{ordinal:06}",
            "form": "NPORT-P", "registrant_cik": registrant, "series_id": series,
            "fund_name": "Reported name", "report_date": report, "filing_date": filed,
            "source": "https://www.sec.gov/",
            "holdings": [{"issuer": "NVIDIA", "cusip": "67066G104",
                          "balance": "3", "reported_value_usd": "17.25"}],
            **fields,
        }
        store.load_filing(self.db, doc, f"fixture-{ordinal}")
        return doc["accession"]

    def status(self, cutoff, report, reporter=None):
        query = store.revision_query(filed_through=True, family="fund")
        return self.db.execute(f"SELECT accession,status FROM ({query}) ORDER BY accession",
                               [cutoff, report, report, reporter, reporter]).fetchall()

    def test_cross_registrant_observation_holds_effective_rows_without_deleting_accessions(self):
        original = self.load(1, "1", "S000000001", "2026-06-30", "2026-08-28")
        later = self.load(2, "2", "S000000001", "2026-08-31", "2026-10-28")
        clear = self.load(3, "2", "S000000002", "2026-08-31", "2026-10-28")
        self.assertEqual(self.db.execute("SELECT * FROM fund_reporter_registrant_conflicts").fetchall(),
                         [("series:S000000001", 2, 2)])
        self.assertEqual(self.db.execute("SELECT accession FROM effective_fund_holdings").fetchall(),
                         [(clear,)])
        self.assertEqual(self.db.execute("SELECT accession FROM fund_holdings ORDER BY accession").fetchall(),
                         [(original,), (later,), (clear,)])

    def test_as_filed_uses_only_observable_filings_and_detects_conflicts_outside_selected_period(self):
        original = self.load(1, "1", "S000000001", "2026-06-30", "2026-08-28")
        self.load(2, "2", "S000000001", "2026-08-31", "2026-10-28")
        reporter = "series:S000000001"
        self.assertEqual(self.status("2026-10-27", "2026-06-30", reporter), [(original, "effective")])
        self.assertEqual(self.status("2026-10-28", "2026-06-30", reporter), [(original, "ambiguous_revision")])
        self.assertEqual(self.status("2026-10-28", "2026-06-30"), [(original, "ambiguous_revision")])

    def test_same_legal_registrant_remains_eligible_after_reported_name_change(self):
        original = self.load(1, "1", "S000000001", "2026-06-30", "2026-08-28")
        later = self.load(2, "1", "S000000001", "2026-08-31", "2026-10-28", fund_name="Updated label")
        self.assertEqual(self.db.execute("SELECT count(*) FROM fund_reporter_registrant_conflicts").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT accession FROM effective_fund_holdings ORDER BY accession").fetchall(),
                         [(original,), (later,)])


if __name__ == "__main__":
    unittest.main()
