import sys
from pathlib import Path
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_statement_cohort_extension as s


def view(a,l,p):
    def o(v,t):
        return None if v is None else {"value":v,"inputs":[{"tag":t}]}
    return {"period_end":"2026-09-30","statements":{"balance_sheet":[
        {"metric":"assets","observation":o(a,"Assets")},
        {"metric":"liabilities","observation":o(l,"Liabilities")},
        {"metric":"equity","observation":o(p,"StockholdersEquity")}]}}
class EquityScreen(unittest.TestCase):
    def test_incomplete_not_zero(self):
        self.assertEqual(s.equity_screen({},"x","quarterly",view(10000,5000,None))["status"],"incomplete_assets_liabilities_equity")
    def test_within_not_approval(self):
        r=s.equity_screen({},"x","quarterly",view(100000,70000,30000))
        self.assertEqual(r["status"],"within_screen_not_scope_approval")
        self.assertEqual(r["canonical_admitted"],0)
    def test_exception_context_held(self):
        with patch.object(s.e,"reconcile",side_effect=ValueError("mixed_context")):
            r=s.equity_screen({},"x","quarterly",view(100000,70000,10000))
        self.assertEqual(r["status"],"held_scope_or_source_context")
        self.assertIsNone(r["consolidated_equity_candidate"])
        self.assertTrue(all(x["value"] is None for x in r["dependent_ratio_holds"].values()))
    def test_exact_closure_separate(self):
        v=view(100000,70000,10000)
        with patch.object(s.e,"reconcile",return_value={"candidate_status":"exact_same_accession_consolidated_equity_candidate","consolidated_equity_candidate":{"value":30000}}):
            r=s.equity_screen({},"x","quarterly",v)
        self.assertEqual(v["statements"]["balance_sheet"][-1]["observation"]["value"],10000)
        self.assertEqual(r["equity_evidence"]["consolidated_equity_candidate"]["value"],30000)
        self.assertEqual(r["canonical_admitted"],0)
    def test_missing_prior_rejected(self):
        with self.assertRaises(FileNotFoundError):s.verify_previous(Path("/not-a-receipt"))
