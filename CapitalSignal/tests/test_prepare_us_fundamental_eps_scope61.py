import json
import sys
import unittest
from decimal import Decimal as D, localcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import prepare_us_fundamental_eps_scope61 as p


def read(name):
    return json.loads((ROOT/"validation"/(p.PREFIX+name+".json")).read_bytes())


class EarningsTest(unittest.TestCase):
    def test_pins_rebuild_and_placement(self):
        receipt = read("receipt")
        self.assertEqual((receipt["metric_slots"], receipt["original_verified"]), (24, 32))
        for panel in receipt["panels"]:
            raw = (ROOT/"validation"/panel["path"]).read_bytes()
            self.assertEqual(dict(path=panel["path"], **p.o.pin(raw)), panel)
            data = json.loads(raw)
            self.assertEqual(p.metrics(data["cik"], data["observations"]), data["metrics"])
            for obs in data["observations"]:
                ids = [x["fact_id"] for x in obs["occurrences"]]
                self.assertIn(obs["placement"]["displayed_fact_id"], ids)
                self.assertEqual(len(ids), 2 if obs["role"].startswith("eps") else 1)
            for r in data["metrics"]:
                self.assertFalse(r["canonical_eligible"] or r["canonical_admitted"])
                self.assertIsNone(r["missing_reason"])

    def test_source_vectors(self):
        # EPS in cents. SG&A and consolidated sales in thousands or tenths of millions.
        cases = {
            p.y.KMX: [(58,43,58,43,587237,581368,6680302,5793946),
                      (306,247,304,246,1850988,1842104,22571731,19935171)],
            p.y.PAYX: [(113,110,113,110,6172,5735,16260,15576),
                       (233,217,233,216,11984,11578,32565,30976)],
        }
        with localcontext() as ctx:
            ctx.prec = 65
            for cik, pairs in cases.items():
                rows = read(cik)["metrics"]
                for kind, vector in zip(("quarterly", "ytd"), pairs):
                    a,b,c,d,e,f,g,h = map(D, vector)
                    expected = [(a-b)/b, (c-d)/d, (e-f)/f, e/g, f/h, 10000*(e*h-f*g)/(g*h)]
                    actual = [D(r["value"]) for r in rows if r["period_type"] == kind]
                    self.assertEqual(len(actual), 6)
                    for v, w in zip(actual, expected):
                        self.assertLess(abs(v-w), D("1e-44"))

    def test_bad_fiscal_identity(self):
        obs = read(p.y.KMX)["observations"][0]
        for k, v in dict(start="2026-03-01", accn="other", fy=2026, fp="Q2",
                         filed="2026-12-21", unit="USD", tag="EarningsPerShareDiluted").items():
            cache = dict(cik=p.y.KMX, fields={p.BASIC:[dict(obs["cache_tuple"], **{k:v})]})
            with self.assertRaises(ValueError):
                p.select(cache, p.y.KMX, p.BASIC, "quarterly", 0)

    def test_duplicate(self):
        obs = read(p.y.PAYX)["observations"]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            p.metrics(p.y.PAYX, obs+[obs[0]])

    def test_tamper(self):
        obs = read(p.y.KMX)["observations"]
        obs[0]["cache_tuple"]["val"] = 999
        with self.assertRaisesRegex(ValueError, "identity"):
            p.metrics(p.y.KMX, obs)

    def test_division(self):
        unit = f'''<unit xmlns="{p.o.XBRLI}" xmlns:x="{p.o.XBRLI}" xmlns:i="{p.o.ISO}">
        <divide><unitNumerator><measure>i:USD</measure></unitNumerator>
        <unitDenominator><measure>x:shares</measure></unitDenominator></divide></unit>'''
        p.check_unit(p.o.etree.fromstring(unit), "USD/shares")
        for bad in (unit.replace("USD", "EUR"), unit.replace("shares", "pure"),
                    unit.replace("x:shares", "i:shares"), unit.replace("Denominator", "Numerator")):
            with self.assertRaises(ValueError):
                p.check_unit(p.o.etree.fromstring(bad), "USD/shares")

    def test_growth_holds(self):
        for a,b,reason in [(1,0,"zero_base"), (-2,-1,"negative_base"), (-1,1,"sign_change")]:
            self.assertEqual(p.compute("growth", [D(a),D(b)]), (None,reason))

    def test_change_holds(self):
        for args in [(1,0,3,4), (1,2,3,0)]:
            self.assertEqual(p.compute("change_bps", list(map(D,args))), (None,"zero_base"))

    def test_immutable(self):
        with self.assertRaisesRegex(ValueError, "immutable_output"):
            p.build(None, None, ROOT)


if __name__ == "__main__":
    unittest.main()
