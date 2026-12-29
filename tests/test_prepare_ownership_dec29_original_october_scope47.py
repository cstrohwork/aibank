"""Synthetic regressions only; real archive replay is separate."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_dec29_original_october_scope47 as m

class Scope47Tests(unittest.TestCase):
    def setUp(self):
        self.meta=dict(portfolio_date=m.PERIOD,public_filing_date=m.CUTOFF,accepted_at="2026-12-28T20:01:59-05:00",knowledge_date=m.CUTOFF,series_id="S000000001",registrant_id="cik:0000000001",accession="0000000001-26-000001",acceptance_status="source_acceptance_recovered_normalized_null")
        self.norm=dict(report_date=m.PERIOD,filing_date=m.CUTOFF)
        self.index=dict(fund_id="S000000001",series_id="S000000001",registrant_cik="0000000001",identity_basis="sec_series_id",report_date=m.SEPT,accession="prior")
        self.cohort=[dict(series_id="S000000001")]
    def test_acceptance_public_date_distinct(self):
        self.assertEqual(m.date_witness(self.meta,self.norm),("source_acceptance_recovered_normalized_null","2026-12-28"))
    def test_explicit_same_instant_different_zone(self):
        self.norm["accepted_at"]="2026-12-29T01:01:59+00:00"
        self.assertEqual(m.date_witness(self.meta,self.norm)[0],"normalized_acceptance_already_exact")
    def test_conflicting_or_naive_acceptance_is_held(self):
        for dt in ("2026-12-28T20:01:59","2026-12-29T06:00:00+00:00","N/A"):
            self.norm["accepted_at"]=dt
            self.assertEqual(m.date_witness(self.meta,self.norm)[0],"normalized_acceptance_conflict_held")
    def test_no_future_or_portfolio_leak(self):
        for k,v in (("accepted_at","2026-12-30T01:00:00-05:00"),("portfolio_date",m.SEPT),("public_filing_date","2026-12-28")):
            changes=dict(self.meta,**{k:v})
            with self.assertRaises(ValueError):m.date_witness(changes,self.norm)
    def test_index_exact_prior_and_ambiguity(self):
        c=m.selected_comparator([self.index],self.meta)
        self.assertEqual(c["state"],"older_selected_period")
        self.assertEqual(m.lineage_screen(self.meta,c,self.cohort),[])
        bad=m.selected_comparator([self.index,self.index],self.meta)
        self.assertTrue(m.lineage_screen(self.meta,bad,self.cohort))
        self.assertTrue(m.lineage_screen(self.meta,c,self.cohort*2))
    def test_mismatching_registrant_or_newer(self):
        for field,v in (("registrant_cik","0000000009"),("report_date","2026-11-30")):
            c=m.selected_comparator([dict(self.index,**{field:v})],self.meta)
            self.assertTrue(m.lineage_screen(self.meta,c,self.cohort))
    def test_acceptance_conflict_holds_lineage(self):
        c=m.selected_comparator([self.index],self.meta)
        self.meta["acceptance_status"]="normalized_acceptance_conflict_held"
        self.assertEqual(m.lineage_screen(self.meta,c,self.cohort),["acceptance_conflict"])
    def test_reciprocal_excludes_held(self):
        row={k:None for k in ("accession","ordinal","source_reporter_id","source_registrant_id","cusip_reported_literal","isin_reported","quantity","quantity_unit","value_usd","portfolio_date","public_filing_date","accepted_at","source_sha256","canonical_eligible")}
        row.update(accession="a",ordinal=1,source_reporter_id="series:1",source_registrant_id="cik:1",cusip_reported_literal="037833100",canonical_eligible=False,preliminary_US_equity_source_review_candidate=True)
        held=dict(row,ordinal=2,preliminary_US_equity_source_review_candidate=False)
        one,two=m.reciprocal([row,held])
        self.assertEqual(one,two);self.assertEqual(len(one),1);self.assertFalse(one[0]["canonical_eligible"])
        with self.assertRaises(ValueError):m.reciprocal([row,row])
if __name__=="__main__":unittest.main()
