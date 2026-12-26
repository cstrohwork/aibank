from datetime import date
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

try:
    import ownership_store as store
    from materialize_ownership_d1 import select_positions
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership shadow store") from error


class FundOriginalConflictTests(unittest.TestCase):
    def setUp(self):
        self.db = store.open_store(":memory:")
        self.addCleanup(self.db.close)
        self.portfolio = date(2025, 12, 31)

    def load(self, index, day, shares, *, amendment=False, reporter="S000032099", hour=16, accepted_day=None):
        accession = f"0000000123-26-{index:06d}"
        doc = {
            "accession": accession, "form": "NPORT-P/A" if amendment else "NPORT-P",
            "registrant_cik": "0000000123", "series_id": reporter,
            "fund_name": "Test fund",
            "report_date": self.portfolio.isoformat(), "filing_date": day,
            "accepted_at": f"{accepted_day or day}T{hour:02}:00:00Z",
            "source": f"https://www.sec.gov/Archives/edgar/data/123/{accession}.txt",
            "holdings": [{"cusip": "49271V100", "balance": str(shares),
                          "asset_category": "EC", "balance_units": "NS", "currency_code": "USD",
                          "reported_value_usd": str(shares * 20)}],
        }
        self.assertTrue(store.load_filing(self.db, doc, str(index)))
        return accession

    def effective_at(self, through):
        sql = store.revision_query(known_through=True, family="fund")
        rows = self.db.execute(
            f"SELECT accession FROM ({sql}) WHERE status='effective' ORDER BY accession",
            [date.fromisoformat(through), self.portfolio, self.portfolio, "series:S000032099", "series:S000032099"],
        ).fetchall()
        return [row[0] for row in rows]

    def test_competing_originals_require_explicit_later_replacement(self):
        original = self.load(1, "2026-02-25", 10, hour=16)
        self.load(2, "2026-02-25", 20, hour=17, accepted_day="2026-02-26")
        # The second accession is unavailable at the first knowledge cutoff.
        self.assertEqual(self.effective_at("2026-02-25"), [original])
        self.assertEqual(self.effective_at("2026-02-26"), [])
        # A subsequent unmarked original cannot reconcile the competing originals.
        self.load(3, "2026-02-27", 30)
        self.assertEqual(self.effective_at("2026-02-27"), [])
        self.assertEqual(self.db.execute("SELECT count(*) FROM effective_fund_holdings").fetchone(), (0,))
        correction = self.load(4, "2026-02-28", 40, amendment=True)
        self.assertEqual(self.effective_at("2026-02-28"), [correction])
        self.assertEqual(self.db.execute("SELECT accession,quantity FROM effective_fund_holdings").fetchall(),
                         [(correction, 40)])
        self.assertEqual(self.db.execute("SELECT count(*) FROM fund_holdings").fetchone(), (4,))

    def test_same_day_explicit_replacement_keeps_verified_order_and_series_isolation(self):
        self.load(1, "2026-02-25", 10, hour=16)
        self.load(2, "2026-02-25", 20, hour=17)
        self.assertEqual(self.effective_at("2026-02-25"), [])
        independent = self.load(3, "2026-02-25", 30, reporter="S000062358", hour=17)
        self.assertEqual(self.db.execute("SELECT accession FROM effective_fund_holdings").fetchall(), [(independent,)])
        correction = self.load(4, "2026-02-25", 40, amendment=True, hour=18)
        self.assertEqual(self.effective_at("2026-02-25"), [correction])
        self.assertEqual(self.db.execute("SELECT accession FROM effective_fund_holdings ORDER BY accession").fetchall(),
                         [(independent,), (correction,)])

    def test_competing_originals_on_distinct_official_days_hold_each_view(self):
        original = self.load(1, "2026-02-25", 10)
        self.load(2, "2026-02-26", 20)
        independent = self.load(3, "2026-02-26", 30, reporter="S000062358")
        self.assertEqual(self.effective_at("2026-02-25"), [original])
        self.assertEqual(self.effective_at("2026-02-26"), [])
        self.assertEqual(self.db.execute("SELECT accession FROM effective_fund_holdings").fetchall(), [(independent,)])
        correction = self.load(4, "2026-02-27", 40, amendment=True)
        self.assertEqual(self.effective_at("2026-02-27"), [correction])
        self.load(5, "2026-02-28", 50)
        self.assertEqual(self.effective_at("2026-02-28"), [])
        self.assertEqual(self.db.execute("SELECT count(*) FROM fund_holdings").fetchone(), (5,))

    def test_replacement_cannot_resolve_an_original_accepted_later(self):
        self.load(1, "2026-02-25", 10)
        self.load(2, "2026-02-26", 20, accepted_day="2026-02-28")
        premature = self.load(3, "2026-02-27", 30, amendment=True)
        self.assertEqual(self.effective_at("2026-02-27"), [premature])
        self.assertEqual(self.effective_at("2026-02-28"), [])
        verified = self.load(4, "2026-03-01", 40, amendment=True)
        self.assertEqual(self.effective_at("2026-03-01"), [verified])

    def test_restatement_does_not_release_original_conflict_without_acceptance_evidence(self):
        original = self.load(1, "2026-02-25", 10)
        self.load(2, "2026-02-26", 20)
        self.load(3, "2026-02-27", 30, amendment=True)
        self.db.execute("UPDATE filings SET accepted_at=NULL WHERE accession=?", [original])
        self.assertEqual(self.db.execute("SELECT count(*) FROM effective_fund_holdings").fetchone(), (0,))
        self.assertEqual(self.db.execute("SELECT DISTINCT status FROM ownership_revision_status").fetchall(),
                         [("ambiguous_revision",)])

    def test_d1_materialization_cannot_reuse_stale_snapshot_dispositions(self):
        self.load(1, "2026-02-25", 10)
        self.load(2, "2026-02-26", 20)
        self.db.execute("""
            CREATE OR REPLACE VIEW ownership_revision_status AS
            SELECT accession, reporter_id, family, report_date, 'effective' AS status FROM filings
        """)
        positions, outcomes = select_positions(self.db, "fund", self.portfolio, ["cusip:49271V100"], 10)
        self.assertEqual(positions, [])
        self.assertEqual(outcomes, [("cusip:49271V100", "ambiguous_revision", 2)])
