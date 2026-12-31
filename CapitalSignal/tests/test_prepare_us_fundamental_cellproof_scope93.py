from collections import Counter
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_cellproof_scope93 as g


class SourceTests(unittest.TestCase):
    def test_unbound_or_ambiguous(self):
        for candidates in ([],[{},{}]):
            with self.assertRaisesRegex(ValueError,"ambiguous"):
                g.bind_refs([["ref"]],{("issuer",("ref",)):candidates},"issuer","2026-12-27")

    def test_negative_base(self):
        cells = {"net_income":[1,"USD","",None,[1]],"revenue":[-1,"USD","",None,[2]]}
        with self.assertRaisesRegex(ValueError,"ratio"):
            g.derive("net_margin",[-1,"ratio","","derived: net_income/revenue",[1,2]],cells)


ENV = ("SCOPE83_SELECTOR","SCOPE87_MANIFEST","SCOPE91_PACK","SCOPE92_GUARD","SCOPE93_PACK")


@unittest.skipUnless(all(os.getenv(k) for k in ENV),"private sealed sources")
class History(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tempfile import TemporaryDirectory
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        cls.pack = {}
        for k,b in g.build(*(Path(os.environ[k]) for k in ENV)).items():
            (cls.root/k).write_bytes(b)
            cls.pack[k] = json.loads(b)
        receipt = g.pilot.ROOT/"validation/2026-12-30-us-cellproof-scope93.json"
        cls.pin = g.sha(receipt.read_bytes())
        cls.meta = cls.pack["receipt.json"]
        cls.validate = staticmethod(g.bind(cls.root,cls.pin,cls.meta["generation"],cls.meta["projection"]))
        cls.rows = [x for c in g.model.PINS for x in cls.pack[c+".json"]]
        cls.facts = cls.pack["facts.json"]

    def inputs(self,x):
        return [self.facts[k] for k in x["source_ids"]+([x["corroboration"]] if x["corroboration"] else [])]

    def test_exact_cover(self):
        self.assertEqual(len(self.rows),3360)
        self.assertEqual(Counter(x["disposition"] for x in self.rows),
                         dict(deny_held=30,deny_absent=925,statement_only=2405))
        seen = set()
        for x in self.rows:
            args = x["key"],x["path"],x,self.inputs(x),"statement_history"
            self.assertFalse(x["allow_metric_fallback"])
            if x["disposition"]=="statement_only":
                self.validate(*args)
                self.assertIsNotNone(x["value"])
                self.assertEqual(x["last_filed"],max(r["filed"] for r in args[3]))
                seen.update(g.sha(g.encode(r)) for r in args[3])
            else:
                self.assertTrue(x["reason"])
                self.assertIsNone(x["value"])
                self.assertFalse(args[3])
                with self.assertRaises(ValueError):
                    self.validate(*args)
        self.assertEqual(seen,set(self.facts))
        self.assertEqual(len(seen),1824)

    def test_kdp_quarter_comparatives(self):
        matches = [x for x in self.rows if x["corroboration"]]
        self.assertEqual({x["key"][2] for x in matches},{"2025-03-31","2025-06-30","2026-03-31","2026-06-30"})
        for x in matches:
            self.assertEqual(x["key"][0],"0001418135")
            a,b,proof = self.inputs(x)
            self.assertEqual(a["value"],proof["value"])
            self.assertEqual(proof["accession"],b["accession"])
            self.assertNotEqual(a["accession"],b["accession"])
            with self.assertRaisesRegex(ValueError,"sequence"):
                self.validate(x["key"],x["path"],x,[a,b],"statement_history")

    def test_cumulative_differences(self):
        rows = [x for x in self.rows if x["method"]=="cumulative_difference"]
        self.assertEqual(len(rows),128)
        for x in rows:
            a,b = self.inputs(x)
            self.assertEqual(x["value"],a["value"]-b["value"])
            args = x["key"][3],"quarterly",x["key"][2],[x["value"],x["unit"],x["start"],x["method"],[0,1]]
            for change in (dict(tag="wrong"),dict(start_date=""),dict(filed="2027-01-01")):
                with self.assertRaises(ValueError):
                    g.base(*args,[a,dict(b,**change)])

    def test_no_metric_or_raw_substitution(self):
        row = next(x for x in self.rows if len(x["source_ids"])==4)
        inputs = self.inputs(row)
        for change in ({"path":row["path"][:-1]+[True]}, {"value":None},{"unit":"EUR"}):
            with self.assertRaises(ValueError):
                self.validate(row["key"],row["path"],dict(row,**change),inputs,"statement_history")
        for layer in ("metrics","statement","raw","issuer_guidance","capital_signal_model"):
            with self.assertRaises(ValueError):
                self.validate(row["key"],row["path"],row,inputs,layer)
        for bad in (inputs[::-1],inputs[:-1],inputs+[inputs[0]],[dict(inputs[0],frame="x")]+inputs[1:]):
            with self.assertRaises(ValueError):
                self.validate(row["key"],row["path"],row,bad,"statement_history")

    def test_generation(self):
        with self.assertRaises(ValueError):
            g.bind(self.root,self.pin,dict(self.meta["generation"],manifest_sha256=""),self.meta["projection"])
        with self.assertRaises(ValueError):
            g.bind(self.root,self.pin,self.meta["generation"],"")
