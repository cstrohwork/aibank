"""Set CS227_POSTHOLD to the exact #420 0470920e producer for full replay."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_us_fundamental_posthold_scope68 as m

RECEIPT = m.base.VALIDATION / "2026-12-29-us-posthold-scope68.json"


class Contract(unittest.TestCase):
    def test_receipt(self):
        receipt = json.loads(RECEIPT.read_bytes())
        self.assertEqual(receipt["execution"], "cache_only")
        self.assertIsNone(receipt["generation"])
        self.assertEqual(receipt["canonical_admitted"], 0)
        self.assertEqual(receipt["metrics"]["numeric"], 170)
        self.assertEqual(len(receipt["panels"]), 13)
        for p in receipt["panels"]:
            holds = {(h["period_end"], h["metric"]) for h in p["native_holds"]}
            self.assertEqual(holds, {(end, metric) for end, block in p["native_ratio_checks"].items()
                                     for metric, value in block.items() if value is None})

    def test_pins_and_query_guard(self):
        with self.assertRaisesRegex(ValueError, "producer"):
            m.load(Path(__file__))
        with self.assertRaisesRegex(ValueError, "query"):
            m.Rows(dict(cik="1", fields={})).execute("SELECT * FROM fact", ("1",))

    def test_growth_guards(self):
        row = dict(metric="assets_growth_since_fy", operand_ids=[1, 2], source_accession="acc",
                   currency="USD", source_filing_date=m.base.FILED)
        def point(value):
            return dict(accession="acc", unit="USD", filed=m.base.FILED, value=value), None
        for a, b, reason in [(1, 0, "zero_base"), (-1, 1, "sign_change"), (-2, -1, "negative_base")]:
            self.assertEqual(m.recompute(row, {1: point(a), 2: point(b)}), (None, reason))


@unittest.skipUnless(os.getenv("CS227_POSTHOLD"), "needs pinned #420 0470920e producer")
class Successor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = Path(os.environ["CS227_POSTHOLD"])
        cls.n, cls.holds = m.load(cls.path)

    def setUp(self):
        self.panel = next(p for _, p in m.base.panels() if p["cik"] == "0001831868")
        self.cache = self.n.read(m.base.CACHE / "0001831868.json.gz")[0]
        self.source = m.Rows(self.cache)

    def evaluate(self):
        return m.evaluate(self.n, self.source, self.panel, self.cache, self.holds, m.base.CUTOFF)

    def test_full_replay_no_sql(self):
        with patch.object(m.base.sqlite3, "connect") as connect:
            self.assertEqual(m.build(self.path), json.loads(RECEIPT.read_bytes()))
            connect.assert_not_called()

    def test_raw_earlier_vintage_dropped(self):
        self.source.rows["assets"] = [p for p in self.source.rows["assets"]
                                      if p["filed"] != "2026-08-12"]
        with self.assertRaisesRegex(ValueError, "raw vintage"):
            self.evaluate()

    def test_hold_removed(self):
        with patch.object(self.n, "_REVIEWED_INSTANT_SCOPE_HOLDS", {}):
            with self.assertRaisesRegex(ValueError, "conflict or fallback"):
                self.evaluate()

    def test_ratio_leak(self):
        original = self.n.metrics
        def leak(*args, **kwargs):
            summary = original(*args, **kwargs)
            summary["derived"]["liabilities_to_assets"] = {"value": 0}
            return summary
        with patch.object(self.n, "metrics", leak):
            with self.assertRaisesRegex(ValueError, "dependent ratio"):
                self.evaluate()

    def test_corrupt_growth_or_unheld_value(self):
        for reason in (None, m.CONFLICT):
            row = next(r for r in self.panel["metrics"] if r["missing_reason"] == reason
                       and r["metric"].endswith("_growth_since_fy"))
            with patch.dict(row, value="123"):
                with self.assertRaisesRegex(ValueError, "metric drift"):
                    self.evaluate()

    def test_manifest_required_and_content_addressed(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(m.base.sqlite3, "connect") as connect:
            path = Path(folder) / "current.json"
            raw = json.dumps(dict(database="other.sqlite", sha256="a"*64)).encode()
            path.write_bytes(raw)
            for file, digest, error in ((None, "a"*64, "missing manifest"),
                                        (path, None, "manifest pin"),
                                        (path, m.sha(raw), "sealed name")):
                with self.assertRaisesRegex(ValueError, error):
                    m.build(self.path, manifest=file, trusted=digest)
            connect.assert_not_called()
