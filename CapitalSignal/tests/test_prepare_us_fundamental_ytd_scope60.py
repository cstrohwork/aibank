import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import prepare_us_fundamental_ytd_scope60 as p


class YtdTest(unittest.TestCase):
    def setUp(self):
        self.obs = {}
        for cik in (p.KMX, p.PAYX):
            raw = (ROOT/"validation"/(p.PREFIX+cik+".json")).read_bytes()
            self.obs[cik] = {(o["role"], o["leg"]): o for o in json.loads(raw)["observations"]}

    def test_rebuild_all_rows(self):
        for cik, obs in self.obs.items():
            panel = json.loads((ROOT/"validation"/(p.PREFIX+cik+".json")).read_text())
            rows = p.metrics(cik, obs)
            self.assertEqual(rows, panel["metrics"])
            self.assertEqual(len({(r["metric"], r["period_start"]) for r in rows}), 16)
            ids = {o["observation_id"] for o in obs.values()}
            self.assertEqual(len(ids), 12)
            for r in rows:
                self.assertFalse(r["canonical_eligible"] or r["canonical_admitted"])
                self.assertTrue(set(r["operand_ids"]) <= ids)
                self.assertEqual(r["currency"], "USD")
            for o in obs.values():
                self.assertEqual(o["observation_id"], p.sha({k:v for k,v in o.items() if k != "observation_id"}))
                if o["leg"] in ("now", "then"):
                    self.assertEqual(o["source_fact"]["value"], str(o["cache_tuple"]["val"]))
                    self.assertEqual(o["original_fact_witness"]["status"], p.q.sem.MATCH)

    def test_receipt(self):
        receipt = json.loads((ROOT/"validation"/(p.PREFIX+"receipt.json")).read_text())
        for x in receipt["panels"]:
            self.assertEqual(dict(path=x["path"], **p.pin((ROOT/"validation"/x["path"]).read_bytes())), x)

    def test_fiscal_bridge(self):
        for cik, rev, fcf in [(p.KMX, 28517691000, 379745000), (p.PAYX, 6670900000, 1946900000)]:
            rows = p.metrics(cik, self.obs[cik])
            amounts = {r["metric"]: Decimal(r["value"]) for r in rows if r["period_type"] == "ttm"}
            self.assertEqual(amounts[p.REV], rev)
            self.assertEqual(amounts[p.FCF], fcf)
            self.assertEqual(amounts[p.CFO]-amounts[p.PPE], fcf)

    def test_vintage_disagreement_is_local(self):
        obs = self.obs[p.KMX]
        obs[p.CFO, "control"]["cache_tuple"]["val"] += 1
        rows = p.metrics(p.KMX, obs)
        held = [r for r in rows if r["value"] is None]
        self.assertEqual(len(held), 4)
        for r in held:
            self.assertEqual(r["period_type"], "ttm")
            self.assertEqual(r["missing_reason"], "prior_ytd_vintage_disagreement")

    def test_negative_payment_tail(self):
        obs = self.obs[p.PAYX]
        obs[p.PPE, "annual"]["cache_tuple"]["val"] = 1
        held = [r for r in p.metrics(p.PAYX, obs) if r["value"] is None]
        self.assertEqual(len(held), 3)
        self.assertTrue(all(r["missing_reason"] == "negative_implied_ppe_tail" for r in held))

    def test_wrong_source_or_scope(self):
        r = self.obs[p.KMX][p.REV, "now"]["cache_tuple"]
        def check(items):
            return p.select(dict(cik=p.KMX, fields={p.REV:items}), p.KMX, p.REV, "now")
        self.assertEqual(check([r]), r)
        for k in ("start", "end", "fy", "fp", "form", "unit", "accn", "filed", "taxonomy", "tag"):
            with self.subTest(k=k), self.assertRaises(ValueError):
                check([{**r, k:"wrong"}])
        with self.assertRaises(ValueError):
            check([r, r])

    def test_payment_sign(self):
        r = self.obs[p.KMX][p.PPE, "then"]["cache_tuple"]
        with self.assertRaises(ValueError):
            p.select(dict(cik=p.KMX, fields={p.PPE:[dict(r,val=-1)]}), p.KMX, p.PPE, "then")

    def test_growth_sign_change(self):
        self.assertEqual(p.ratio(Decimal("-1"), Decimal("2"), True), (None, "sign_change"))

    def test_growth_negative_base(self):
        self.assertEqual(p.ratio(Decimal("-1"), Decimal("-2"), True), (None, "negative_base"))

    def test_zero(self):
        self.assertEqual(p.ratio(Decimal("10"), Decimal(0)), (None, "zero_base"))

    def test_signed_margin(self):
        self.assertEqual(p.ratio(Decimal("-1"), Decimal(2)), (Decimal("-0.5"), None))
