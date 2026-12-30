import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_rowgate_scope84 as g


class RowGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw=(g.ROOT/"validation/2026-12-30-us-rowgate-scope84.json").read_bytes()
        cls.pin=g.sha(cls.raw)
        cls.data=json.loads(cls.raw)
        batch,_=g.read(g.ROOT/g.prior.INPUT,g.prior.PIN)
        cls.metrics=[m for p in batch["issuers"] for m in p["metrics"]]
        cls.rows={tuple(r["key"]):r for p in cls.data["issuers"] for r in p["rows"]}
        cls.review=[m for m in cls.metrics if g.authorize_review(m,cls.rows[g.identity(m)])]

    def verify(self,items):
        g.verify_review_set(items,self.raw,self.pin)

    def test_reverse(self):
        self.verify(reversed(self.review))
        self.assertEqual(len(self.review),55)

    def test_nulls(self):
        shared=[m for m in self.metrics if self.rows[g.identity(m)]["shared_held_operand"]]
        self.assertEqual(len(shared),77)
        for m in shared:
            self.assertIsNone(m["value"])
            with self.assertRaises(ValueError):
                g.authorize_review(dict(m,value="0"),self.rows[g.identity(m)])

    def test_native_veto(self):
        conflicts=[r for r in self.rows.values() if "native_value_veto" in r["evidence"].values()]
        self.assertEqual(len(conflicts),5)
        for r in conflicts:
            self.assertEqual(r["decision"],"preserve_null")
            self.assertEqual(r["parent_reason"],"changed_comparative")
            self.assertEqual(set(r["evidence"].values()),{"native_value_veto"})

    def test_missing_duplicate(self):
        for items in [self.review[:-1],self.review+[self.review[0]]]:
            with self.assertRaises(ValueError):
                self.verify(items)

    def test_mutated(self):
        for k in ["source_accession","period_type","value","currency","source_filing_date"]:
            with self.assertRaises(ValueError):
                self.verify([dict(self.review[0],**{k:"X"})]+self.review[1:])

    def test_ytd(self):
        with self.assertRaises(ValueError):
            self.verify(self.review+[next(m for m in self.metrics if m["period_type"]=="ytd"
                                          and m["value"] is not None)])

    def test_pin(self):
        with self.assertRaises(ValueError):
            g.verify_review_set(self.review,self.raw+b" ",self.pin)

    @unittest.skipUnless(os.getenv("SCOPE83_SELECTOR") and os.getenv("SCOPE83_CACHE"),
                         "requires pinned external selector and caches")
    def test_replay(self):
        result=g.build(Path(os.environ["SCOPE83_SELECTOR"]),Path(os.environ["SCOPE83_CACHE"]))
        self.assertEqual(g.encode(result),self.raw)
