import sys
import unittest
from pathlib import Path
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from verify_fundamentals_sparse_anchor_candidate import fixture_order
class SparseAnchor(unittest.TestCase):
    def doc(self):
        return {"issuers":{"0000000001":{"coverage":{"annual_anchor_start_by_end":{}}},
                           "0000000003":{"coverage":{"annual_anchor_start_by_end":{"2025-12-31":"2025-01-01"}}},
                           "0000000002":{"coverage":{"annual_anchor_start_by_end":{"2024-12-31":"2024-01-01"}}}},
                "rows":[{"value":None,"status":"no_observed_fiscal_period"}]}
    def test_select_nonempty_anchor_stably_and_preserve_values(self):
        d=self.doc();old=deepcopy(d);first,new=fixture_order(d)
        self.assertEqual(first,"0000000002");self.assertEqual(next(iter(new["issuers"])),first)
        self.assertEqual(new,old);self.assertEqual(d,old);self.assertEqual(next(iter(d["issuers"])),"0000000001")
    def test_no_eligible_anchor_fails_closed(self):
        d=self.doc()
        for i in d["issuers"].values():i["coverage"]["annual_anchor_start_by_end"]={}
        with self.assertRaisesRegex(ValueError,"no nonempty fiscal-anchor"):fixture_order(d)
    def test_existing_eligible_first_preserved(self):
        d=self.doc();d["issuers"].pop("0000000001");first,new=fixture_order(d)
        self.assertEqual(first,"0000000002");self.assertEqual(new,d)
if __name__=="__main__":unittest.main()
