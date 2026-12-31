"""Route fixtures from the retained firm transport, never host evidence."""
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_firm_successor_scope90 as g

PIN = "02bf567e6f7b819cf53a9a39916091e970de3a9763acb9629604aa8dd9464490"


class Checkout(unittest.TestCase):
    def test_predecessors(self):
        g.pinned(Path(g.source.__file__),g.BUILDER)
        g.pinned(Path(g.source.__file__).with_name("prepare_ownership_firm_singleton_scope88.py"),
                 g.source.CODE)


@unittest.skipUnless(os.getenv("TRANS90"),"private proof required")
class Handoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["TRANS90"])
        cls.meta = json.loads(g.pinned(cls.root/"receipt.json",PIN))
        with ZipFile(os.environ["LEAD89"]) as z:
            cls.before = z.read("scope88-review-relocated.json")
            cls.after = z.read("scope89-private-review-reciprocal.json")
        src = Path(os.environ["SINGLE89"])
        packets = json.loads((src/"packets.json").read_bytes())
        routes = json.loads((src/"routes.json").read_bytes())
        cls.old,cls.new = {},{}
        cls.key = "cik:0001657428"
        for packet in packets.values():
            for axis in [packet["reporter"],*packet["targets"]]:
                proof = routes[axis]
                prior = [r[:11]+[None]*5 for r in packet["rows"] if axis in (r[0],r[2])]
                cls.old[axis] = [[],[],[]]
                cls.old[axis][proof["part"]] = prior
                cls.new[axis] = deepcopy(cls.old[axis])
                if proof["candidate"]:
                    cls.new[axis][proof["part"]] = proof["candidate"]["rows"]

    def run_check(self, phase, doc, routes, hashes=None):
        if hashes is None:
            hashes = [x["sha256"] for x in json.loads(doc)["ranges"]]
        g.compare(self.root,PIN,doc,hashes,routes,phase)

    def test_cycle(self):
        self.run_check("prior", self.before,self.old)
        self.run_check("successor",self.after,self.new)
        self.run_check("inverse",self.before,self.old)
        changed = {k for k in self.new if self.new[k]!=self.old[k]}
        self.assertEqual(changed,{self.key,"cusip:30262F205","cusip:89389N103"})
        clocks = json.loads(g.pinned(self.root/"clocks.json",self.meta["files"]["clocks.json"]))
        self.assertEqual(sorted(self.new[self.key][1],key=lambda r:r[7]),clocks)
        self.assertEqual([x[7] for x in clocks],list(range(1,51)))

    def test_generation(self):
        for phase,doc,rows in [("inverse",self.after,self.new),("inverse",self.before,self.new),
                               ("successor",self.after,self.old),("prior",self.after,self.old)]:
            with self.assertRaises(ValueError):
                self.run_check(phase,doc,rows)
        with self.assertRaisesRegex(ValueError,"physical hashes"):
            self.run_check("successor",self.after,self.new,[d for _,d in self.meta["prior_ranges"]])

    def test_denied_dependencies(self):
        held = next(k for k in self.new if self.old[k]==self.new[k])
        rows = deepcopy(self.new)
        part = next(p for p in rows[held] if p)
        part[0][12] = part[0][8]
        with self.assertRaisesRegex(ValueError,"row seal"):
            self.run_check("successor",self.after,rows)
        del rows[held]
        with self.assertRaisesRegex(ValueError,"route scope"):
            self.run_check("successor",self.after,rows)

    def test_reverse_and_clock(self):
        for action in (lambda p:p[1].reverse(),lambda p:p[1][0].__setitem__(13,p[1][0][8]),
                       lambda p:p[0].append(p[1].pop()),lambda p:p[1][0].__setitem__(15,None)):
            data = deepcopy(self.new)
            action(data[self.key])
            with self.assertRaises(ValueError):
                self.run_check("successor",self.after,data)
