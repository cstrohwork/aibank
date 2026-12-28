import json
import tempfile
import unittest
from pathlib import Path
from copy import deepcopy
import prepare_us_fundamental_statement_outside_prior_113_124 as m

def source(cik,forms):
    return {"cik":cik,"source_url":f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json",
            "fields":{"revenue":[{"form":f} for f in forms]}}

class ScopeTest(unittest.TestCase):
    def test_no_annual_form_no_cross_cik_annual(self):
        s,forms=m.classify_forms(source("0000000001",["10-Q"]),"0000000001")
        self.assertEqual(s,"held_missing_domestic_annual_or_interim_form")
        self.assertEqual(forms,["10-Q"])
    def test_foreign_even_with_both_domestic_held(self):
        self.assertEqual(m.classify_forms(source("0000000001",["10-K","10-Q","20-F"]),"0000000001")[0],
                         "held_foreign_or_mixed_filing_forms")
    def test_domestic_form_not_admission(self):
        self.assertEqual(m.classify_forms(source("0000000001",["10-K","10-Q","10-K/A"]),"0000000001")[0],
                         "domestic_form_candidate")
    def test_mismatched_source_identity(self):
        with self.assertRaises(ValueError):
            m.classify_forms(source("0000000001",["10-K","10-Q"]),"0000000002")
    def test_exact_listing_ticker_no_duplicate_prior_or_foreign(self):
        rows=[]
        for i,name in enumerate(["TARGET INC","PRIOR INC","FOREIGN INC","TARGET PLC","MISMATCH INC","SECOND INC"],1):
            rows.append({"cik":f"{i:010d}","ticker":f"T{i}","name":name,"weight_pct":1/i,"currency":"USD",
                         "universe_memberships":["S&P1500_proxy"],"mapping_status":"unique_sec_ticker_match_current"})
        rows.append({**rows[0],"ticker":"T1B","weight_pct":0.1})
        listing=[{"cik":x["cik"],"ticker":x["ticker"],"mapping_status":"unique_sec_exchange_ticker_match_current"}
                 for x in rows if x["ticker"]!="T5"]
        cache={x["cik"]:{"path":x["cik"]+".json.gz"} for x in rows}
        p=m.scope_pool({"securities":rows},{"securities":listing},cache,{},{"0000000002"},{"0000000003"})
        self.assertEqual([x["cik"] for x in p],["0000000001","0000000006"])
    def test_scope_digest_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"scope.json";path.write_text(json.dumps({"selection_scope":{"selection":[]}}))
            with self.assertRaises(ValueError):m.scope_input(path)
    def test_tree_claim_is_not_content_proof(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"tree.json";path.write_text(json.dumps({"sha":"f"*40,"truncated":False,"tree":[{"type":"blob","mode":"100644","path":"1.json.gz","sha":"0"*40}]}))
            with self.assertRaises(ValueError):m.tree_entries(path,"f"*40)

if __name__=="__main__":unittest.main()
