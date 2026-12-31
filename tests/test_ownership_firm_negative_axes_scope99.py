from copy import deepcopy
import gzip
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_firm_negative_axes_scope99 as c


class Guard(unittest.TestCase):
    def test_bad_ordinal(self):
        for n in (False,True,0,-1,1.0,"1"):
            with self.assertRaises(ValueError):
                c.base.key("0002012031-26-000005",n)

    def test_guess_denial(self):
        for flags in [(True,False),(False,True),(True,1),(None,True),(True,)]:
            with self.assertRaises(ValueError):
                c.verify({"x":{}},[],{},{"x":flags},{})


@unittest.skipUnless(os.getenv("ROOT99"),"requires retained market and sidecars")
class Retained(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pyarrow as pa
        import pyarrow.compute as pc
        import pyarrow.parquet as pq
        cls.root = root = Path(os.environ["ROOT99"])
        cls.deny,cls.neg = c.packet(root/"scope99/out")
        cls.parts = {k:[[],[],[]] for k,x in cls.deny.items() if x["sidecar"]!="hold"}
        cls.obs = dict.fromkeys(cls.deny,(True,True))
        data = c.pinned(root/"scope91/out/successor-ordered.jsonl.gz",
                        json.loads(c.pinned(root/"scope94/out/receipt.json",c.PHASES))["proposed"][-1])
        cls.orders = {x["identity"]:x for x in map(json.loads,gzip.decompress(data).splitlines())
                      if x["identity"] in cls.parts}
        groups = json.loads(gzip.decompress(c.pinned(root/"scope87/out/filings.json.gz",c.base.TRANSPORT)))
        held = {(r[0],r[1]) for r in cls.neg}
        f = pq.ParquetFile(root/"scope96/ownership-firm.parquet")
        keys = pa.array(sorted(cls.parts))
        cls.hits = []
        for b in f.iter_batches(32768,use_threads=False):
            mask = pc.or_(pc.is_in(b.column(1),keys),pc.is_in(b.column(3),keys))
            for r in zip(*(x.to_pylist() for x in b.filter(mask).columns[1:]),strict=True):
                if r[6:8] in held:
                    if r[0] in cls.orders:
                        cls.hits.append(r)
                    continue
                cls.parts[r[0]][groups[r[6]]["part"]].append(r)
        for parts in cls.parts.values():
            for p in parts:
                p.sort(key=lambda r:(r[2],r[6],r[7]))

    def test_replay(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/"out"
            c.build(self.root,out)
            self.assertEqual(c.packet(out),(self.deny,self.neg))

    def test_partial_security(self):
        self.assertEqual(len(self.hits),38)
        self.assertEqual(sum(len(p) for parts in self.parts.values() for p in parts),391)
        self.assertEqual(c.verify(self.deny,self.neg,self.orders,self.obs,self.parts),(3037,94))
        entry = self.deny["cusip:38747R710"]
        i, = entry["negative_indices"]
        self.assertEqual(self.neg[i][:3],["0002012031-26-000005",551,"cusip:38747R710"])
        self.assertEqual((entry["physical"],entry["market"]),(22,23))

    def test_reinsert(self):
        parts = deepcopy(self.parts)
        r = self.hits[0]
        parts[r[0]][0].append(r)
        with self.assertRaisesRegex(ValueError,"unexpected projection"):
            c.verify(self.deny,self.neg,self.orders,self.obs,parts)

    def test_omission(self):
        obs = self.obs.copy()
        obs.popitem()
        with self.assertRaisesRegex(ValueError,"incomplete"):
            c.verify(self.deny,self.neg,self.orders,obs,self.parts)

    def test_absent(self):
        parts = deepcopy(self.parts)
        k = next(k for k in parts if k.startswith("cik:"))
        parts[k][0].append(self.hits[0])
        with self.assertRaisesRegex(ValueError,"absent"):
            c.verify(self.deny,self.neg,self.orders,self.obs,parts)

    def test_order(self):
        parts = deepcopy(self.parts)
        next(p for v in parts.values() for p in v if len(p)>1).reverse()
        with self.assertRaisesRegex(ValueError,"part order"):
            c.verify(self.deny,self.neg,self.orders,self.obs,parts)

    def test_stale_manifest(self):
        with self.assertRaisesRegex(ValueError,"phase assets"):
            c.observe(None,self.root/"scope94/out","inverse",b"{}",[],None,None,None)
