import gzip
import json
import os
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_firm_siena_policy_scope94 as v


class Denials(unittest.TestCase):
    def test_nonshared(self):
        for shared in (False,True):
            routes = {"k":dict(status="unassessed",policy="a"*64,shared=shared)}
            for bad in ("",None,True,["a"*64],"b"*64):
                with self.assertRaises(ValueError):
                    v.policies(routes,{"k":(bad,[])})


@unittest.skipUnless(os.getenv("ROOT94"),"private retained controls")
class Packet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(os.environ["ROOT94"])
        cls.old = root/"scope93/out"
        cls.folder = root/"scope94/out"
        cls.meta = json.loads(v.pinned(cls.folder/"receipt.json",v.RECEIPT))
        cls.routes,clocks = v.records(cls.old)
        base = root/"Scope68/transport"
        transport = json.loads(v.pinned(base/"receipt.json",json.loads(
            v.pinned(cls.old/"receipt.json",v.d.RECEIPT))["transport"]))
        blocks = v.d.positions(base,transport,cls.routes)
        gates = dict(map(json.loads,gzip.decompress((root/"scope91/out/successor-routes.jsonl.gz").read_bytes()).splitlines()))
        orders = {x["identity"]:x for x in map(json.loads,gzip.decompress(
            (root/"scope91/out/successor-ordered.jsonl.gz").read_bytes()).splitlines())}
        cls.pre,cls.post = {},{}
        for k,parts in blocks.items():
            for i,rows in enumerate(parts):
                rows.sort(key=lambda r:(r[0 if k==v.d.REPORTER else 2],r[6],r[7]))
                parts[i] = [r[:11]+[None]+r[12:] for r in rows]
            cls.pre[k] = (gates[k],orders[k],True,parts)
            cls.post[k] = (gates[k],orders[k],True,[[clocks[r[0]] if r[6]==v.d.FILING else r
                                                    for r in part] for part in parts])
        with ZipFile(os.environ["LEAD94"]) as z:
            cls.phase = z.read("phase.json")
        with ZipFile(os.environ["BASE94"]) as z:
            cls.base = z.read("successor-manifest.json")

    def test_all_phases(self):
        assets = self.meta["before_and_restored"]
        before = v.observe(self.folder,"before",self.base,assets,self.pre)
        after = v.observe(self.folder,"proposed",self.phase,self.meta["proposed"],self.post)
        inverse = v.observe(self.folder,"inverse",self.base,assets,self.pre)
        self.assertIsNone(v.compare(self.old,v.TARGET,before,after,inverse))

    def test_all_target_policy_hashes(self):
        obs = {k:(r["policy"],[]) for k,r in self.routes.items()}
        self.assertEqual(sum(not r["shared"] for r in self.routes.values()),35)
        for k in obs:
            for bad in ("0"*64,None):
                with self.assertRaisesRegex(ValueError,"policy digest"):
                    v.policies(self.routes,{**obs,k:(bad,[])})

    def test_target_status(self):
        k = v.d.REPORTER
        p,o,_,rows = self.post[k]
        changed = dict(p,status="approved")
        for data in ((changed,dict(o,status="approved",policy_sha256=v.digest(v.line(changed))),True,rows),
                     (p,o,False,rows),(p,dict(o,parts=[]),True,rows)):
            with self.assertRaisesRegex(ValueError,"denial evidence"):
                v.observe(self.folder,"proposed",self.phase,self.meta["proposed"],{**self.post,k:data})

    def test_phase_swap(self):
        for i in range(5):
            assets = self.meta["proposed"].copy()
            assets[i] = "1"*64
            with self.assertRaisesRegex(ValueError,"assets"):
                v.observe(self.folder,"proposed",self.phase,assets,self.post)
        with self.assertRaisesRegex(ValueError,"assets"):
            v.observe(self.folder,"inverse",self.phase,self.meta["proposed"],self.post)

    def test_quantity_and_ordinal(self):
        for i,bad in ((4,"999"),(5,"999"),(7,0),(15,"0"*64)):
            obs = {k:(p["policy"],self.pre[k][3]) for k,p in self.routes.items()}
            post = {k:(p["policy"],self.post[k][3]) for k,p in self.routes.items()}
            k = v.d.REPORTER
            policy,parts = post[k]
            copy = [[r.copy() for r in part] for part in parts]
            copy[1][0][i] = bad
            post[k] = (policy,copy)
            prior = v.g.BASE,obs
            with self.assertRaisesRegex(ValueError,"collateral drift"):
                v.compare(self.old,v.TARGET,prior,(v.TARGET,post),prior)

    def test_full_adapter_rejects_bad_nonshared_hash(self):
        obs = {k:(p["policy"],self.pre[k][3]) for k,p in self.routes.items()}
        post = {k:(p["policy"],self.post[k][3]) for k,p in self.routes.items()}
        prior = v.g.BASE,obs
        for k,r in self.routes.items():
            if not r["shared"]:
                for bad in (None,"malformed","0"*64):
                    altered = dict(post)
                    altered[k] = (bad,post[k][1])
                    with self.assertRaisesRegex(ValueError,"policy digest"):
                        v.compare(self.old,v.TARGET,prior,(v.TARGET,altered),prior)
