"""Offline #227 tests. The incumbent is a fixture, never a trusted successor."""
import json
import os
import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_us_fundamental_gaplineage_scope73 as m

RECEIPT = m.VALIDATION / "2026-12-30-us-gaplineage-scope73.json"
DATA = m.strict(RECEIPT.read_bytes())
INDEX = {r["ticker"]: r for r in DATA["issuers"]}
SELECTOR = os.getenv("CS227_Q3BRIDGE")
SHARDS = os.getenv("CS227_SHARDS")


class Disposition(unittest.TestCase):
    def test_gap_denominator(self):
        self.assertEqual(len(INDEX), 6)
        gaps = [g for i in INDEX.values() for g in i["gaps"]]
        self.assertEqual(Counter(g["missing_reason"] or "original_backed" for g in gaps),
                         {"original_backed": 8, "h1_original_unverified": 6, m.q.DRIFT: 2})
        for g in gaps:
            self.assertEqual(g["value"] is None, bool(g["missing_reason"]))
            self.assertFalse(g["canonical_admitted"] or g["canonical_eligible"])
        self.assertEqual(DATA["counts"]["decoded_cells"], 0)
        self.assertEqual(DATA["sql_status"], "not_run")

    def test_incumbent_controls(self):
        self.assertEqual(DATA["counts"]["incumbent_cell_rejections"], 3)
        self.assertEqual(DATA["counts"]["incumbent_cell_or_retrieval_rejections"], 4)
        self.assertEqual({t for t, i in INDEX.items() if i["incumbent_retrieved"] != i["cache_retrieved"]},
                         {"ATRO", "AMPX", "CRWV"})

    def test_no_revenue_fanout(self):
        rows = [r for i in INDEX.values() for r in i["related_growth"]]
        self.assertEqual(Counter(r["missing_reason"] or "numeric" for r in rows),
                         {"numeric": 7, m.q.DRIFT: 4, "negative_base": 3})
        self.assertFalse({"revenue_yoy", "operating_margin_yoy_bps", "net_margin_yoy_bps"}
                         .intersection(r["metric"] for r in rows))
        self.assertTrue(all(not r["canonical_eligible"] for r in rows))

    def test_prior_comparative_not_promoted(self):
        held = [g for g in INDEX["CRWV"]["gaps"] if g["missing_reason"] == m.q.DRIFT]
        self.assertEqual({(g["native_value"], g["prior_vintage_value"]) for g in held},
                         {(-2470000000, "-2470086000"), (1696000000, "1696060000")})
        self.assertTrue(all(g["value"] is None and len(g["earlier_controls"]) == 3 for g in held))

    def test_strict_inputs(self):
        for raw in (b'{"x":1,"x":1}', b'{"a":{"x":1,"x":2}}', b'{"x":NaN}', b'[1e999]'):
            with self.assertRaises(ValueError):
                m.strict(raw)

    def test_no_unbound_comparison(self):
        for arg in ("manifest", "trusted", "revision", "decoded", "pins", "pins_sha256"):
            with self.assertRaisesRegex(ValueError, "joint seal"):
                m.build(None, None, **{arg: "orphan"})


@unittest.skipUnless(SELECTOR, "requires pinned #420 producer")
class Binding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.native = m.q.producer(Path(SELECTOR))
        cls.records = m.parity.pinned(next(iter(m.parity.PINS)))

    def inputs(self, ticker):
        cik = INDEX[ticker]["cik"]
        cache, _ = self.native.read(m.CACHE / (cik + ".json.gz"))
        b, _ = m.history.incumbent(m.CACHE.parent / "read_projection", cik)
        raw = json.dumps(b).encode()
        return cache, b, raw, self.records[cik]

    def test_positive_unchanged_control(self):
        cache, b, raw, r = self.inputs("WYY")
        bundle = m.bind(raw, m.sha(raw), b["generation"], cache, "WYY")
        controls = m.expected(self.native, cache, r)
        self.assertEqual(m.decoded_check(bundle, r, controls).total(), 34)

    def test_stale_cache_despite_matching_cells(self):
        cache, b, raw, r = self.inputs("ATRO")
        self.assertEqual(m.decoded_check(b, r, m.expected(self.native, cache, r)).total(), 34)
        with self.assertRaisesRegex(ValueError, "stale issuer retrieved_at"):
            m.bind(raw, m.sha(raw), b["generation"], cache, "ATRO")

    def test_hash_revision_and_identity(self):
        cache, b, raw, r = self.inputs("WYY")
        gen = b["generation"]
        with self.assertRaisesRegex(ValueError, "decoded digest"):
            m.bind(raw + b" ", m.sha(raw), gen, cache, "WYY")
        for k in m.GEN:
            with self.assertRaisesRegex(ValueError, "generation metadata"):
                m.bind(raw, m.sha(raw), dict(gen, **{k: None}), cache, "WYY")
        with self.assertRaisesRegex(ValueError, "stale issuer ticker"):
            m.bind(raw, m.sha(raw), gen, cache, "AMPX")

    def test_exposures_rejected(self):
        for ticker in ("RMTI", "AMPX", "CRWV"):
            cache, b, _, r = self.inputs(ticker)
            with self.assertRaises(ValueError):
                m.decoded_check(b, r, m.expected(self.native, cache, r))

    @unittest.skipUnless(SHARDS, "requires retained originals")
    def test_byte_replay(self):
        data = m.build(Path(SELECTOR), Path(SHARDS))
        self.assertEqual(RECEIPT.read_text(), json.dumps(data, sort_keys=True,
                         allow_nan=False, separators=(",", ":")) + "\n")
