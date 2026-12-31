from copy import deepcopy
import gzip
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import us_kdp_ytd_scope100 as k


class Scope(unittest.TestCase):
    def test_receipt(self):
        receipt = json.loads((ROOT/"validation/2026-12-31-us-kdp-ytd-scope100.json").read_bytes())
        self.assertEqual(receipt["cache"], k.CACHE)
        self.assertFalse(receipt["approved"])
        self.assertEqual(receipt["held"], 316)
        self.assertEqual(receipt["dependencies"], k.g.RECEIPT)

    def test_unpinned_cache(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root/"changed"
            source.write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError,"cache"):
                k.build(None,None,source,root/"out")
            self.assertFalse((root/"out").exists())


@unittest.skipUnless(os.getenv("PACK95") and os.getenv("DEP99") and os.getenv("KDP100"),
                     "private input packs required")
class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = Path(os.environ["PACK95"])
        cls.dep = Path(os.environ["DEP99"])
        cls.cache = Path(os.environ["KDP100"])
        cls.source = json.loads(gzip.decompress(cls.cache.read_bytes()))
        ops = json.loads((cls.pack/"operands.json").read_bytes())
        cls.pairs = {}
        for r in json.loads((cls.pack/"metrics.json").read_bytes()):
            if (r["cik"] == k.CIK and r["period_type"] == "ttm" and
                r["metric"] in k.LEVELS and r["calculation"] == "actual"):
                a, b = r["input_ids"]
                cls.pairs[r["metric"]] = (ops[b],ops[a]["payload"])

    def test_exact_private_build(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)/"new"
            result = k.build(self.pack,self.dep,self.cache,dest)
            self.assertEqual(k.line(result),
                             (ROOT/"validation/2026-12-31-us-kdp-ytd-scope100.json").read_bytes())
            ledger = json.loads((dest/"ledger.json").read_bytes())
            self.assertEqual(len(ledger),6)
            for r in ledger:
                self.assertIsNone(r["decision"]["value"])
                self.assertFalse(r["decision"]["exportable"])
                self.assertFalse(r["approved"])
                self.assertEqual(r["decision"]["reason"],k.DENIAL)
            rows = json.loads((dest/"restricted.json").read_bytes())
            self.assertEqual(rows["fcf_margin"]["value"],2327000000/23128000000)

    def test_fiscal_roll(self):
        self.assertEqual(set(self.pairs),set(k.LEVELS))
        for name, expected in zip(k.LEVELS, (23128000000,3598000000,11108000000),strict=True):
            x = k.proof(self.source,*self.pairs[name])
            self.assertEqual(x["value"],expected)
            self.assertIsNone(x["statement_id"])
            self.assertEqual(len(set(x["source_ids"])),10)

    def test_payload_drift(self):
        for field,bad in (("tag",""),("start_date","2025-04-01"),("unit","shares"),
                          ("accession",k.PREVIOUS),("value",0),("filed","2026-11-08")):
            pair, fy = deepcopy(self.pairs["revenue"])
            pair["payload"]["prior"][field] = bad
            with self.assertRaises(ValueError):
                k.proof(self.source,pair,fy)

    def test_duplicate_or_wrong_vintage(self):
        for op in ("repeat","remove","alter"):
            data = deepcopy(self.source)
            rows = data["fields"]["gross_profit"]
            item, = [r for r in rows if r["accn"] == k.PREVIOUS and r.get("start") == "2025-01-01"]
            if op == "repeat":
                rows.append(item)
            elif op == "remove":
                rows.remove(item)
            else:
                item["val"] += 1
            with self.assertRaises(ValueError):
                k.proof(data,*self.pairs["gross_profit"])

    def test_discontinuous_quarters(self):
        data = deepcopy(self.source)
        item, = [r for r in data["fields"]["operating_income"] if r.get("start") == "2026-04-01"]
        item["val"] += 1
        with self.assertRaisesRegex(ValueError,"quarter control"):
            k.proof(data,*self.pairs["operating_income"])
