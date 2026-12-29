import json
import sys
import unittest
from collections import Counter
from decimal import Decimal as D, localcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import prepare_us_fundamental_cash_scope63 as p


def read(key):
    return json.loads((ROOT/"validation"/(p.PREFIX+key+".json")).read_bytes())


class CashTest(unittest.TestCase):
    def test_replay_and_placement(self):
        receipt = read("receipt")
        counts = Counter()
        self.assertEqual(len(receipt["panels"]), 6)
        for pin in receipt["panels"]:
            data = (ROOT/"validation"/pin["path"]).read_bytes()
            self.assertEqual(dict(path=pin["path"], **p.o.pin(data)), pin)
            panel = json.loads(data)
            cik = panel["cik"]
            self.assertEqual(panel["metrics"], p.metrics(cik, panel["observations"]))
            for f in panel["observations"]:
                counts[f["status"]] += 1
                self.assertFalse(f["canonical_eligible"])
                if f["cache_tuple"] is None:
                    self.assertIn(cik, ("0000008063", "0001041024"))
                    self.assertEqual(f["role"], p.PPE)
                    continue
                if f["leg"] in ("annual", "control"):
                    self.assertEqual(f["status"], "normalized_only")
                    continue
                place = f["placement"]
                hits = f["original_fact_witness"]["occurrences"]
                self.assertEqual(place["table_serialized_sha256"], p.TABLES[cik]["sha"])
                self.assertEqual(place["row_label"], p.TABLES[cik]["labels"][p.TAGS[f["role"]]])
                self.assertEqual(f["source_accession"], panel["source"]["accession"])
                self.assertEqual([D(x["numeric_value"]) for x in hits
                                  if x["fact_id"] == place["displayed_fact_id"] and not x["hidden"]],
                                 [D(f["cache_tuple"]["val"])])
                if f["status"] == "held":
                    self.assertEqual({D(x["numeric_value"]) for x in hits}, {387000, 400000})
                else:
                    self.assertEqual({D(x["numeric_value"]) for x in hits}, {D(f["cache_tuple"]["val"])})
        self.assertEqual(counts, {"source_exact_for_review": 43, "normalized_only": 44, "held": 9})
        self.assertEqual(receipt["observations"], counts)

    def test_all_vectors(self):
        counts = Counter()
        for cik in p.TABLES:
            panel = read(cik)
            facts = {f["observation_id"]: f for f in panel["observations"]}
            for r in panel["metrics"]:
                self.assertFalse(r["canonical_admitted"])
                operands = [facts[i] for i in r["operand_ids"]]
                counts[r["status"]] += 1
                if r["missing_reason"]:
                    self.assertIsNone(r["value"])
                    self.assertEqual(r["status"], "held")
                    continue
                self.assertFalse(any(f["missing_reason"] for f in operands))
                vals = [D(f["cache_tuple"]["val"]) for f in operands]
                if r["period_type"] == "ttm":
                    self.assertEqual(r["period_start"], "2025-10-01")
                    self.assertEqual(r["period_end"], "2026-09-30")
                    self.assertEqual(vals[1::4], vals[3::4])
                    expected = vals[2]-vals[1]+vals[0]
                    if len(vals) == 8:
                        expected -= vals[6]-vals[5]+vals[4]
                elif r["unit"] == "ratio":
                    self.assertEqual(len({f["days"] for f in operands}), 1)
                    self.assertGreater(vals[1], 0)
                    with localcontext() as ctx:
                        ctx.prec = 60
                        expected = (vals[0]-vals[1])/vals[1]
                else:
                    self.assertEqual(r["metric"], p.FCF)
                    expected = vals[0]-vals[1]
                self.assertLess(abs(D(r["value"])-expected), D("1e-40"))
        self.assertEqual(counts, {"source_exact_for_review": 17, "normalized_bridge_for_review": 17, "held": 38})

    def test_vintage_and_conflict_propagation(self):
        crwv = read("0001769628")["metrics"]
        self.assertEqual([r["missing_reason"] for r in crwv if r["period_type"] == "ttm"],
                         ["prior_ytd_vintage_disagreement"]*5)
        rmti = read("0001041024")
        bad, = [f for f in rmti["observations"] if f["role"] == p.CFO and f["leg"] == "current"]
        affected = [r for r in rmti["metrics"] if bad["observation_id"] in r["operand_ids"]]
        self.assertEqual([r["missing_reason"] for r in affected], ["held_original_exact_context_value_conflict"]*5)

    def test_unequal_periods(self):
        rows = read("0000008063")["metrics"]
        self.assertTrue(all(r["value"] is None for r in rows))
        self.assertEqual({r["days"] for r in rows if r["period_type"] == "ttm"}, {371})

    def test_wrong_inputs(self):
        cik = "0001034760"
        obs = read(cik)["observations"]
        for items in (obs[:-1], obs+[obs[0]], [dict(obs[0], days=10)]+obs[1:]):
            with self.assertRaises(ValueError):
                p.metrics(cik, items)
        r, = [f["cache_tuple"] for f in obs if f["role"] == p.PPE and f["leg"] == "current"]
        for rows in ([], [r, r], [dict(r, unit="EUR")], [dict(r, val=-1)], [dict(r, val="NaN")],
                     [dict(r, accn="other")], [dict(r, tag="PaymentsToAcquireProductiveAssets")]):
            with self.assertRaises(ValueError):
                p.select(dict(cik=cik, fields={p.PPE: rows}), cik, p.PPE, "current")
