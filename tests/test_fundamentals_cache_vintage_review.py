import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import prepare_fundamentals_cache_vintage_review as m


class ReviewWitness(unittest.TestCase):
    def setUp(self):
        self.f = {"taxonomy":"us-gaap","tag":"Revenue","unit":"USD",
                  "start":"2024-01-01","end":"2024-12-31","filed":"2025-02-01",
                  "form":"10-K","fp":"FY","accn":"a","val":100}
        self.cutoff = "2026-12-26"

    def check(self, *facts):
        return m.annual_witnesses({"fields":{"revenue":list(facts)}}, self.cutoff)

    def test_different_values_exact_context(self):
        second = dict(self.f, filed="2026-02-01", accn="b", val=90, form="10-K/A")
        found = self.check(second,self.f)
        self.assertEqual(len(found),1)
        self.assertEqual([x["value"] for x in next(iter(found.values()))], [100,90])
        self.assertEqual(found, self.check(self.f,second))

    def test_equal_values_across_vintages(self):
        self.assertEqual(self.check(self.f,dict(self.f,accn="b",filed="2026-02-01")), {})

    def test_cutoff_and_rolling_10q(self):
        self.assertEqual(self.check(self.f,dict(self.f,val=90,filed="2027-01-01",accn="b"),
                                   dict(self.f,val=80,form="10-Q",accn="c",fp="Q3")), {})

    def test_different_contexts(self):
        for delta in ({"tag":"OtherRevenue"}, {"unit":"USD/shares"}, {"taxonomy":"ifrs-full"},
                      {"start":"2024-01-02"}, {"end":"2024-12-30"}, {"fp":"Q4"}):
            self.assertEqual(self.check(self.f,dict(self.f,accn="b",val=90,**delta)), {})

    def test_no_nonfinite_value(self):
        with self.assertRaises(ValueError):
            self.check(dict(self.f,val=float("nan")))

    def test_duration_guard(self):
        self.assertEqual(self.check(dict(self.f,start="2024-10-01"),
                                    dict(self.f,start="2024-10-01",val=10,accn="b")), {})


if __name__=="__main__":
    unittest.main()
