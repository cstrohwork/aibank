from collections import Counter
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_periodbind_scope94 as g


class FailClosed(unittest.TestCase):
    def test_wrong_end(self):
        with self.assertRaisesRegex(ValueError,"alignment"):
            g.anchor(None,{},{"normalized":{"period_end":"2026-06-27"},
                "summary":{"period_end":"2026-06-27"},
                "statement_history":{"periods":["2026-09-26"]}},"0000320193","quarterly",{},"")

    def test_different_filing_is_not_a_pair(self):
        with self.assertRaisesRegex(ValueError,"cumulative basis"):
            g.classify(None,dict(frequency="quarterly",accession="original"),
                       [dict(accession="other")],"reported",{})


ENV = ("SCOPE83_SELECTOR","SCOPE87_MANIFEST","SCOPE88_PROJECTION",
       "SCOPE92_GUARD","SCOPE91_PACK","SCOPE94_HISTORY")


@unittest.skipUnless(all(os.getenv(k) for k in ENV),"retained pilot required")
class Periods(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        paths = [Path(os.environ[k]) for k in ENV]
        cls.pack = {}
        for name,b in g.build(*paths).items():
            (cls.root/name).write_bytes(b)
            cls.pack[name] = json.loads(b)
        cls.meta = cls.pack["receipt.json"]
        pin = g.sha((g.pilot.ROOT/"validation/2026-12-31-us-periodbind-scope94.json").read_bytes())
        cls.validate = staticmethod(g.bind(cls.root,pin,cls.meta["generation"],cls.meta["projection"],paths[-1]))
        _,cls.views = g.guard.pinned(paths[-2],g.guard.PRIOR)
        _,hist = g.guard.pinned(paths[-1],g.HISTORY)
        cls.facts = hist["facts.json"]
        cls.cells = {tuple(h["key"]):h for c in g.prior.model.PINS for h in hist[c+".json"]}
        cls.rows = cls.pack["periods.json"]

    def inputs(self,h):
        return [self.facts[k] for k in h["source_ids"]+([h["corroboration"]] if h["corroboration"] else [])]

    def args(self,x):
        c,f,_,_ = x["key"]
        item = g.guard.restricted.locate(self.views[c+".json"]["views"][f],x["path"])
        h = self.cells[tuple(x["key"])]
        return x["key"],x["path"],item,h,self.inputs(h),"statement"

    def test_every_alias(self):
        self.assertEqual(Counter(x["disposition"] for x in self.rows),
                         dict(statement_only=495,deny_absent=117,deny_held=20,deny_vintage=12))
        self.assertEqual(self.meta["basis"],dict(same_accession=383,cumulative_pair=25,comparative_instant=99))
        for x in self.rows:
            args = self.args(x)
            self.assertFalse(x["allow_fallback"])
            if x["disposition"]=="statement_only":
                self.validate(*args)
                self.assertEqual(x["value"],args[2]["value"])
            else:
                self.assertIsNone(x["value"])
                self.assertTrue(x["reason"])
                with self.assertRaises(ValueError):
                    self.validate(*args)

    def test_apple_and_filed(self):
        anchors = self.pack["anchors.json"]
        self.assertEqual(len({p["sha256"] for a in anchors for p in a["tables"].values()}),24)
        apple = next(x for x in anchors if x["cik"]=="0000320193" and x["frequency"]=="quarterly")
        self.assertEqual((apple["end"],apple["slot"],apple["accession"]),
                         ("2026-06-27",1,"0000320193-26-000020"))
        x = next(x for x in self.rows if x["anchor"]==g.digest(apple) and x["value"] is not None)
        key,path,item,h,refs,layer = self.args(x)
        with self.assertRaises(ValueError):
            self.validate([*key[:2],"2026-09-26",key[3]],path,item,h,refs,layer)
        with self.assertRaises(ValueError):
            self.validate(key,path,item,{**h,"path":h["path"][:-1]+[0]},refs,layer)

    def test_no_direct_alias_for_difference(self):
        rows = [r for r in self.rows if r["reason"]=="difference_is_not_direct_fact"]
        self.assertEqual(Counter(r["key"][-1] for r in rows),
                         dict(operating_cash_flow=3,capital_expenditure=2))
        for x in rows:
            key,path,item,h,refs,layer = self.args(x)
            self.assertIsNone(item)
            self.assertIsNotNone(h["value"])
            with self.assertRaises(ValueError):
                self.validate(key,path,refs[0],h,refs,layer)

    def test_spgi_scope(self):
        b = self.pack["bridges.json"]
        self.assertEqual(len(b),41)
        changes = {x["original"]["metric"]:(x["original"]["value"],x["comparative"]["value"])
                   for x in b.values() if not x["same_amount"]}
        self.assertEqual(changes,dict(accounts_payable=(610e6,555e6),accounts_receivable=(3441e6,3238e6),
            goodwill=(36475e6,27616e6),cash_and_equivalents=(1745e6,1707e6),
            current_liabilities=(7637e6,7638e6),property_plant_equipment=(278e6,259e6)))
        for pin,x in b.items():
            self.assertEqual(g.digest(x["comparative"]),pin)
            self.assertEqual(x["original_id"],g.digest(x["original"]))
            self.assertEqual(x["original"]["tag"],x["comparative"]["tag"])
            if not x["same_amount"]:
                self.assertEqual(x["original"]["accession"],"0000064040-26-000013")
                self.assertEqual(x["comparative"]["accession"],"0000064040-26-000058")
        equity = next(x["original"] for x in b.values() if x["original"]["cik"]=="0000064040"
                      and x["original"]["metric"]=="equity")
        self.assertEqual((equity["tag"],equity["value"]),("StockholdersEquity",31127e6))

    def test_history_closure(self):
        blocked = {tuple(r["key"]) for r in self.pack["history_veto.json"]}
        self.assertEqual(blocked,{("0000064040",f,"2025-12-31",n) for f in ("annual","quarterly")
            for n in ("cash_ratio","current_ratio","accounts_payable","accounts_receivable",
                      "goodwill","current_liabilities","cash_and_equivalents","property_plant_equipment")})
        for key,h in self.cells.items():
            args = h["key"],h["path"],h,h,self.inputs(h),"statement_history"
            if key in blocked or h["value"] is None:
                with self.assertRaises(ValueError):
                    self.validate(*args)
            else:
                self.validate(*args)

    def test_substitution(self):
        x = next(x for x in self.rows if x["basis"]=="comparative_instant" and x["value"] is not None)
        key,path,item,h,refs,layer = self.args(x)
        for value,sources,domain in ((item,refs,"metrics"),({**item,"value":0},refs,layer),
                (item,[{**refs[0],"accession":"substitution"}],layer)):
            with self.assertRaises(ValueError):
                self.validate(key,path,value,h,sources,domain)
