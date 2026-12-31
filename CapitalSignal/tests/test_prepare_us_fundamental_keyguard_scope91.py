from collections import Counter
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_keyguard_scope91 as g


class DefaultDeny(unittest.TestCase):
    def test_missing_key_and_blocked_key(self):
        for x in (None,{"disposition":"deny"}):
            with self.assertRaisesRegex(ValueError,"denied"):
                g.verify_input(x,[],{},"metrics")

    def test_no_fallback(self):
        for layer in ("statement","issuer_guidance","third_party_consensus","capital_signal_model"):
            with self.assertRaisesRegex(ValueError,"denied"):
                g.verify_input(dict(disposition="metric_only"),[],{},layer)


ENV = ("SCOPE83_SELECTOR","SCOPE87_MANIFEST","SCOPE88_PROJECTION","SCOPE91_PACK")


@unittest.skipUnless(all(os.getenv(k) for k in ENV),"private pilot and restricted input")
class Pilot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        selector,manifest,projection,root = [Path(os.environ[k]) for k in ENV]
        cls.root = root
        cls.meta,cls.original = g.pinned(root,g.PRIOR)
        cls.docs,_ = g.restricted.prior.cells.projection(projection,manifest)
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.directory = Path(cls.temp.name)
        cls.files = g.build(selector,manifest,projection,root)
        for name,b in cls.files.items():
            (cls.directory/name).write_bytes(b)
        receipt = g.pilot.ROOT/"validation/2026-12-30-us-keyguard-scope91.json"
        cls.pin = g.sha(receipt.read_bytes())
        cls.pack = {k:json.loads(v) for k,v in cls.files.items()}
        a,b = g.bind(cls.directory,cls.pin,cls.meta["generation"],cls.meta["projection"],root)
        cls.metric = staticmethod(a)
        cls.statement = staticmethod(b)

    def test_all_decisions(self):
        seen = Counter()
        for x in self.original["decisions.json"]:
            key = x["key"]
            row = self.original[x["layer"]+".json"][x["slot"]]
            if x["layer"]=="metrics":
                self.metric(key,row,"metrics")
                with self.assertRaises(ValueError):
                    self.metric(key,dict(row,value=None),"metrics")
            else:
                with self.assertRaises(ValueError):
                    self.metric(key,self.original["metrics.json"][0],"metrics")
            seen[x["layer"]] += 1
        self.assertEqual(seen,{"metrics":298,"exclusions":310})

    def test_exact_key_only(self):
        row = self.original["metrics.json"][0]
        key = list(g.pilot.key(row))
        for i in range(len(key)):
            broken = key.copy()
            broken[i] += " "
            with self.assertRaises(ValueError):
                self.metric(broken,row,"metrics")
        with self.assertRaises(ValueError):
            self.metric(key,row,"issuer_guidance")

    def test_all_paths(self):
        seen = Counter()
        for x in self.pack["native.json"]:
            key,path = x["key"],x["path"]
            c,f,_,_ = key
            item = g.restricted.locate(self.original[c+".json"]["views"][f],path)
            raw = g.restricted.locate(self.docs[c]["views"][f],path)
            if x["disposition"]=="statement_only":
                self.statement(key,path,item,"statement")
            else:
                with self.assertRaises(ValueError):
                    self.statement(key,path,raw,"statement")
            with self.assertRaises(ValueError):
                self.statement(key,path,item,"metrics")
            seen[x["disposition"]] += 1
        self.assertEqual(seen,{"statement_only":2912,"deny_absent":1042,"deny_held":50})

    def test_seven_original_numeric_conflicts(self):
        receipt = self.pack["receipt.json"]
        self.assertEqual(receipt["denied_actuals_with_original_numeric"],7)
        self.assertEqual(receipt["denied_actuals_with_retained_numeric"],0)
        for x in self.pack["controls.json"]:
            self.assertFalse(x["allow_native_fallback"])
            for i in x["native_paths"]:
                slot = self.pack["native.json"][i]
                self.assertEqual(slot["key"][2],x["key"][2])
                self.assertEqual(x["key"][4],"actual")

    def test_no_retroactive_or_forward_substitution(self):
        markets = self.pack["market_holds.json"]
        self.assertEqual(sum(len(x["denied_keys"]) for x in markets),56)
        for x in markets:
            self.assertLess(x["price_date"],x["disclosed"])
            self.assertIsNone(x["value"])
        holds = self.pack["forward_holds.json"]
        self.assertEqual(Counter(x["source_type"] for x in holds),dict.fromkeys(g.SOURCES,28))
        self.assertTrue(all(x["value"] is None and x["reason"] for x in holds))

    def test_generation_and_member_tamper(self):
        with self.assertRaises(ValueError):
            g.bind(self.directory,self.pin,dict(self.meta["generation"],sha256=""),self.meta["projection"],self.root)
        with TemporaryDirectory() as target:
            for k,b in self.files.items():
                (Path(target)/k).write_bytes(b if k!="links.json" else b"{}")
            with self.assertRaisesRegex(ValueError,"member hash"):
                g.bind(Path(target),self.pin,self.meta["generation"],self.meta["projection"],self.root)

    def test_proof(self):
        links = self.pack["links.json"]
        self.assertEqual(set(links),set(self.original["operands.json"]))
        self.assertEqual(sum(map(len,links.values())),234)
        for x in self.pack["controls.json"]:
            points = [p for oid in x["source_ids"] for p in links[oid]]
            self.assertEqual(x["latest_input_filing"],max((p["filed"] for p in points),default=None))
            self.assertTrue(all(p["filed"]<=x["key"][5] and p["cik"]==x["key"][0] for p in points))
