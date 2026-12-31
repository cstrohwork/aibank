from collections import Counter
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_restricted_scope90 as r


class Checks(unittest.TestCase):
    def test_negative_index(self):
        h = dict(statements={},derived=dict(x=[[3,"USD","","reported",[-1]]]),
                 periods=["2025-12-31"],sources=[["ref"]])
        with self.assertRaisesRegex(ValueError,"source index"):
            r.remap(h)

    def test_collision_and_injected_zero(self):
        entry = dict(key=["a"]*7,value=None,status="preserve_null",reason="missing")
        with self.assertRaisesRegex(ValueError,"decision key"):
            r.decisions([], [entry,entry], {})
        with self.assertRaisesRegex(ValueError,"held numeric"):
            r.decisions([], [dict(entry,value=0)], {})


ENV = ("SCOPE87_MANIFEST","SCOPE88_PROJECTION","SCOPE90_PACK")


@unittest.skipUnless(all(os.getenv(k) for k in ENV),"private projection and prior")
class Pilot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        manifest,projection,root = map(lambda k:Path(os.environ[k]),ENV)
        cls.files = r.build(manifest,projection,root)
        cls.docs,_ = r.prior.cells.projection(projection,manifest)
        cls.guards = json.loads((root/"native_holds.json").read_bytes())
        cls.pack = {k:json.loads(v) for k,v in cls.files.items()}

    def test_exact(self):
        expected = r.prior.pilot.ROOT/"validation/2026-12-30-us-restricted-scope90.json"
        self.assertEqual(expected.read_bytes(),self.files["receipt.json"])
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            for k,v in self.files.items():
                (path/k).write_bytes(v)
            r.prior.six.verify(path,self.files)
            (path/"decisions.json").write_bytes(b"[]")
            with self.assertRaisesRegex(ValueError,"pack drift"):
                r.prior.six.verify(path,self.files)

    def test_native_paths(self):
        tally = Counter()
        for x in self.pack["holds.json"]:
            c,f,end,name = x["key"]
            original = self.docs[c]["views"][f]
            filtered = self.pack[c+".json"]["views"][f]
            self.assertEqual(r.sha(r.encode(r.locate(original,x["path"]))),x["source_sha256"])
            self.assertIsNone(r.locate(filtered,x["path"]))
            self.assertTrue(x["reason"])
            tally[x["path"][0]] += 1
        self.assertEqual(tally,dict(statement_history=30,normalized=11,summary=9))
        apple = self.pack["0000320193.json"]["views"]["quarterly"]
        self.assertEqual(apple["statement_history"]["periods"][:2],["2026-09-26","2026-06-27"])
        self.assertEqual(apple["summary"]["period_end"],"2026-06-27")
        self.assertIsNone(apple["statement_history"]["statements"]["income_statement"]["cost_of_revenue"][1])

    def test_all_surviving_references(self):
        count = 0
        for c,d in self.docs.items():
            for f,v in d["views"].items():
                result = self.pack[c+".json"]["views"][f]
                self.assertNotIn("filed",result)
                self.assertNotIn("historical_fiscal_multiples",self.pack[c+".json"])
                h,old = result["statement_history"],v["statement_history"]
                used = set()
                for path,series in r.history_slots(h):
                    for i,cell in enumerate(series):
                        if cell is None:
                            continue
                        src = r.locate(old,path)[i]
                        self.assertEqual(cell[:4],src[:4])
                        self.assertEqual([h["sources"][j] for j in cell[4]],
                                         [old["sources"][j] for j in src[4]])
                        used.update(cell[4])
                        count += 1
                self.assertEqual(used,set(range(len(h["sources"]))))
                self.assertEqual(r.coverage(result),result["summary"]["statement_coverage"]["available"])
        self.assertEqual(count,2405)
        for x in self.pack["filed_pointers.json"]:
            table = r.locate(self.docs[x["cik"]],x["path"])
            self.assertEqual(r.sha(r.encode(table)),x["sha256"])
            self.assertNotIn("rows",x)
            self.assertNotIn("rows_json",x)

    def test_missing_alias_fails(self):
        guards = deepcopy(self.guards)
        key,path,pin = guards["aliases"].pop(0)
        c,f = key[:2]
        v = deepcopy(self.docs[c]["views"][f])
        with self.assertRaisesRegex(ValueError,"held name"):
            r.suppress(v,c,f,guards)

    def test_shifted_period_fails(self):
        c,f = "0000320193","quarterly"
        v = deepcopy(self.docs[c]["views"][f])
        v["statement_history"]["periods"].reverse()
        with self.assertRaisesRegex(ValueError,"held history"):
            r.suppress(v,c,f,self.guards)

    def test_exact_metric_partition(self):
        ledger = self.pack["decisions.json"]
        self.assertEqual(len(set(tuple(x["key"]) for x in ledger)),608)
        self.assertEqual(Counter(x["layer"] for x in ledger),dict(metrics=298,exclusions=310))
        for x in ledger:
            src = self.pack[x["layer"]+".json"][x["slot"]]
            self.assertEqual(x["sha256"],r.sha(r.encode(src)))
            self.assertEqual(x["value"],src["value"])
            if x["layer"]=="exclusions":
                self.assertIsNone(x["value"])
                self.assertTrue(x["reason"])
        self.assertEqual(sum(x["status"]=="hold_quarter_sum_difference" for x in ledger),6)
        self.assertEqual(sum(x["status"]=="retrospective_only" for x in ledger),4)
        self.assertEqual(sum(x["status"]=="prior_vintage_hold" for x in ledger),4)
        self.assertEqual(sum(x["key"][4]=="point_in_time_valuation" and x["value"] is None
                             for x in ledger),52)
