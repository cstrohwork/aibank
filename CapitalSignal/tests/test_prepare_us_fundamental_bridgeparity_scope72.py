"""Read-only regression tests. No database creation, acquisition or serving."""
import json
import os
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_us_fundamental_bridgeparity_scope72 as m

RECEIPT = m.VALIDATION / "2026-12-30-us-bridgeparity-scope72.json"
DATA = json.loads(RECEIPT.read_bytes())
SELECTOR = os.getenv("CS227_Q3BRIDGE")
SHARDS = os.getenv("CS227_SHARDS")


class Inventory(unittest.TestCase):
    def test_coverage(self):
        self.assertEqual(DATA["sql_status"], "not_run")
        self.assertIsNone(DATA["generation"])
        self.assertEqual(DATA["canonical_admitted"], 0)
        self.assertEqual(DATA["counts"], dict(active_facts=18729, distinct_bridge_facts=300,
                         numeric=141, held=129, earlier_filings=28, views=24))
        multiplicity = Counter()
        for r in DATA["issuers"]:
            self.assertEqual(len(r["slots"]), 45)
            pending = Counter()
            for w in r["numeric_filing_dependencies"]:
                if w["basis"] == "normalized_only":
                    self.assertLess(w["filed"], m.FILED)
                    pending.update(w["numeric_slots"])
                else:
                    self.assertEqual(w["filed"], m.FILED)
            self.assertEqual(set(pending), {i for i, s in enumerate(r["slots"]) if s[3] is None})
            multiplicity.update(pending.values())
        self.assertEqual(multiplicity, {1: 25, 2: 20, 3: 48, 4: 48})

    def test_complete_multiset(self):
        cash = m.pinned(list(m.PINS)[1])
        p = cash["0000008063"]["observations"][0]["h1"]
        index = {m.identity(p): p}
        m.compare_rows(index, [dict(p, value=float(p["value"]))])
        for rows in ([], [p, p], [dict(p, filed=m.CUTOFF)], [dict(p, frame="other")],
                     [dict(p, source_url="")], [dict(p, value=p["value"]+1)],
                     [dict(p, fiscal_year=2024)], [dict(p, accession="")]):
            with self.assertRaisesRegex(ValueError, "active fact drift"):
                m.compare_rows(index, rows)

    @unittest.skipUnless(SELECTOR, "requires pinned native reader")
    def test_issuer_and_cache_are_distinct_pins(self):
        native = m.t.q.producer(Path(SELECTOR))
        cik = "0000008063"
        cache, digest = native.read(m.CACHE / (cik + ".json.gz"))
        index = m.active(cache)
        meta = (cache["entity_name"], cache["source_url"], cache["retrieved_at"], cache["source_sha256"])
        self.assertNotEqual(meta[-1], digest)
        for issuer, blob, error in ((meta, digest, None), (meta, meta[-1], "cache digest"),
                                    (meta[:-1]+(digest,), digest, "issuer lineage")):
            source = Mock()
            source.execute.side_effect = [Mock(fetchall=lambda: [issuer]), [(blob,)], index.values()]
            if error:
                with self.assertRaisesRegex(ValueError, error):
                    m.compare_sql(source, cache, digest, index)
            else:
                m.compare_sql(source, cache, digest, index)
                for call in source.execute.call_args_list:
                    self.assertTrue(call.args[0].startswith("SELECT "))
                    self.assertEqual(call.args[1], (cik,))

    def test_precision(self):
        for value in (True, "0", 2**53+1, float("nan"), float("inf")):
            with self.assertRaisesRegex(ValueError, "unsafe REAL"):
                m.identity(dict(value=value))

    def test_pin_pairs(self):
        for args in ((None, "digest", "rev"), (Path("current.json"), None, "rev"),
                     (Path("current.json"), "digest", None)):
            with self.assertRaisesRegex(ValueError, "all seal pins"):
                m.build(None, None, m.CACHE, *args)

    def test_reject_unsealed_before_open(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m.post.base.sqlite3, "connect") as connect:
            path = Path(temp) / "current.json"
            data = json.dumps(dict(sha256="a"*64, database="fundamentals-"+"a"*64+".sqlite")).encode()
            path.write_bytes(data)
            for pin in ("bad", m.sha(data)):
                with self.assertRaises(ValueError):
                    with m.history.sealed(None, path, pin):
                        self.fail("opened pointer")
            connect.assert_not_called()

    @unittest.skipUnless(SELECTOR, "requires exact #420 selector")
    def test_real_affinity_and_drift(self):
        native = m.t.q.producer(Path(SELECTOR))
        for issuer in DATA["issuers"]:
            cache, _ = native.read(m.CACHE / (issuer["cik"] + ".json.gz"))
            # Numeric representation test only. This adapter is never SQL evidence.
            adapter = m.post.Rows(cache)
            for rows in adapter.rows.values():
                for r in rows:
                    r["value"] = float(r["value"])
            self.assertEqual(m.controls(native, cache, adapter), issuer["native_controls"])
            adapter.rows.clear()
            with self.assertRaisesRegex(ValueError, "drift"):
                m.controls(native, cache, adapter)

    @unittest.skipUnless(SELECTOR and SHARDS, "requires pinned retained inputs")
    def test_byte_replay(self):
        result = m.build(Path(SELECTOR), Path(SHARDS))
        raw = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
        self.assertEqual(m.sha(raw.encode()), m.sha(RECEIPT.read_bytes()))


if __name__ == "__main__":
    unittest.main()
