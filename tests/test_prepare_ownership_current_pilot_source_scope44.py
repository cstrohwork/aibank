"""Synthetic negative/positive fixtures for the bounded source gate."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_current_pilot_source_scope44 as m

class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.q=dict(accession="0000000000-26-000001",series_id="S000000001",cik="0000000001",portfolio_date="2026-09-30")
        self.ctx=dict(accession=self.q["accession"],series_id=self.q["series_id"],registrant_cik=self.q["cik"],report_date=self.q["portfolio_date"],form="NPORT-P")
        rec=dict(accession=self.q["accession"],fund_id=self.q["series_id"],series_id=self.q["series_id"],registrant_cik=self.q["cik"],identity_basis="sec_series_id",report_date=self.q["portfolio_date"])
        self.idx={"current":{rec["fund_id"]:rec},"incumbent":{rec["fund_id"]:copy.deepcopy(rec)}}
    def test_same_current_and_incumbent_exact(self):
        x=m.lineage(self.q,[self.ctx],[],self.idx)
        self.assertTrue(x["source_lineage_screen_pass"])
        self.assertEqual(x["bounded_same_period_accessions"],[self.q["accession"]])
    def test_amendment_held(self):
        other={**self.ctx,"accession":"0000000000-26-000002","form":"NPORT-P/A"}
        self.assertIn("bounded_same_period_original_conflict",m.lineage(self.q,[self.ctx,other],[],self.idx)["holds"])
    def test_newer_period_held(self):
        other={**self.ctx,"accession":"0000000000-26-000002","report_date":"2026-10-31"}
        self.assertIn("bounded_newer_source_period",m.lineage(self.q,[self.ctx,other],[],self.idx)["holds"])
    def test_cross_registrant_held(self):
        other={**self.ctx,"accession":"0000000000-26-000002","registrant_cik":"0000000002"}
        self.assertIn("bounded_cross_registrant",m.lineage(self.q,[self.ctx,other],[],self.idx)["holds"])
    def test_unverified_context_held(self):
        self.assertIn("bounded_context_unverified",m.lineage(self.q,[self.ctx],[{"cik":self.q["cik"]}],self.idx)["holds"])
    def test_index_replacement_held(self):
        self.idx["incumbent"][self.q["series_id"]]["accession"]="0000000000-26-000003"
        self.assertIn("current_incumbent_exact_selection_not_equal",m.lineage(self.q,[self.ctx],[],self.idx)["holds"])
    def test_lei_only_diagnostic(self):
        self.assertEqual(m.lei_state("5493000QR1WGXIM5V222"),"checksum_valid_literal_only")
        self.assertEqual(m.lei_state("549300W62OY01Q0RFS14"),"invalid_lei_checksum")
        self.assertEqual(m.lei_state("0"*20),"zero_placeholder_not_identity")
        self.assertEqual(m.lei_state(None),"unavailable")
        self.assertEqual(m.lei_state("not-an-LEI"),"invalid_lei_format")
    def test_scope_target_pilots(self):
        self.assertEqual(len(m.TARGET),4)
        self.assertEqual(set(m.PILOTS.values()),{"AAPL","KDP","NVDA","SPGI"})
        self.assertNotIn("0000777535-26-000154",m.SCOPE)

if __name__=="__main__":unittest.main()
