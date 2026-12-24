import pathlib
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import security_fundamentals_growth as growth


def point(start, end, value, metric="revenue", accession="same", filed="2026-02-20", tag="Revenue"):
    return dict(start_date=start, end_date=end, value=value, metric=metric,
                unit="USD" if metric != "eps_diluted" else "USD/shares",
                taxonomy="us-gaap", tag=tag, accession=accession, filed=filed)


class GrowthTest(unittest.TestCase):
    def read(self, points, frequency="annual", end="2025-12-31", metric="revenue"):
        with patch.object(growth.sf, "history", return_value=points):
            return growth.reported_growth(None, "0000000001", metric, frequency,
                                          end, "2026-02-28")["growth"]

    def test_annual_yoy_and_cagr(self):
        current = point("2025-01-01", "2025-12-31", 200)
        prior = point("2024-01-01", "2024-12-31", 100)
        three = point("2022-01-01", "2022-12-31", 25)
        five = point("2020-01-01", "2020-12-31", 6.25)
        values = self.read([current, prior, three, five])
        for horizon in ("yoy", "cagr_3y", "cagr_5y"):
            self.assertAlmostEqual(values[horizon]["value"], 1)
            self.assertEqual(len(values[horizon]["inputs"]), 2)

    def test_missing_and_nonmeaningful(self):
        a = point("2025-01-01", "2025-12-31", 100)
        for b in (0, -10):
            values = self.read([a, point("2024-01-01", "2024-12-31", b)])
            self.assertIsNone(values["yoy"]["value"])
            self.assertEqual(values["yoy"]["absolute_change"], 100-b)
        self.assertEqual(self.read([a])["yoy"]["status"], "missing_comparable_period")
        self.assertEqual(self.read([point("2024-01-01", "2024-12-31", 1)])["yoy"]["status"],
                         "missing_comparable_period")

    def test_quarter_contiguity_and_53_week(self):
        a = point("2025-10-01", "2025-12-31", 110)
        b = point("2025-07-01", "2025-09-30", 100)
        c = point("2024-09-30", "2024-12-29", 88)
        values = self.read([a,b,c], "quarterly")
        self.assertAlmostEqual(values["qoq"]["value"], .1)
        self.assertAlmostEqual(values["yoy"]["value"], .25)
        b["end_date"] = "2025-09-29"
        self.assertIsNone(self.read([a,b,c], "quarterly")["qoq"]["value"])

    def test_vintage_scope_and_ambiguous_period(self):
        a = point("2025-01-01", "2025-12-31", 200)
        b = point("2024-01-01", "2024-12-31", 100, filed="2026-03-01")
        self.assertIsNone(self.read([a,b])["yoy"]["value"])
        b["filed"] = "2026-02-01"
        b["tag"] = "OtherRevenue"
        self.assertEqual(self.read([a,b])["yoy"]["status"], "incompatible_basis")
        c = point("2023-12-31", "2024-12-30", 101)
        self.assertEqual(self.read([a,b,c])["yoy"]["status"], "ambiguous_comparable_period")

    def test_eps_requires_same_accession(self):
        a = point("2025-01-01", "2025-12-31", 4, "eps_diluted", "a")
        b = point("2024-01-01", "2024-12-31", 2, "eps_diluted", "b")
        self.assertIsNone(self.read([a,b], metric="eps_diluted")["yoy"]["value"])
        b["accession"] = "a"
        self.assertEqual(self.read([a,b], metric="eps_diluted")["yoy"]["value"], 1)
