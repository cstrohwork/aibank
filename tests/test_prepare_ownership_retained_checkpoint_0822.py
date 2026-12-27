import sys
import unittest
from pathlib import Path
from datetime import datetime
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_retained_checkpoint_0822 as s

BASE=(b"<ACCEPTANCE-DATETIME>20260526160345\n"
      b"ACCESSION NUMBER:\t0002071691-26-011473\n"
      b"CONFORMED SUBMISSION TYPE:\tNPORT-P\n"
      b"CONFORMED PERIOD OF REPORT:\t20260331\n"
      b"FILED AS OF DATE:\t20260526\n"
      b"FILER:\n\tCENTRAL INDEX KEY:\t0001027263\n<DOCUMENT>")
REC={"accession":"0002071691-26-011473","form":"NPORT-P","filing_date":"2026-05-26","cik":"0001027263"}

class CheckpointTests(unittest.TestCase):
    def test_exact_header(self):
        self.assertEqual(s.strict_header(BASE,REC),("2026-03-31","2026-05-26",datetime(2026,5,26,16,3,45)))
    def test_duplicate_malformed_portfolio(self):
        with self.assertRaises(ValueError):
            s.strict_header(BASE.replace(b"FILED AS OF DATE:",b"CONFORMED PERIOD OF REPORT: garbage\nFILED AS OF DATE:"),REC)
    def test_trailing_tokens(self):
        for old,new in [(b"20260331\n",b"20260331-extra\n"),(b"20260526\n",b"20260526 token\n"),(b"20260526160345\n",b"20260526160345x\n")]:
            with self.subTest(new=new), self.assertRaises(ValueError):
                s.strict_header(BASE.replace(old,new),REC)
    def test_impossible_acceptance(self):
        with self.assertRaises(ValueError):s.strict_header(BASE.replace(b"20260526160345",b"20260226160345"),REC)
    def test_wrong_filer(self):
        with self.assertRaises(ValueError):s.strict_header(BASE.replace(b"0001027263",b"0001027264"),REC)
    def test_native_literal_all_isins(self):
        self.assertTrue(s.native_conflict({"cusip_reported":"037833100","all_reported_isins":["US0378331005","US67066G1040"]}))
        self.assertFalse(s.native_conflict({"cusip_reported":"000000000","all_reported_isins":["US67066G1040"]}))
        self.assertFalse(s.native_conflict({"cusip_reported":"037833100","all_reported_isins":["US0378331005","US67066G1041"]}))
    def test_literal_conflict_holds_entire_filing(self):
        rows=[{"ordinal":1,"holds":[],"cusip_reported":"037833100","all_reported_isins":["US67066G1040"]},
              {"ordinal":2,"holds":["old"],"cusip_reported":"000000000","all_reported_isins":[]}]
        with patch.object(s.p50,"scoped_holds",return_value=([],[])):
            whole,_=s.scoped_holds(rows,"fund","series:S000000001",s.PERIOD)
        self.assertEqual(whole,[s.NATIVE_CONFLICT]);self.assertTrue(all(s.NATIVE_CONFLICT in r["holds"] and r["disposition"]=="held" for r in rows));self.assertIn("old",rows[1]["holds"])
    def test_distinct_period_never_overlaps(self):
        meta={"series_id":"S000000001","portfolio_date":s.PERIOD}
        self.assertEqual(s.scope_reason(meta,{("S000000001","2026-06-30"):[{"form":"NPORT-P/A"}]},set()),[])
    def test_matching_prior_amendment_is_hold_not_event(self):
        meta={"series_id":"S000000001","portfolio_date":s.PERIOD}
        key=("S000000001",s.PERIOD)
        self.assertEqual(s.scope_reason(meta,{key:[{"form":"NPORT-P/A"}]},{key}),[s.OVERLAP,s.COMPETING])

if __name__=="__main__":unittest.main()
