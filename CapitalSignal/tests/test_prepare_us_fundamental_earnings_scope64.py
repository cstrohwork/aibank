import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path

CS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CS/"scripts"))
import prepare_us_fundamental_earnings_scope64 as e


def read(name):
    return (CS/"validation"/name).read_bytes()


class Earnings(unittest.TestCase):
    def test_receipt_and_join(self):
        receipt = json.loads(read(e.PREFIX+"receipt.json"))
        old = read(e.q.PREFIX+"receipt.json")
        self.assertEqual(e.o.digest(old), receipt["scope62_receipt_sha256"])
        oldpins = {p["path"]: p for p in json.loads(old)["panels"]}
        self.assertEqual(len(receipt["panels"]), 6)
        for pin in receipt["panels"]:
            raw = read(pin["path"])
            self.assertEqual(dict(path=pin["path"], **e.o.pin(raw)), pin)
            data = json.loads(raw)
            name = e.q.PREFIX+data["cik"]+".json"
            self.assertEqual(dict(path=name, **e.o.pin(read(name))), oldpins[name])
            revenue = [f for f in json.loads(read(name))["observations"] if f["role"] == e.q.REV]
            self.assertEqual(data["scope62_revenue_operand_ids"], [f["observation_id"] for f in revenue])
            obs = data["observations"]+revenue
            self.assertEqual(e.metrics(data["cik"], obs), data["metrics"])
            with self.assertRaisesRegex(ValueError, "role_or_duplicate"):
                e.metrics(data["cik"], obs+[obs[0]])
            obs[0]["cache_tuple"]["val"] = 1
            with self.assertRaisesRegex(ValueError, "identity"):
                e.metrics(data["cik"], obs)

    def test_all_metrics(self):
        rows = [r for c in e.LABELS for r in json.loads(read(e.PREFIX+c+".json"))["metrics"]]
        self.assertEqual(len(rows), 108)
        self.assertEqual(sum(r["value"] is not None for r in rows), 61)
        for r in rows:
            self.assertEqual(r["value"] is None, bool(r["missing_reason"]))
            self.assertFalse(r["canonical_eligible"] or r["canonical_admitted"])
            if r["metric"].endswith("_yoy"):
                self.assertIsNone(r["value"])
        self.assertEqual(sum(r["missing_reason"] == e.MISSING for r in rows), 2)
        self.assertEqual(sum(r["missing_reason"] == "original_cache_value_conflict" for r in rows), 8)

    def test_no_basic_fallback(self):
        p = json.loads(read(e.PREFIX+"0001041024.json"))
        basic, diluted = p["observations"][2], p["observations"][4]
        self.assertEqual(basic["cache_tuple"]["val"], -0.59)
        self.assertIsNone(diluted["cache_tuple"])
        self.assertEqual(diluted["missing_reason"], e.MISSING)

    def test_rounding_conflict(self):
        p = json.loads(read(e.PREFIX+"0001899287.json"))
        f = p["observations"][0]
        self.assertEqual({Decimal(r["value"]) for r in f["occurrences"]}, {-3499000, -3500000})
        self.assertEqual(f["missing_reason"], "original_cache_value_conflict")

    def test_sign_and_duration(self):
        a, b = [dict(days=91, cache_tuple={"val": v}, missing_reason=None) for v in (2, -3)]
        self.assertEqual(e.calculate("growth", [a, b]), (None, "sign_change"))
        self.assertEqual(e.calculate("delta", [a, b]), (5, None))
        self.assertEqual(e.calculate("growth", [a, dict(b, cache_tuple={"val": 0})]), (None, "zero_base"))
        self.assertEqual(e.calculate("delta", [a, dict(b, days=92)]), (None, "unequal_fiscal_duration_days"))

    def test_dual_tag(self):
        xml = ('<ix:nonFraction xmlns:ix="'+e.o.IX+'" xmlns:g="http://fasb.org/us-gaap/2026" '
               'name="g:EarningsPerShareBasic" decimals="2" sign="-" contextRef="c">'
               '<ix:nonFraction name="g:EarningsPerShareDiluted" decimals="2" sign="-" '
               'contextRef="c">0.39</ix:nonFraction></ix:nonFraction>')
        node = e.o.etree.fromstring(xml)
        self.assertEqual(e.amount(node), Decimal("-0.39"))
        node[0].set("contextRef", "d")
        with self.assertRaisesRegex(ValueError, "nested_basis"):
            e.amount(node)
