import unittest
from unittest.mock import patch
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_retained_checkpoint_1022 as p
class ScopeTests(unittest.TestCase):
    def meta(self,**kw):
        return dict({"registrant_id":"cik:"+p.p82.CIK,"series_id":"S0001","portfolio_date":"2026-03-31"},**kw)
    def test_clean_scope(self):
        self.assertEqual(p.scope_holds(self.meta(),{},set()),[])
    def test_prior_overlap_is_held(self):
        k=("S0001","2026-03-31")
        self.assertEqual(p.scope_holds(self.meta(),{k:[{"form":"NPORT-P/A"}]},set()),["same_series_period_prior_retained_vintage_review"])
    def test_non_eq_held(self):
        self.assertIn("prior_registrant_series_window_not_reconciled",p.scope_holds(self.meta(registrant_id="cik:0000012601"),{},set()))
    def test_outside_and_competing_original_held(self):
        k=("S0001","2026-01-31")
        self.assertEqual(p.scope_holds(self.meta(portfolio_date=k[1]),{}, {k}),["outside_four_priority_portfolio_dates","same_series_period_competing_original_in_batch"])
    def test_same_series_other_date_not_overlap(self):
        self.assertEqual(p.scope_holds(self.meta(),{("S0001","2025-12-31"):[]},set()),[])
    def header(self):
        return (b"ACCESSION NUMBER: 0000000001-26-000001\nCONFORMED SUBMISSION TYPE: NPORT-P\n"
            b"CONFORMED PERIOD OF REPORT: 20260331\nFILED AS OF DATE: 20260526\n"
            b"<ACCEPTANCE-DATETIME>20260525181221\n<DOCUMENT>")
    def ledgerrow(self):
        return {"accession":"0000000001-26-000001","form":"NPORT-P","filing_date":"2026-05-26","cik":"0000000001"}
    def test_duplicate_acceptance_blocked(self):
        with self.assertRaisesRegex(ValueError,"strict_header_literal"):
            p.strict_originals(self.header().replace(b"<DOCUMENT>",b"<ACCEPTANCE-DATETIME>20260525181221\n<DOCUMENT>"),self.ledgerrow())
    def test_malformed_report_date_blocked(self):
        with self.assertRaisesRegex(ValueError,"strict_header_literal"):
            p.strict_originals(self.header().replace(b"20260331",b"202603"),self.ledgerrow())
    def test_wrong_accession_blocked(self):
        with self.assertRaisesRegex(ValueError,"accession"):
            p.strict_originals(self.header().replace(b"0000000001-26-000001",b"0000000001-26-000002"),self.ledgerrow())
    def test_acceptance_before_report_blocked(self):
        with self.assertRaisesRegex(ValueError,"date_chronology"):
            p.strict_originals(self.header().replace(b"20260525181221",b"20260330181221"),self.ledgerrow())
    def test_immutable_output_guard(self):
        with self.assertRaisesRegex(ValueError,"immutable_output_exists"):
            p.prepare(Path("unused"),Path("unused"),Path(__file__).parent)
    def test_delta_requires_exact_archive_denominator(self):
        with self.assertRaisesRegex(ValueError,"archive_monotonicity"):
            p.select({}, {})
if __name__=="__main__":
    unittest.main()
