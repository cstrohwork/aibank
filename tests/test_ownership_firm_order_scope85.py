from collections import Counter
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import unittest

from scripts import prepare_ownership_firm_order_scope85 as g


class Boundary(unittest.TestCase):
    def test_numeric_order(self):
        a = ("cik:0000000001","0000000001-26-000001",2,b"a")
        b = (*a[:2],10,b"b")
        self.assertEqual(g.sequence([a,b])[0],2)
        for rows in ([b,a],[a,a],[(*a[:2],True,b"a")],[(*a[:2],"2",b"a")]):
            with self.assertRaises(ValueError):
                g.sequence(rows)


@unittest.skipUnless(os.getenv("ORDER85") and os.getenv("TRANSPORT68"),"private ranges")
class Real(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(os.environ["ORDER85"])
        raw = (cls.folder/"receipt.json").read_bytes()
        cls.pin = sha256(raw).hexdigest()
        cls.meta = json.loads(raw)
        t = Path(os.environ["TRANSPORT68"])
        info = json.loads(g.read(t/"receipt.json",cls.meta["transport"]))
        cls.targets = info["anchors"]
        cls.groups = {k:[[],[],[]] for k in [*cls.targets,"cik:0000796848"]}
        starts = tuple(('["'+k+'"').encode() for k in cls.targets)
        for i,p in enumerate(info["parts"]):
            for ch in p["chunks"]:
                b = gzip.decompress(g.read(t/ch["file"],ch["sha256_gz"]))
                for line in b.splitlines():
                    if line.startswith(starts) or b'"cik:0000796848"' in line:
                        r = json.loads(line)[:11]
                        for k in (r[0],r[2]):
                            if k in cls.groups:
                                cls.groups[k][i].append(r)
        for k,groups in cls.groups.items():
            for rows in groups:
                rows.sort(key=lambda r:(r[2 if k.startswith("cusip:") else 0],r[6],r[7]))

    def test_all_anchors_and_boundaries(self):
        for k,parts in self.groups.items():
            rows = sum(parts,[])
            if k in self.targets:
                self.assertEqual(list(map(len,parts)),self.targets[k])
                for i in (len(parts[0]),len(parts[0])+len(parts[1])):
                    self.assertLess(rows[i-1][2],rows[i][2])
            else:
                self.assertEqual(len(rows),1513)
            self.assertIn(g.verify(self.folder,self.pin,g.TAG,k,parts,rows),("hold","unassessed"))

    def test_same_multiset_wrong_order(self):
        k = "cusip:49271V100"
        parts = self.groups[k]
        rows = sum(parts,[])
        for i in (0,len(parts[0])-1,len(parts[0])+len(parts[1])-1):
            broken = rows.copy()
            broken[i],broken[i+1] = broken[i+1],broken[i]
            with self.assertRaisesRegex(ValueError,"order"):
                g.verify(self.folder,self.pin,g.TAG,k,parts,broken)

    def test_wrong_physical_part(self):
        k = "cusip:037833100"
        a,b,c = self.groups[k]
        rows = a+b+c
        for p in ([a,b],[a[:-1],a[-1:]+b,c],[b,a,c],[a,b,c[::-1]]):
            with self.assertRaises(ValueError):
                g.verify(self.folder,self.pin,g.TAG,k,p,rows)

    def test_no_cross_generation(self):
        k = "cusip:67066G104"
        p = self.groups[k]
        for pin,gen in ((self.pin,"old"),("0"*64,g.TAG)):
            with self.assertRaises(ValueError):
                g.verify(self.folder,pin,gen,k,p,sum(p,[]))

    def test_residual(self):
        files = self.meta["files"]
        reports = json.loads(g.read(self.folder/"accessions.json",files["accessions.json"]))
        name = "residual.jsonl.gz"
        data = gzip.decompress(g.read(self.folder/name,files[name]))
        keys = list(map(json.loads,data.splitlines()))
        self.assertEqual(len({tuple(x[:2]) for x in keys}),18070)
        expected = {a:x["rows"] for a,x in reports.items() if x["review"]=="source_review_required"}
        self.assertEqual(len(expected),59)
        self.assertEqual(Counter(x[0] for x in keys),expected)
        for a,j,s,r,p,si,ri,pin in keys:
            self.assertEqual(r,"cik:"+reports[a]["cik"])
            for position in (si,ri):
                self.assertGreaterEqual(position[0],position[1])
                self.assertIn(position[2],("hold","unassessed"))
            self.assertEqual(len(pin),64)
