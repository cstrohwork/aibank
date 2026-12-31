from collections import Counter
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_firm_siena_dependencies_scope93 as d


class Phase(unittest.TestCase):
    def test_previous_inverse_rejected(self):
        prior = (d.g.BASE,{})
        with self.assertRaisesRegex(ValueError,"phase"):
            d.compare(None,d.g.INVERSE,prior,(d.g.INVERSE,{}),prior)


@unittest.skipUnless(os.getenv("SIENA93"), "private retained inputs")
class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(os.environ["SIENA93"])
        meta = json.loads(d.pinned(cls.folder/"receipt.json",d.RECEIPT))
        def read(name):
            return json.loads(d.pinned(cls.folder/name,meta["files"][name]))
        cls.routes,cls.rows,cls.excluded = read("routes.json"),read("positions.json"),read("excluded.json")
        clocks = read("clocks.json")
        base = Path(os.environ["TRANSPORT68"])
        raw = d.positions(base,json.loads(d.pinned(base/"receipt.json",meta["transport"])),cls.routes)
        cls.before, cls.after = {}, {}
        for k,parts in raw.items():
            for i,rows in enumerate(parts):
                rows.sort(key=lambda r:(r[0 if k==d.REPORTER else 2],r[6],r[7]))
                parts[i] = [r[:11]+[None]+r[12:] for r in rows]
            cls.before[k] = (cls.routes[k]["policy"],parts)
            cls.after[k] = (cls.routes[k]["policy"],[[clocks[r[0]] if r[6]==d.FILING else r
                                                     for r in part] for part in parts])
        cls.shared = "cusip:31946M103"
        cls.pin = d.digest(b"test control only")

    def compare(self,after,back=None):
        return d.compare(self.folder,self.pin,(d.g.BASE,self.before),(self.pin,after),
                         (d.g.BASE,self.before if back is None else back))

    def test_scope(self):
        self.assertEqual(len(self.rows),12453)
        self.assertEqual(len({(r[4],r[5]) for r in self.rows}),12453)
        self.assertEqual(sum(r[4]==d.FILING for r in self.rows),101)
        self.assertEqual(Counter(v["status"] for v in self.routes.values() if v["shared"]),
                         dict(hold=40,unassessed=27))
        self.assertEqual(len(self.routes),102)
        self.assertEqual(Counter(r[6] for r in self.rows),dict(original=11827,replace=625,add=1))

    def test_negative_keys(self):
        self.assertEqual(len({r[0] for r in self.excluded}),7)
        self.assertEqual(Counter(r[3] for r in self.excluded),dict(manager_role=12,additive_chain_review_hold=2))
        self.assertTrue({(r[1],r[2]) for r in self.excluded}.isdisjoint((r[4],r[5]) for r in self.rows))
        self.assertEqual(self.routes[self.shared]["excluded"],5)

    def test_reciprocal(self):
        self.assertIsNone(self.compare(self.after))
        for sid,v in self.routes.items():
            if sid == d.REPORTER:
                continue
            i,j,rank,n,k = v["targets"][0]
            row = self.after[sid][1][i][j]
            self.assertEqual((row[0],row[7]),(k,n))
            self.assertIn(row,self.after[d.REPORTER][1][i])
            self.assertEqual(row[12:15],["2026-11-10",None,"2026-11-10T07:23:52-05:00"])

    def test_partial_and_policy(self):
        after = self.after.copy()
        after.pop(self.shared)
        with self.assertRaisesRegex(ValueError,"route scope"):
            self.compare(after)
        after[self.shared] = ("0"*64,self.after[self.shared][1])
        with self.assertRaisesRegex(ValueError,"shared policy"):
            self.compare(after)

    def test_missing_reciprocal(self):
        after = self.after.copy()
        after[self.shared] = self.before[self.shared]
        with self.assertRaisesRegex(ValueError,"collateral drift"):
            self.compare(after)

    def test_neighbor_and_inverse(self):
        after = self.after.copy()
        after[self.shared] = deepcopy(after[self.shared])
        row = next(r for part in after[self.shared][1] for r in part if r[6]!=d.FILING)
        row[13] = "2027-01-01"
        with self.assertRaisesRegex(ValueError,"collateral drift"):
            self.compare(after)
        with self.assertRaisesRegex(ValueError,"inverse"):
            self.compare(self.after,after)
