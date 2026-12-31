from collections import Counter
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_vetoview_scope95 as g


class SourceRef(unittest.TestCase):
    def test_invalid_index(self):
        for value in (True,-1,1.0,1):
            with self.assertRaisesRegex(ValueError,"compact reference"):
                g.source_ids([0,"USD","","reported",[value]],{"sources":[[]]}, {}, [])


ENV = ("SCOPE91_PACK","SCOPE92_GUARD","SCOPE93_PACK","SCOPE94_HISTORY","SCOPE95_PERIODS")


@unittest.skipUnless(all(os.getenv(k) for k in ENV),"retained packs required")
class Filtered(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        paths = [Path(os.environ[k]) for k in ENV]
        cls.pack = {}
        for name,data in g.build(*paths).items():
            (cls.root/name).write_bytes(data)
            cls.pack[name] = json.loads(data)
        cls.meta = cls.pack["receipt.json"]
        cls.pin = g.sha((g.periods.pilot.ROOT/"validation/2026-12-31-us-vetoview-scope95.json").read_bytes())
        stmt,metric = g.bind(cls.root,cls.pin,cls.meta["generation"],cls.meta["projection"])
        cls.stmt,cls.metric = staticmethod(stmt),staticmethod(metric)
        _,cls.old = g.guard.pinned(paths[0],g.guard.PRIOR)
        _,cls.period = g.guard.pinned(paths[-1],g.PERIODS)
        cls.rows = cls.pack["paths.json"]
        cls.sources = cls.pack["sources.json"]

    def test_all_slots(self):
        checks = {}
        for c in g.periods.prior.model.PINS:
            for f,v in self.pack[c+".json"]["views"].items():
                checks[c,f] = self.stmt(c,f,v)
                self.assertEqual(set(v),{"statement_history","summary","normalized","multiples"})
                self.assertEqual(v["normalized"]["coverage"],v["summary"]["statement_coverage"])
                self.assertEqual(g.restricted.coverage(v),v["normalized"]["coverage"]["available"])
        self.assertEqual(len(checks),8)
        self.assertEqual(Counter(x["status"] for x in self.rows),
            dict(statement_only=2884,deny_vintage=28,deny_held=50,deny_absent=1042))
        for x in self.rows:
            c,f = x["key"][:2]
            item = g.restricted.locate(self.pack[c+".json"]["views"][f],x["path"])
            args = x["key"],x["path"],item
            self.assertFalse(x["fallback"])
            self.assertEqual(g.digest(item),x["output_id"])
            if x["status"]=="statement_only":
                self.assertIsNotNone(item)
                checks[c,f](*args)
            else:
                self.assertIsNone(item)
                self.assertTrue(x["reason"])
                self.assertFalse(x["source_ids"])
                with self.assertRaises(ValueError):
                    checks[c,f](*args)

    def test_vintage_closure(self):
        blocked = [x for x in self.rows if x["status"]=="deny_vintage"]
        self.assertEqual(Counter(x["path"][0] for x in blocked),
                         dict(normalized=6,summary=6,statement_history=16))
        for x in blocked:
            c,f,end,_ = x["key"]
            self.assertEqual((c,end),("0000064040","2025-12-31"))
            old = self.old[c+".json"]["views"][f]
            self.assertIsNotNone(g.restricted.locate(old,x["path"]))
            with self.assertRaises(ValueError):
                self.stmt(c,f,old)
        for pin,b in self.period["bridges.json"].items():
            if not b["same_amount"]:
                self.assertNotIn(pin,self.sources)
                self.assertNotIn(b["original_id"],self.sources)
        v = self.pack["0000064040.json"]["views"]["annual"]
        self.assertEqual(v["summary"]["statement_coverage"]["available"],21)
        for name in ("cash_ratio","current_ratio"):
            self.assertIsNone(v["summary"]["derived"][name])

    def test_compact_provenance(self):
        used = set()
        for x in self.rows:
            used.update(x["source_ids"])
            if x["corroboration"]:
                used.add(x["corroboration"])
            if x["path"][0]=="statement_history" and x["source_ids"]:
                c,f = x["key"][:2]
                v = self.pack[c+".json"]["views"][f]
                item = g.restricted.locate(v,x["path"])
                g.source_ids(item,v["statement_history"],self.sources,x["source_ids"])
        self.assertEqual(len(used),1818)
        self.assertEqual(used,self.sources.keys())
        self.assertEqual(sum(bool(x["corroboration"]) for x in self.rows),4)

    def test_replaced_source_table(self):
        v = deepcopy(self.pack["0000320193.json"]["views"]["quarterly"])
        self.assertEqual(v["summary"]["period_end"],v["statement_history"]["periods"][1])
        v["statement_history"]["sources"].reverse()
        with self.assertRaises(ValueError):
            self.stmt("0000320193","quarterly",v)

    def test_metric_layer(self):
        self.assertEqual(len(self.pack["metrics.json"]),298)
        self.assertEqual(len(self.pack["exclusions.json"]),310)
        for x in self.pack["controls.json"]:
            row = self.pack[x["layer"]+".json"][x["slot"]]
            self.assertFalse(x["allow_native_fallback"])
            for idx in x["native_paths"]:
                c,f,end,name = self.rows[idx]["key"]
                if x["key"][1]=="ttm":
                    self.assertEqual(f,"quarterly")
                    self.assertTrue(name.startswith("ttm_"))
                    self.assertEqual(self.rows[idx]["status"],"deny_absent")
                    f,name = "ttm",name[4:]
                self.assertEqual([c,f,end,name],x["key"][:4])
            if x["disposition"]=="metric_only":
                self.metric(x["key"],row)
                with self.assertRaises(ValueError):
                    self.metric(x["key"],dict(row,value=0))
            else:
                self.assertIsNone(row["value"])
                with self.assertRaises(ValueError):
                    self.metric(x["key"],self.pack["metrics.json"][0])

    def test_market_and_forward(self):
        self.assertEqual(sum(len(x["denied_keys"]) for x in self.pack["market_holds.json"]),56)
        self.assertEqual(len(self.pack["forward_holds.json"]),84)
        for k in ("market_holds.json","forward_holds.json"):
            self.assertTrue(all(x["value"] is None and x["reason"] for x in self.pack[k]))
        for x in self.pack["legacy_denials.json"]:
            self.assertFalse(x["allow_raw_export"])
            self.assertIsNone(x["implied_shares"])
            self.assertIsNone(x["valuation"])

    def test_stale_generation(self):
        with self.assertRaises(ValueError):
            g.bind(self.root,self.pin,self.meta["generation"],"wrong")
        with self.assertRaises(ValueError):
            g.bind(self.root,self.pin,{},self.meta["projection"])


if __name__=="__main__":
    unittest.main()
