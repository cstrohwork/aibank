import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_us_fundamental_gated_scope82 as target


class TestGated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = target.build()
        cls.pairs = [(m,d) for p in cls.data["issuers"]
                     for m,d in zip(p["metrics"],p["decisions"],strict=True)]

    def test_replay(self):
        target.verify((target.ROOT/"validation/2026-12-30-us-gated-scope82.json").read_bytes())

    def test_exact_parent_preservation(self):
        originals = {}
        for p in self.data["issuers"]:
            for path in p["input_sha256"]:
                for m in json.loads((target.ROOT/path).read_bytes())["metrics"]:
                    originals[target.sha(target.encode(m))] = m
        for m,d in self.pairs:
            src = originals.pop(d["parent_sha256"])
            self.assertEqual(target.sha(target.encode(m)), d["output_sha256"])
            if d["action"] in ("exclude","additional_exclusion"):
                self.assertIsNotNone(src["value"])
                self.assertTrue(m["missing_reason"])
                self.assertEqual(m,dict(src,value=None,status="held",missing_reason=m["missing_reason"]))
            else:
                self.assertEqual(m,src)
        self.assertFalse(originals)

    def test_diluted_overlap(self):
        extra = [m for m,d in self.pairs if d["action"]=="additional_exclusion"]
        self.assertEqual({(m["cik"],m["period_type"]) for m in extra},
                         {("0001769628","quarterly"),("0001769628","ytd")})
        self.assertTrue(all(m["missing_reason"]=="changed_diluted_denominator" for m in extra))
        self.assertEqual(sum(d["action"]=="exclude" and m["metric"].startswith("eps_diluted_")
                             for m,d in self.pairs),2)

    def test_suppression(self):
        self.assertEqual(sum(m["value"] is None for m,d in self.pairs),113)
        for m,d in self.pairs:
            self.assertFalse(m["canonical_admitted"] or m["canonical_eligible"])
            if d["blocked_operands"]:
                self.assertIsNone(m["value"])

    def test_no_leakage(self):
        for action in ("exclude","parent_held","additional_exclusion"):
            data = deepcopy(self.data)
            row = next(m for p in data["issuers"] for m,d in zip(p["metrics"],p["decisions"])
                       if d["action"]==action)
            row["value"]="0"
            with self.assertRaises(ValueError):
                target.verify(target.encode(data))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            target.index([self.pairs[0][1]]*2,"parent_sha256")

    def test_missing_row(self):
        data=deepcopy(self.data)
        data["issuers"][0]["metrics"].pop()
        with self.assertRaises(ValueError):
            target.verify(target.encode(data))

    def test_invalid_basis(self):
        m,d=next((m,d) for m,d in self.pairs if d["action"]=="no_new_veto"
                 and m["metric"].startswith("eps_diluted_"))
        gate=dict(row_sha256=d["parent_sha256"],operand_ids=m["operand_ids"],
                  parent_reason=None,blocked_operands={},disposition=d["action"])
        with self.assertRaises(ValueError):
            target.apply(m,gate,None)
