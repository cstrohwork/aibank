import copy
import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from npx_manager_cross_cycle_review import CURRENT, REPORT, future_review_scope, match_roster

def scope(accession,period,form):
    old=form=="N-PX/A"
    return {"accession":accession,"cik":"0000000001","period":period,"form":form,
            "report_type":REPORT,"manager_file_number":"028-12345","reporting_person":"Test Manager",
            "other_included_managers":0,"is_amendment":"Y" if old else None,
            "amendment_no":"1" if old else None,"amendment_type":"RESTATEMENT" if old else None}

class ManagerDistinctCycleReview(unittest.TestCase):
    def setUp(self):
        self.source=[scope("original",CURRENT,"N-PX"),scope("prior24","2024-06-30","N-PX/A"),scope("prior25","2025-06-30","N-PX/A")]

    def test_distinct_cycles_returns_review_original_only(self):
        self.assertEqual(future_review_scope(self.source),"original")
        self.assertEqual(future_review_scope(list(reversed(self.source))),"original")

    def test_reject_same_period_amendment_or_duplicate_prior_cycle(self):
        for change in (CURRENT,"2025-06-30"):
            a=copy.deepcopy(self.source);a[1]["period"]=change
            with self.assertRaises(ValueError):future_review_scope(a)

    def test_reject_new_hold_or_changed_scope(self):
        for field,value in (("report_type","INSTITUTIONAL MANAGER COMBINATION REPORT"),("other_included_managers",1),
                            ("manager_file_number","028-77777"),("reporting_person","Another Manager"),("cik","0000000002"),
                            ("amendment_type","NEW PROXY VOTING RECORDS"),("amendment_no",None),("is_amendment",None),
                            ("period","2025-12-31"),("form","N-PX")):
            with self.subTest(field=field,value=value):
                a=copy.deepcopy(self.source);a[1][field]=value
                with self.assertRaises(ValueError):future_review_scope(a)

    def test_reject_original_with_amendment_metadata(self):
        for field,value in (("amendment_type","RESTATEMENT"),("amendment_no","1"),("is_amendment","Y"),("form","N-PX/A")):
            a=copy.deepcopy(self.source);a[0][field]=value
            with self.assertRaises(ValueError):future_review_scope(a)

    def test_never_treat_roster_shortfall_as_empty_or_complete(self):
        for observed in (["a"],["a","b","c"],["a","b","b"],[]):
            with self.assertRaises(ValueError):match_roster(["a","b"],observed)
        match_roster(["a","b"],["b","a"],["a","b"],["b","a"])

    def test_duplicate_accession_and_one_only_hold(self):
        with self.assertRaises(ValueError):future_review_scope([self.source[0]])
        a=copy.deepcopy(self.source);a[1]["accession"]=a[0]["accession"]
        with self.assertRaises(ValueError):future_review_scope(a)

if __name__=="__main__":unittest.main()
