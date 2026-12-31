from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import us_source_crosswalk_scope106 as x


@unittest.skipUnless(os.getenv("KIT106"),"retained four issuer inputs required")
class Crosswalk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit = Path(os.environ["KIT106"])
        cls.packet = Path(os.environ["PACK105"])
        cls.db = Path(os.environ["SQL106"])
        cls.ledger = json.loads((cls.packet/"decisions.json").read_bytes())
        cls.proofs = json.loads((cls.packet/"facts.json").read_bytes())["issuers"]
        cls.bodies,cls.bridge = {},{}
        for cik in x.PINS:
            body = json.loads((cls.packet/(cik+".metric-body.json")).read_bytes())
            cls.bodies.update({tuple(r["key"]):r for r in body["rows"]})
            panels = json.loads((cls.packet/(cik+".statement-body.json")).read_bytes())["panels"]
            cls.bridge.update(x.crosswalk(cls.proofs[cik],panels))
        cls.j = next(i for i,d in enumerate(cls.ledger) if not d["reason"] and
                     len(set(d["operand_ids"]))>1)

    def test_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"replay"
            result = x.build(self.db,self.kit/"before",self.kit/"after",self.packet,out)
            receipt = Path(__file__).resolve().parents[1]/"validation/2026-12-31-us-source-crosswalk-scope106.json"
            self.assertEqual(x.line(result),receipt.read_bytes())
            for path in out.iterdir():
                self.assertEqual(path.read_bytes(),(self.kit/"out"/path.name).read_bytes())

    def test_namespace(self):
        data = deepcopy(self.ledger)
        d = data[self.j]
        d["operand_ids"] = self.bodies[tuple(d["key"])]["statements"]
        with self.assertRaisesRegex(ValueError,"ordered"):
            x.edges(data,self.bodies,self.bridge)

    def test_permutation(self):
        data = deepcopy(self.ledger)
        a = data[self.j]["operand_ids"]
        j = next(i for i,k in enumerate(a) if k!=a[0])
        a[0],a[j] = a[j],a[0]
        with self.assertRaisesRegex(ValueError,"ordered"):
            x.edges(data,self.bodies,self.bridge)

    def test_denial(self):
        d = next(r for r in self.ledger if r["reason"] and r["operand_ids"])
        with self.assertRaisesRegex(ValueError,"denial"):
            x.edges(self.ledger,{**self.bodies,tuple(d["key"]):{}},self.bridge)

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,"ledger"):
            x.edges(self.ledger+[self.ledger[0]],self.bodies,self.bridge)

    def test_bound_cash(self):
        issuer = self.proofs["0000320193"]
        panels = json.loads((self.packet/"0000320193.statement-body.json").read_bytes())["panels"]
        row = next(r for p in panels for r in p["cells"] if r["method"]=="cumulative_difference")
        s = next(s for s,b in self.bridge.items() if b["key"]==row["key"])
        points = [issuer["facts"][i] for i in issuer["cells"][s]]
        self.assertEqual(x.operand(row,points),self.bridge[s]["operand"])
        with self.assertRaisesRegex(ValueError,"cash bridge"):
            x.operand(dict(row,value=row["value"]+1),points)
        with self.assertRaisesRegex(ValueError,"identity"):
            x.operand(row,points[::-1])

    def test_stale_inputs(self):
        with tempfile.TemporaryDirectory() as tmp,self.assertRaisesRegex(ValueError,"digest"):
            x.build(self.db,self.kit/"before",self.kit/"before",self.packet,Path(tmp)/"bad")

    def test_blocked_ytd(self):
        holds = json.loads((self.kit/"out/holds.json").read_bytes())
        self.assertEqual(len(holds["unmapped"]),3)
        for i,j,oid,sid in holds["denied"]:
            self.assertEqual(self.ledger[i]["operand_ids"][j],oid)
            self.assertEqual(sid is None,oid in holds["unmapped"])
            self.assertIsNone(self.ledger[i]["slot"])
