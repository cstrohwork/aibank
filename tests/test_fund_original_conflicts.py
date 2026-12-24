from datetime import date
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
            "report_date": self.portfolio.isoformat(), "filing_date": day,
            "accepted_at": f"{accepted_day or day}T{hour:02}:00:00Z",
            "source": f"https://www.sec.gov/Archives/edgar/data/123/{accession}.txt",
            "holdings": [{"cusip": "49271V100", "balance": str(shares),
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
