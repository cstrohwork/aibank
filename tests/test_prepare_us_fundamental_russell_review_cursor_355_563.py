"""Regression cases for the isolated next-cursor source preparation."""
import copy
import sys
import unittest
import tempfile
from unittest import mock
import json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_russell_review_cursor_355_563 as p

def unit(cik, count=1, held=0, both=True):
    return {"cik":cik, "counts":{"candidate":count,"review_hold":held},
            "equity_screen_status":{"annual":"within_screen_not_scope_approval",
                                    "quarterly":"within_screen_not_scope_approval" if both else "hold"}}

def metric(name, period="ttm", status="available", value=0):
    return {"metric":name,"period_type":period,"status":status,"value":value,
            "unit":"USD","basis":["original"],"method":"bridge",
            "start_date":"2025-10-01","end_date":"2026-09-30","input_ids":["proof"]}

class ReviewCursorTest(unittest.TestCase):
    def test_predecessor_receipt_pin_rejects_before_scope(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/p.PREVIOUS_RECEIPT).write_text("{}")
            with mock.patch.object(p.old,"read_scope",return_value=([],{}, {},{},545)):
                with self.assertRaisesRegex(Exception,"fifth prior receipt pin"):
                    p.read_scope(root)

    def test_prior_scope_rejects_tampered_roster_even_if_pin_matches(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            data={"scope_ciks":list(p.old.SCOPE[:-1])+[p.SCOPE[0]],
                  "candidate_issuer_denominator":128,"metric_slot_denominator":3200}
            (root/p.PREVIOUS_RECEIPT).write_text(json.dumps(data))
            with mock.patch.object(p.old,"read_scope",return_value=([],{}, {},{},545)), \
                 mock.patch.object(p.yoy,"pin",return_value={"sha256":p.PREVIOUS_SHA,"git_blob":p.PREVIOUS_BLOB}):
                with self.assertRaisesRegex(Exception,"fifth prior scope"):
                    p.read_scope(root)

    def test_disjoint_order_and_screen(self):
        rows=[unit("A",100),unit("B",12,1),unit("C",3),unit("D",4,both=False),
              unit("E",0),unit("F",9),unit("G",9)]
        self.assertEqual([x["cik"] for x in p.choose(rows,{"A"})],["F","G","C","B"])

    def test_quarter_review_blocks_direct_and_fcf_even_zero(self):
        rows=[metric("operating_cash_flow"),metric("free_cash_flow"),metric("revenue"),
              metric("operating_cash_flow",period="annual")]
        u={"periods":{"quarterly":{"dispositions":[
            {"metric":"operating_cash_flow","disposition":"review_hold","reason":"mixed_ytd_vintages"}]}}}
        old=copy.deepcopy(rows)
        self.assertEqual(p.review_gate(rows,u),2)
        for r in rows[:2]:
            self.assertIsNone(r["value"])
            self.assertEqual(r["status"],"quarterly_statement_review_hold")
            self.assertEqual(r["input_ids"],["proof"])
            self.assertIn("operating_cash_flow:mixed_ytd_vintages",r["basis"])
        self.assertEqual(rows[2:],old[2:])

    def test_existing_hold_preserved_and_capex_gate(self):
        rows=[metric("free_cash_flow",status="fcf_component_held",value=None),
              metric("free_cash_flow"),metric("operating_cash_flow")]
        u={"periods":{"quarterly":{"dispositions":[
            {"metric":"capital_expenditure","disposition":"review_hold","reason":"review"}]}}}
        old=copy.deepcopy(rows)
        self.assertEqual(p.review_gate(rows,u),1)
        self.assertEqual(rows[0],old[0])
        self.assertEqual(rows[2],old[2])
        self.assertEqual(rows[1]["status"],"quarterly_statement_review_hold")

    def test_recomputation_holds_and_wrong_value(self):
        ev={"a":{"payload":{"inputs":[],"value":120}},
            "b":{"payload":{"inputs":[],"value":100}}}
        rows=[{"status":"available","calculation":"yoy","metric":"revenue",
               "input_ids":["a","b"],"value":120/100-1},
              {"status":"held","value":None}]
        self.assertEqual(p.verify_actual(rows,ev,{"fields":{}}),(0,1))
        rows[0]["value"]=0.25
        with self.assertRaises(Exception):
            p.verify_actual(rows,ev,{"fields":{}})

    def test_evidence_must_match_source_tuple(self):
        fact={k:"x" for k in p.yoy.FIELDS}
        i=dict(zip(p.yoy.INPUT,p.yoy.key(fact)))
        i.update(cik="c",metric="revenue")
        ev={"e":{"payload":{"inputs":[i]}}}
        raw={"cik":"c","fields":{"revenue":[fact]}}
        self.assertEqual(p.verify_actual([],ev,raw),(1,0))
        i["value"]="different"
        with self.assertRaises(Exception):
            p.verify_actual([],ev,raw)

    def test_roster_separates_candidates_and_holds(self):
        rows=[dict(metric(f"m{i}",status="available" if i%2==0 else "held",value=0 if i%2==0 else None),cik="C",calculation="ttm") for i in range(25)]
        r=p.review_roster("C",{"raw_source_pin":{"git_blob":"x"}},rows,"panel")
        self.assertEqual(r["status_counts"],{"available":13,"held":12})
        self.assertEqual(len(r["available_metric_identities"]),13)
        self.assertEqual(r["canonical_admitted"],0)
        self.assertEqual(r["independent_review"],"pending")
        self.assertEqual(sum(r["period_status_counts"].values()),25)
        with self.assertRaisesRegex(Exception,"issuer metric denominator"):
            p.review_roster("C",{},rows[:-1],"panel")
        rows[2]["metric"]=rows[0]["metric"]
        with self.assertRaisesRegex(Exception,"duplicate available identity"):
            p.review_roster("C",{},rows,"panel")

    def test_review_order_keeps_hold_only_separate(self):
        def row(cik, ids, holds):
            return {"cik":cik,"panel":"p","source":{"statement_counts":{"review_hold":holds}},
                    "status_counts":{"available":len(ids),"held":25-len(ids)},"available_metric_identities":ids}
        roster=[row("B",["annual:a:yoy"],1),row("A",["annual:a:yoy"],0),
                row("C",["annual:a:yoy","quarterly:b:yoy"],3),row("D",[],2)]
        out=p.review_order(roster)
        self.assertEqual([x["cik"] for x in out["candidate_order"]],["C","A","B"])
        self.assertEqual([x["cik"] for x in out["all_slots_held"]],["D"])
        roster[0]["status_counts"]["available"]=2
        with self.assertRaisesRegex(Exception,"issuer review count"):
            p.review_order(roster)

class ActualScope(unittest.TestCase):
    @unittest.skipUnless(__import__("os").getenv("CS_SCOPE43_STATEMENTS"),"actual pinned receipts not supplied")
    def test_exact_remaining_roster(self):
        import os
        units,desc,pins,prior,n=p.read_scope(Path(os.environ["CS_SCOPE43_STATEMENTS"]))
        self.assertEqual(n,209)
        self.assertEqual(tuple(u["cik"] for u in units),p.SCOPE)
        self.assertEqual(len(set(p.SCOPE)),209)
        self.assertEqual(len(prior),5)
        self.assertEqual(len(pins),5)

if __name__=="__main__":
    unittest.main()
