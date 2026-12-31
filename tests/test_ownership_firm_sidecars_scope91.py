import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_firm_sidecars_scope91 as g


class Pins(unittest.TestCase):
    def test_missing_pair(self):
        with self.assertRaisesRegex(ValueError,"pair"):
            g.read_pair({"routes":b""},{})


@unittest.skipUnless(os.getenv("SIDES91"),"retained handoff needed")
class Custody(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(os.environ["SIDES91"])
        cls.root = Path(os.environ["INPUT91"])
        cls.a,cls.b = g.manifests(Path(os.environ["LEAD89"]))
        def pair(name):
            return {k:(cls.folder/(name+"-"+k+".jsonl.gz")).read_bytes()
                    for k in ("routes","ordered")}
        cls.first,cls.last = pair("prior"),pair("successor")
        cls.before = g.read_pair(cls.first,cls.a)
        cls.after = g.read_pair(cls.last,cls.b)
        cls.ledger = json.loads(g.pinned(cls.root/"scope90/out/ledger.json",g.LEDGER))
        cls.targets = json.loads(g.pinned(cls.root/"scope89/out/routes.json",g.P89))

    def test_diff(self):
        delta = g.audit(self.before,self.after,self.ledger,self.targets)
        self.assertEqual(delta,json.loads((self.folder/"changes.json").read_bytes()))
        self.assertEqual(len(delta),159)
        self.assertEqual({k for k,v in delta.items() if v["local_only"]=="approved"},g.NEW)
        self.assertEqual(len({v["source"] for v in delta.values()}),52)
        self.assertEqual(sum(v["local_only"]=="hold" for v in delta.values()),156)
        self.assertTrue(all(not v["admitted"] for v in delta.values()))
        self.assertEqual(sum(v["rows"] for k,v in self.after[0].items()
                             if k.startswith("cik:")),3426412)

    def test_wrong_phase_and_corruption(self):
        for k in self.first:
            for bad in (self.first[k],self.last[k][:-1],self.last[k]+b"0"):
                with self.assertRaisesRegex(ValueError,"sidecar"):
                    g.read_pair({**self.last,k:bad},self.b)
        with self.assertRaisesRegex(ValueError,"sidecar"):
            g.read_pair(self.last,self.a)

    def test_non_target(self):
        p,o = self.after
        key = next(k for k in p if k not in self.ledger and p[k]["status"]=="hold")
        for changed in ("unassessed","approved"):
            altered = dict(p)
            altered[key] = dict(p[key],status=changed)
            with self.assertRaises(ValueError):
                g.audit(self.before,(altered,o),self.ledger,self.targets)

    def test_clock_and_order(self):
        p,o = self.after
        for k in sorted(g.OLD|g.NEW):
            for change in ({"clocks_sha256":"0"*64},{"whole":[0,""]}):
                altered = dict(o)
                altered[k] = {**o[k],**change}
                with self.assertRaises(ValueError):
                    g.audit(self.before,(p,altered),self.ledger,self.targets)

    def test_all_other_holds(self):
        for k in ("cusip:037833100","cusip:49271V100","cusip:67066G104","cusip:78409V104"):
            self.assertEqual(self.before[0][k],self.after[0][k])
            self.assertNotEqual(self.after[0][k]["status"],"approved")
