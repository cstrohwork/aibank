from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_firm_singleton_scope88 as g


class Identity(unittest.TestCase):
    def test_checksum(self):
        for value in ("09077B104","92941V308"):
            self.assertTrue(g.valid(value))
        for value in ("9077B104","09077B105","09077b104","09077B10A"):
            self.assertFalse(g.valid(value))


@unittest.skipUnless(os.getenv("SINGLE88"),"private evidence needed")
class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=Path(os.environ["SINGLE88"])
        cls.pin="1cc5b9af368922564be6f3c235328772085aa1b3d157d8105122acd2c40cde24"
        info=json.loads(g.pinned(cls.root/"receipt.json",cls.pin))
        cls.packets=json.loads(g.pinned(cls.root/"packets.json",info["files"]["packets.json"]))
        cls.routes=json.loads(g.pinned(cls.root/"routes.json",info["files"]["routes.json"]))
        cls.expected={k:r["candidate"]["rows"] for k,r in cls.routes.items() if r["candidate"]}
        cls.reporter="cik:0002054410"
        cls.src=cls.packets["0001636587-26-000102"]
        cls.before={k:[r[:11]+[None]*5 for r in cls.src["rows"] if k in (r[0],r[2])]
                    for k in cls.expected}

    def test_reciprocal(self):
        self.assertEqual(set(self.expected),{self.reporter,"cusip:09077B104","cusip:92941V308"})
        g.compare(self.root,self.pin,g.GROUP,self.before,self.expected)
        rows=self.expected[self.reporter]
        self.assertEqual({r[7] for r in rows},set(range(1,23)))
        self.assertEqual(sum(g.Decimal(r[5]) for r in rows),363951897)
        for k,j in (("cusip:09077B104",5),("cusip:92941V308",21)):
            r,=self.expected[k]
            self.assertEqual(r[7],j)
            self.assertIn(r,rows)
            self.assertEqual(r[12:15],["2026-11-16",None,"2026-11-16T10:22:05-05:00"])
            self.assertEqual(r[15],self.src["report"]["raw_sha256"])

    def test_hold_scope(self):
        self.assertEqual(len(self.routes),51)
        self.assertEqual(sum(len(x["lines"]) for x in self.packets.values()),190)
        self.assertEqual(sum(len(x["rows"]) for x in self.packets.values() if x["reasons"]),194)
        for x in self.packets.values():
            for k in [x["reporter"],*x["targets"]]:
                self.assertFalse(self.routes[k]["approved"])
                self.assertEqual(self.routes[k]["candidate"] is None,bool(x["reasons"]))
        self.assertIn("instrument",self.packets["0001747744-26-000006"]["reasons"])
        self.assertIn("discretion",self.packets["0001193125-26-444564"]["reasons"])

    def test_incomplete_or_extra(self):
        for k in (self.reporter,"cusip:09077B104","cusip:92941V308","cusip:45783C101"):
            after=dict(self.expected)
            if k in after:
                del after[k]
            else:
                after[k]=[]
            with self.assertRaisesRegex(ValueError,"route scope"):
                g.compare(self.root,self.pin,g.GROUP,self.before,after)

    def test_mutated_evidence(self):
        for i,bad in ((7,1.0),(10,"2026-06-30"),(12,None),(13,"2026-11-16"),
                      (14,"2026-11-16T10:22:05Z"),(15,"0"*64)):
            after=deepcopy(self.expected)
            after[self.reporter][0][i]=bad
            with self.assertRaisesRegex(ValueError,"clock drift"):
                g.compare(self.root,self.pin,g.GROUP,self.before,after)

    def test_order(self):
        before=deepcopy(self.before)
        before[self.reporter].reverse()
        with self.assertRaisesRegex(ValueError,"physical drift"):
            g.compare(self.root,self.pin,g.GROUP,before,self.expected)

    def test_generation(self):
        with self.assertRaisesRegex(ValueError,"stale"):
            g.compare(self.root,self.pin,"previous",self.before,self.expected)
        with self.assertRaisesRegex(ValueError,"digest"):
            g.compare(self.root,"0"*64,g.GROUP,self.before,self.expected)
