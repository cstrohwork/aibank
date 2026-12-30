import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_pilotcells_scope88 as kit


def cell(s,width=1,height=1):
    return dict(text=s,colspan=width,rowspan=height)


class PilotCells(unittest.TestCase):
    def test_parent_scope_and_dollars(self):
        rows = [
            [cell("Condensed Consolidated Statements of Income - USD ($)",1,2),
             cell("3 Months Ended",2),cell("9 Months Ended",2)],
            [cell(v) for v in ["Sep. 30, 2026","Sep. 30, 2025"]*2],
            [cell("Income Statement [Abstract]")],
            [cell(v) for v in ["Net income","10","20","30","40"]],
            [cell(v) for v in ["Net income attributable to KDP","5","15","25","35"]],
            [cell("Earnings per common share:")]]
        st = dict(cik=kit.KDP,rows=rows,period_type="quarterly",accession="unit",
                  filed="2026-11-09",source_url="unit",rows_json=json.dumps(rows))
        self.assertEqual(kit.locate(st,"net_income",2,"2026-09-30")["amount"],25)
        with self.assertRaises(ValueError):
            kit.locate(st,"net_income",0,"2026-09-30")
        with self.assertRaises(ValueError):
            kit.locate(st,"net_income",3,"2026-09-30")
        rows.pop(4)
        with self.assertRaises(ValueError):
            kit.locate(st,"net_income",2,"2026-09-30")

    def test_source_pin(self):
        with self.assertRaises(ValueError):
            kit.match({"sources":[[]]},[1,"USD","2025-01-01","reported",[-1]],
                      dict(value=1,unit="USD",start_date="2025-01-01",inputs=[]))
        with self.assertRaises(ValueError):
            kit.match({},[0,"USD","","reported",[]],None)

    def test_no_release_on_parent_hold(self):
        r = dict(cik=kit.NVIDIA,period_type="ttm",period_end="2026-10-25",metric="revenue",
                 calculation="yoy",as_of="2026-12-27",formula_version="test",value=None,input_ids=["x"])
        entry = dict(key=kit.pilot.key(r),decision="preserve_null")
        details = dict(evidence={"x":dict(kind="same_filing_comparative_ytd",payload=dict(metric="revenue"))},
                       witnesses={"revenue":dict(quarter_sum_minus_ytd=-1)})
        kit.propagate(dict(rows=[r]),[entry],{kit.NVIDIA:details})
        self.assertEqual(entry["additional_hold_ids"],["x"])
        self.assertEqual(entry["review_status"],"preserve_null")
        self.assertIsNone(entry["review_value"])

    @unittest.skipUnless(all(os.getenv(k) for k in
        ("SCOPE83_SELECTOR","SCOPE87_MANIFEST","SCOPE88_PROJECTION")),"sealed inputs required")
    def test_retained_projection(self):
        args = [Path(os.environ[k]) for k in ("SCOPE83_SELECTOR","SCOPE87_MANIFEST","SCOPE88_PROJECTION")]
        raw, proof = kit.build(*args)
        self.assertEqual(raw,(kit.pilot.ROOT/"validation/2026-12-30-us-pilotcells-scope88.json").read_bytes())
        doc = json.loads(proof)
        receipt = json.loads(raw)
        self.assertEqual(kit.sha(proof),receipt["proof_sha256"])
        self.assertEqual(receipt["period_mismatches"],[[kit.APPLE,"quarterly","2026-06-27","2026-09-26"]])
        self.assertEqual(len(receipt["held_numeric"]),7)
        self.assertEqual(len({tuple(r["key"]) for r in doc["ledger"]}),608)
        self.assertEqual(sum(x["review_value"] is not None for x in doc["ledger"]),298)
        for x in doc["ledger"]:
            if x["additional_hold_ids"] or x["decision"]!="pilot_sql_match_for_review":
                self.assertIsNone(x["review_value"])
        self.assertNotIn(kit.SPGI,doc["bridges"])
        for c,bridge in doc["bridges"].items():
            self.assertEqual(len(bridge["bindings"]),7)
            for w in bridge["witnesses"].values():
                difference = sum(f["value"] for f in w["quarters"])-w["ytd"]["cell"]["amount"]
                self.assertEqual(difference,-1000000 if c==kit.NVIDIA else 0)
            for binding in bridge["bindings"]:
                self.assertEqual(binding["candidate"] is None,c==kit.NVIDIA)
                self.assertFalse(binding["admitted"])
        alt = {e["candidate"]["metric"]:e["candidate"]["value"]
               for e in doc["bridges"][kit.KDP]["bindings"] if e["disposition"]=="separate_10k_alternative"}
        self.assertEqual(alt,dict(net_income=1647000000,net_margin=1647/23128))
