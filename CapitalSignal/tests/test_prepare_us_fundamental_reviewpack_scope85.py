from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_reviewpack_scope85 as kit

RECEIPT = kit.ROOT / "validation/2026-12-30-us-reviewpack-scope85.json"


class PrivatePack(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.batch, _ = kit.read(kit.ROOT / kit.gate.prior.INPUT, kit.gate.prior.PIN)
        cls.raw = kit.ROW_GATE.read_bytes()
        cls.pack = kit.partition(cls.batch, cls.raw)

    def test_pinned_payloads(self):
        receipt = json.loads(RECEIPT.read_bytes())
        for name, obj in self.pack.items():
            b = kit.encode(obj)
            self.assertEqual(receipt["files"][name+".json"], dict(bytes=len(b), sha256=kit.sha(b)))
        refs = [k for m in self.pack["metrics"] for k in m["operand_ids"]]
        self.assertEqual((len(refs),len(set(refs))), (130,50))
        self.assertEqual(set(refs), self.pack["operands"].keys())
        for m in self.pack["metrics"]:
            self.assertTrue(all(self.pack["operands"][k]["observation"]["cik"] == m["cik"]
                                for k in m["operand_ids"]))

    def test_no_exclusion_leakage(self):
        held = self.pack["exclusions"]
        keys = {kit.gate.identity(m) for m in self.pack["metrics"]}
        self.assertEqual(len(keys),55)
        self.assertEqual(len(held),161)
        self.assertFalse(keys.intersection(tuple(x["key"]) for x in held))
        self.assertEqual(sum(x["shared_held_operand"] for x in held),77)
        self.assertEqual(sum("native_value_veto" in x["evidence"].values() for x in held),5)

    def test_replaced_decision(self):
        with self.assertRaises(ValueError):
            kit.partition(self.batch, self.raw + b" ")

    def test_changed_metric(self):
        batch = deepcopy(self.batch)
        batch["issuers"][0]["metrics"][0]["value"] = "0"
        with self.assertRaises(ValueError):
            kit.partition(batch, self.raw)

    def test_display_witness(self):
        for form in (True,False):
            o = next(v["observation"] for v in self.pack["operands"].values()
                     if ("original_fact_witness" in v["observation"]) == form)
            src = self.pack["sources"][o["cik"]]["source"]
            with self.assertRaises(ValueError):
                kit.displayed(o,dict(src,accession="other"))
            with self.assertRaises(ValueError):
                kit.displayed(dict(o,cache_tuple=dict(o["cache_tuple"],val="0.000000001")),src)
            duplicate = deepcopy(o)
            occ = duplicate.get("original_fact_witness",duplicate)["occurrences"]
            occ.extend(occ[:])
            with self.assertRaises(ValueError):
                kit.displayed(duplicate,src)

    def test_no_self_authentication(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            expected = {k+".json":kit.encode(v) for k,v in self.pack.items()}
            expected["receipt.json"] = RECEIPT.read_bytes()
            for name, data in expected.items():
                (folder/name).write_bytes(data)
            kit.verify(folder,expected)
            (folder/"other").touch()
            with self.assertRaises(ValueError):
                kit.verify(folder,expected)
            (folder/"other").unlink()
            (folder/"operands.json").write_bytes(b"{}")
            receipt = json.loads(expected["receipt.json"])
            receipt["files"]["operands.json"] = dict(bytes=2,sha256=kit.sha(b"{}"))
            (folder/"receipt.json").write_bytes(kit.encode(receipt))
            with self.assertRaises(ValueError):
                kit.verify(folder,expected)

    def test_missing_seal(self):
        with self.assertRaises(ValueError):
            kit.build(None,None,revision="unknown")

    @unittest.skipUnless(os.getenv("SCOPE83_SELECTOR") and os.getenv("SCOPE83_CACHE"),
                         "external retained inputs")
    def test_full_replay(self):
        selector, cache = Path(os.environ["SCOPE83_SELECTOR"]),Path(os.environ["SCOPE83_CACHE"])
        self.assertEqual(kit.build(selector,cache)["receipt.json"], RECEIPT.read_bytes())
        with TemporaryDirectory() as tmp:
            manifest = Path(tmp)/"wrong.json"
            manifest.write_bytes(b"{}")
            with self.assertRaises(ValueError):
                kit.build(selector,cache,manifest,"0"*64,"wrong")
