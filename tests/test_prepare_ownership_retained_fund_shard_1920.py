import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from prepare_ownership_retained_fund_shard_1920 import dispositions, filing_holds

def f(reporter="series:S000000001",date="2026-03-31",**kw):
    return {"disposition":"source_witness_only","reporter_id":reporter,"portfolio_date":date,**kw}
def r(a,n=1,holds=None):
    return {"accession":a,"ordinal":n,"portfolio_date":"2026-03-31","holds":holds or []}

class NewCheckpointTests(unittest.TestCase):
    def test_conflict_holds_entire_filing(self):
        ledger,c,reason,holds,p=dispositions({"a":f(),"b":f("series:S000000002")},
          [r("a",holds=["cusip_isin_conflict"]),r("a",2),r("b")],{"a":2,"b":1})
        self.assertEqual(c,{"held":2,"source_witness_candidate":1})
        self.assertEqual(holds,{"a":["whole_filing_valid_cusip_isin_conflict"]})
        self.assertTrue(all(not x["canonical_eligible"] for x in ledger))
    def test_competing_original_not_selected(self):
        self.assertEqual(filing_holds({"a":f(),"b":f(),"c":f(date="2026-06-30")},[]),
          {"a":["competing_original_same_reporter_portfolio"],"b":["competing_original_same_reporter_portfolio"]})
    def test_scope_unmaterialized_counts(self):
        held={"disposition":"held","reason":"scope_conflict"}
        l,c,_,_,_=dispositions({"a":held},[r("a")],{"a":3})
        self.assertEqual(c,{"held":1,"held_unmaterialized_source_scope":2})
        self.assertIsNone(l[-1]["portfolio_date"])
    def test_missing_duplicate_foreign_abort(self):
        for items in ([r("a"),r("a")],[r("b")],[],[r("a",2)]):
            with self.assertRaises(ValueError):dispositions({"a":f()},items,{"a":1})
    def test_no_admission_even_clean(self):
        l,c,_,_,_=dispositions({"a":f()},[r("a")],{"a":1})
        self.assertEqual(c,{"source_witness_candidate":1})
        self.assertFalse(l[0]["canonical_eligible"])

if __name__=="__main__":unittest.main()
