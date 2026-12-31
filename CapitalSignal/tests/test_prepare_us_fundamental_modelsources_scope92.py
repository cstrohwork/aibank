from collections import Counter
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_modelsources_scope92 as g


class Restrictions(unittest.TestCase):
    def test_no_weighted_or_implicit_shares(self):
        point = dict(form="10-Q",taxonomy="dei",tag="EntityCommonStockSharesOutstanding",
                     unit="shares",val=1)
        self.assertTrue(g.actual_shares(point))
        for change in (dict(tag="WeightedAverageNumberOfDilutedSharesOutstanding",taxonomy="us-gaap"),
                       dict(tag="implied"),dict(form="DEF 14A"),dict(start="2026-01-01"),
                       dict(val=True),dict(val=-1),dict(val=0.4),dict(unit="USD")):
            self.assertFalse(g.actual_shares(dict(point,**change)))

    def test_comparability(self):
        a = dict(start="2024-01-01",end="2024-12-31",val=1,form="10-K",accn="a",
                 filed="2026-01-31",taxonomy="us-gaap",tag="Revenues",unit="USD")
        b = dict(a,start="2025-01-01",end="2025-12-31")
        g.comparable(a,b)
        for change in (dict(val=0),dict(val=-1),dict(accn="b"),dict(filed="2026-02-01"),
                       dict(tag="SalesRevenueNet"),dict(unit="EUR"),dict(form="10-Q"),
                       dict(start="2025-01-02"),dict(end="2026-01-06")):
            with self.assertRaisesRegex(ValueError,"incomparable"):
                g.comparable(a,dict(b,**change))

    def test_no_future_filings(self):
        with self.assertRaisesRegex(ValueError,"vintage"):
            g.resolve(None,None,None,dict(end="2025-12-31",filed="2026-02-02"),"2026-01-31")


ENV = ("SCOPE83_SELECTOR","SCOPE87_MANIFEST","SCOPE92_GUARD","SCOPE91_PACK","SCOPE92_MODELS")


@unittest.skipUnless(all(os.getenv(k) for k in ENV),"requires retained pilot and models")
class Inputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        paths = [Path(os.environ[k]) for k in ENV]
        cls.folder = paths[-1]
        cls.files = g.build(*paths)
        cls.pack = {k:json.loads(v) for k,v in cls.files.items()}

    def test_history_coverage(self):
        rows = self.pack["sources.json"]
        self.assertEqual(len(rows),342)
        self.assertEqual(Counter(r["cik"] for r in rows.values()),
                         {"0000064040":83,"0000320193":88,"0001045810":83,"0001418135":88})
        held = Counter()
        for pin,r in rows.items():
            self.assertEqual(pin,r["fact_sha256"])
            self.assertLessEqual(r["filed"],self.pack["receipt.json"]["cutoff"])
            if r["status"]=="held_form":
                self.assertEqual((r["form"],r["path"][1]),("DEF 14A","net_income"))
                held[r["cik"]] += 1
        self.assertEqual(held,{"0001045810":5,"0001418135":5})

    def test_exact_guards(self):
        panel = self.pack["baseline.json"]
        self.assertEqual(len({tuple(x["key"]) for x in panel}),32)
        self.assertEqual(Counter(x["status"] for x in panel),{"historical_review_only":26,"held":6})
        self.assertEqual({(x["key"][0],x["field"]) for x in panel if x["status"]=="held"},
                         {(c,k) for c in ("0001045810","0001418135") for k in ("net_income","net_margin")}
                         |{(c,"capital_expenditure") for c in ("0001045810","0000064040")})
        for x in panel:
            self.assertFalse(x["allow_model_fallback"])
            self.assertEqual(x["value"] is None,bool(x["reasons"]))
            if not x["reasons"]:
                self.assertEqual(len(x["source_ids"]),2 if x["field"] in g.MODEL else 1)
                for pin in x["source_ids"]:
                    r = self.pack["sources.json"][pin]
                    self.assertEqual((r["cik"],r["status"]),(x["key"][0],"source_only"))

    def test_share_dates_do_not_license_valuation(self):
        groups = self.pack["shares.json"]
        self.assertEqual(sum(len(x["points"]) for x in groups),32)
        self.assertEqual({x["cik"] for x in groups if x["exact_price_date_points"]},
                         {"0000064040","0001418135"})
        for x in groups:
            self.assertEqual(x["latest_id"],x["points"][-1]["source_id"])
            self.assertLess(x["price_date"],x["price_disclosed"])
            self.assertFalse(x["valuation_allowed"])
            for field in ("price","split_alignment","class_allocation","enterprise_value"):
                self.assertIsNone(x[field])
            for point in x["points"]:
                self.assertIn(tuple(point["basis"]),g.SHARE_TAGS)
                self.assertEqual(self.pack["sources.json"][point["source_id"]]["end"],point["dated"])

    def test_forward_sources_stay_separate(self):
        self.assertEqual(self.pack["receipt.json"]["market_denials"],56)
        rows = self.pack["forward_holds.json"]
        self.assertEqual(Counter(x["source_type"] for x in rows),dict.fromkeys(g.guard.SOURCES,28))
        self.assertTrue(all(x["value"] is None and x["reason"] for x in rows))
        blocks = self.pack["legacy_denials.json"]
        self.assertEqual({x["cik"] for x in blocks},set(g.PINS))
        for x in blocks:
            self.assertTrue(x["legacy_ready"])
            self.assertFalse(x["allow_raw_export"])
            self.assertIsNone(x["implied_shares"])
            self.assertIsNone(x["valuation"])

    def test_cache_drift(self):
        cik = next(iter(g.PINS))
        with TemporaryDirectory() as tmp:
            name = cik+".json"
            (Path(tmp)/name).write_bytes((self.folder/name).read_bytes()+b" ")
            with self.assertRaisesRegex(ValueError,"drift"):
                g.read_model(Path(tmp),cik)

    def test_receipt(self):
        expected = g.guard.pilot.ROOT/"validation/2026-12-30-us-modelsources-scope92.json"
        self.assertEqual(expected.read_bytes(),self.files["receipt.json"])
        for name,pin in self.pack["receipt.json"]["files"].items():
            self.assertEqual(g.sha(self.files[name]),pin)
