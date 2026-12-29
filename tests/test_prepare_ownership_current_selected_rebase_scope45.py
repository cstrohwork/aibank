"""Synthetic regressions for stale legacy selection vs actual market and scoped v1 gate."""
import copy,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_current_selected_rebase_scope45 as m
class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.q=dict(accession="0000000001-26-000001",series_id="S000000001",cik="0000000001",portfolio_date="2026-09-30")
        self.ctx=dict(accession=self.q["accession"],series_id=self.q["series_id"],registrant_cik=self.q["cik"],report_date=self.q["portfolio_date"],form="NPORT-P")
        r=dict(accession=self.q["accession"],fund_id=self.q["series_id"],series_id=self.q["series_id"],registrant_cik=self.q["cik"],identity_basis="sec_series_id",report_date=self.q["portfolio_date"])
        p={**r,"accession":"0000000001-26-000002","report_date":"2026-06-30"}
        self.idx={"current":{r["fund_id"]:r},"incumbent":{p["fund_id"]:p}}
    def test_older_june_selection(self):self.assertTrue(m.lineage(self.q,[self.ctx],[],self.idx)["source_lineage_screen_pass"])
    def test_same_period_not_stale(self):
        self.idx["incumbent"]=copy.deepcopy(self.idx["current"])
        self.assertIn("not_exact_selected_period_transition",m.lineage(self.q,[self.ctx],[],self.idx)["holds"])
    def test_amendment_collision(self):
        other={**self.ctx,"accession":"0000000001-26-000003","form":"NPORT-P/A"}
        self.assertIn("bounded_same_period_original_conflict",m.lineage(self.q,[self.ctx,other],[],self.idx)["holds"])
    def test_cross_registrant_hold(self):
        other={**self.ctx,"registrant_cik":"0000000002","report_date":"2026-10-31"}
        h=m.lineage(self.q,[self.ctx,other],[],self.idx)["holds"]
        self.assertIn("bounded_cross_registrant_identity",h);self.assertIn("bounded_newer_source_period",h)
    def test_ambiguous_context_hold(self):
        self.assertIn("bounded_unverified_context",m.lineage(self.q,[self.ctx],[{"cik":self.q["cik"]}],self.idx)["holds"])
    def test_no_duplicate_market_admission(self):
        r={"preliminary_US_equity_source_review_candidate":True};z={"reciprocal_state":"exact_reciprocal_existing_incumbent_market_row"}
        self.assertEqual(m.classify(r,{},z,True),"legacy_selected_cache_stale_existing_market_duplicate")
        self.assertEqual(m.classify(r,{},z,False),"prior_selection_comparator_held")
        z["reciprocal_state"]="source_ordinal_absent_in_both_exact_literal_assets"
        self.assertEqual(m.classify(r,{},z,True),"strict_source_candidate_absent_both_market_assets_needs_canonical_review")
        r["preliminary_US_equity_source_review_candidate"]=False
        self.assertEqual(m.classify(r,{},z,True),"source_scope_held")
    def fixture(self,base):
        d=base/"v1";d.mkdir();common=dict(release_id="canonical-test",period="2026-09-30",lane="fund",next_cursor=None,positions=[])
        cov=dict(release_id="canonical-test",period="2026-09-30",issuers=[dict(ticker=t,security_id="cusip:"+c,counts={"firm":{"position_rows":0},"fund":{"position_rows":0}}) for c,t in m.s.PILOTS.items()])
        (d/"coverage.json").write_text(json.dumps(cov))
        (d/("reporter-"+self.q["series_id"]+".json")).write_text(json.dumps(dict(common,reporter_id="series:"+self.q["series_id"])))
        for t in m.s.PILOTS.values():(d/("ticker-"+t+".json")).write_text(json.dumps(dict(common,ticker=t)))
        return d
    def test_v1_empty_scoped_only(self):
        with tempfile.TemporaryDirectory() as a:
            p=Path(a);self.fixture(p);r=m.v1_verify(p,[self.q],[])
            self.assertEqual(r["scope_reciprocal_rows"],0);self.assertEqual(r["pinned_body_count"],6)
            self.assertIn("pilot CUSIPs only",r["limitations"])
    def test_v1_release_drift(self):
        with tempfile.TemporaryDirectory() as a:
            p=Path(a);d=self.fixture(p);f=d/"ticker-AAPL.json";z=json.loads(f.read_text());z["release_id"]="other";f.write_text(json.dumps(z))
            with self.assertRaisesRegex(ValueError,"v1_ticker_release_scope"):m.v1_verify(p,[self.q],[])
    def test_v1_wrong_counts(self):
        with tempfile.TemporaryDirectory() as a:
            p=Path(a);d=self.fixture(p);f=d/"coverage.json";z=json.loads(f.read_text());z["issuers"][0]["counts"]["fund"]["position_rows"]=1;f.write_text(json.dumps(z))
            with self.assertRaisesRegex(ValueError,"v1_ticker_count"):m.v1_verify(p,[self.q],[])
if __name__=="__main__":unittest.main()
