from collections import Counter
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import us_metric_dependencies_scope99 as g


class Rules(unittest.TestCase):
    def test_no_growth_invention(self):
        for a,b,calc,reason in ((3,0,"yoy","zero_growth_base"),(-1,2,"qoq","sign_change"),
                                (-1,-2,"yoy","negative_growth_basis"),(0,3,"cagr_3y","zero_cagr_endpoint")):
            with self.assertRaisesRegex(ValueError,reason):
                g.growth(a,b,calc,False)
        self.assertEqual(g.growth(.25,-.25,"yoy",True),(50,"percentage_points"))
        self.assertEqual(g.growth(32,1,"cagr_5y",False),(1,"ratio"))
        with self.assertRaisesRegex(ValueError,"margin horizon"):
            g.growth(.3,.2,"cagr_1y",True)

    def test_receipt_substitution(self):
        with TemporaryDirectory() as d:
            path = Path(d)/"receipt.json"
            path.write_text("{}")
            with self.assertRaisesRegex(ValueError,"digest"):
                g.dependency_check(Path(d),None)


@unittest.skipUnless(os.getenv("DEP99"),"private packs required")
class Retained(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(os.environ["DEP99"])
        policy = Path(os.environ["POL98"])
        pack = Path(os.environ["PACK95"])
        cls.check = staticmethod(g.dependency_check(root,policy))
        cls.meta = g.read(root/"receipt.json",g.RECEIPT)
        cls.decisions = json.loads((root/"decisions.json").read_bytes())
        cls.inputs = json.loads((root/"dependencies.json").read_bytes())
        cls.rows = json.loads((root/"review.json").read_bytes())
        cls.operands = json.loads((pack/"operands.json").read_bytes())
        cls.catalog = json.loads((pack/"metrics.json").read_bytes())
        cls.inventory = json.loads((policy/"out/inventory.json").read_bytes())

    def test_all_keys_and_single_dependency_removals(self):
        count = 0
        for r in self.decisions:
            self.assertIsNone(r["value"])
            self.assertFalse(r["exportable"])
            if r["reason"]:
                self.assertIsNone(r["slot"])
                with self.assertRaisesRegex(ValueError,"held metric"):
                    self.check(r["key"],[])
                continue
            ids = sorted({self.inputs[i]["statement_id"] for i in r["operand_ids"]})
            self.assertEqual(self.check(r["key"],[]),ids)
            self.assertEqual(self.check(r["key"],ids),[])
            for i in ids:
                self.assertEqual(self.check(r["key"],[k for k in ids if k!=i]),[i])
                count += 1
        self.assertEqual(count,sum(len(set(r["input_ids"])) for r in self.rows))

    def test_ttm_hold_is_specific(self):
        held = [d for d in self.decisions if d["reason"]=="comparative_ytd_outside_statement_policy"]
        self.assertEqual(len(held),6)
        self.assertEqual({tuple(x["key"][:3]) for x in held},{("0001418135","ttm","2026-09-30")})
        self.assertEqual({x["key"][3] for x in held},{"fcf_margin","gross_margin","gross_profit",
            "operating_income","operating_margin","revenue"})
        self.assertEqual(Counter(r["calculation"] for r in self.rows if r["period_type"]=="ttm"),
                         {"actual":18,"yoy":18})
        for r in self.catalog:
            if any(self.inputs[i]["reason"] for i in r["input_ids"]):
                with self.assertRaisesRegex(ValueError,"unbound"):
                    g.calculate(r,self.inputs,self.operands)

    def test_scope_and_amounts(self):
        self.assertEqual(len(self.decisions),608)
        self.assertEqual(len(self.rows),292)
        self.assertEqual(len({v["statement_id"] for v in self.inputs.values() if not v["reason"]}),186)
        self.assertEqual(Counter(r["cik"] for r in self.rows),
                         {"0000320193":94,"0000064040":45,"0001045810":73,"0001418135":80})
        for r in self.rows:
            self.assertEqual(g.calculate(r,self.inputs,self.operands),r["value"])
            with self.assertRaisesRegex(ValueError,"result"):
                g.calculate(dict(r,value=r["value"]+1),self.inputs,self.operands)

    def test_alias_and_key_substitution(self):
        key = next(r["key"] for r in self.decisions if r["slot"] is not None)
        i, = self.check(key,[])[:1]
        alias = next(r["key"] for r in self.inventory if r["id"]==i)
        others = sorted(r["id"] for r in self.inventory if r["id"] and r["key"]==alias and r["id"]!=i)
        self.assertTrue(others)
        self.assertIn(i,self.check(key,others))
        for ids in ([i,i],[None],["0"*64],list(reversed(sorted(others+[i])))):
            with self.assertRaisesRegex(ValueError,"invalid statement selection"):
                self.check(key,ids)
        with self.assertRaisesRegex(ValueError,"unknown metric"):
            self.check(key[:-1],[])

    def test_bad_quarter_chain(self):
        r = deepcopy(next(r for r in self.rows if r["method"]=="four_contiguous_quarters"))
        refs = r["input_ids"]
        refs[1],refs[2] = refs[2],refs[1]
        with self.assertRaisesRegex(ValueError,"quarter chain"):
            g.calculate(r,self.inputs,self.operands)

    def test_reject_wrong_vintage(self):
        r = next(row for row in self.rows if row["method"]=="cumulative_difference")
        i = r["input_ids"][0]
        bad = deepcopy(self.operands[i])
        bad["payload"]["inputs"][0]["filed"]="2026-12-31"
        with self.assertRaisesRegex(ValueError,"operand"):
            g.link(i,bad,[],{},{},self.meta["cutoff"])
