"""Boundary fixtures only; retained archive replay separately."""
import copy
import gzip
import json
import tempfile
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_current_selected_rebase_scope43 as m

class RebaseTests(unittest.TestCase):
    def setUp(self):
        self.q=dict(accession="fixture-1",cik="0000000001",series_id="S000000001",portfolio_date="2026-09-30",filing_date="2026-11-24",selected_rows=1)
        self.current=dict(fund_id=self.q["series_id"],series_id=self.q["series_id"],identity_basis="sec_series_id",registrant_cik=self.q["cik"],accession=self.q["accession"],report_date=self.q["portfolio_date"],filing_date=self.q["filing_date"],holdings_count=1,file="fixture.json",source="https://example.invalid/primary_doc.xml",fund_name="Fixture",position_coverage="parsed_supported_positions")
        self.prior=self.current|dict(accession="fixture-0",report_date="2026-06-30",filing_date="2026-08-27")
        self.indexes={k:{self.q["series_id"]:r} for k,r in [("current",self.current),("predecessor",self.prior),("incumbent",self.prior)]}
        self.census=[dict(accession=self.q["accession"],series_id=self.q["series_id"],registrant_cik=self.q["cik"],report_date=self.q["portfolio_date"],form="NPORT-P")]
        self.row=dict(source_economic_tuple_verified=True,source_identity_tuple_verified=True,cusip_reported_literal="037833100",isin_reported=None,quantity="10",value_usd="20",quantity_unit="NS",issuer="Fixture",asset_category="EC",position_title="Ordinary",reported_native_currency="USD",payoff_profile="Long")
    def test_current_exact_and_prior_older_pass(self):
        self.assertTrue(m.lineage(self.q,self.census,[],self.indexes)["source_lineage_screen_pass"])
    def test_current_wrong_same_period_holds(self):
        self.indexes["current"][self.q["series_id"]]=self.current|{"accession":"wrong"}
        self.assertFalse(m.lineage(self.q,self.census,[],self.indexes)["source_lineage_screen_pass"])
    def test_newer_source_period_holds(self):
        self.census.append(self.census[0]|{"accession":"newer","report_date":"2026-10-31"})
        self.assertIn("bounded_newer_source_period",m.lineage(self.q,self.census,[],self.indexes)["holds"])
    def test_same_period_amendment_holds(self):
        self.census.append(self.census[0]|{"accession":"amended","form":"NPORT-P/A"})
        self.assertIn("bounded_same_period_original_conflict",m.lineage(self.q,self.census,[],self.indexes)["holds"])
    def test_unverified_context_holds(self):
        self.assertIn("bounded_unassigned_or_unverified_context",m.lineage(self.q,self.census,[{"cik":self.q["cik"]}],self.indexes)["holds"])
    def test_unrelated_context_does_not_hold(self):
        self.assertTrue(m.lineage(self.q,self.census,[{"cik":"0000000002"}],self.indexes)["source_lineage_screen_pass"])
    def test_strict_current_ordinal_gate(self):
        self.assertIsNone(m.selected_row_gate(self.row,copy.deepcopy(self.row)))
        self.assertEqual(m.selected_row_gate(self.row,self.row|{"source_economic_tuple_verified":False}),"current_selected_economic_tuple_hold")
        self.assertEqual(m.selected_row_gate(self.row,self.row|{"source_identity_tuple_verified":False}),"current_selected_identity_tuple_hold")
        self.assertEqual(m.selected_row_gate(self.row,self.row|{"quantity":"11"}),"current_selected_raw_witness_conflict")
    def test_selected_primary_doc_source_provenance(self):
        r=self.current|{"holdings":[{}],"reported_position_count":1,"total_assets_reported":"100"}
        meta={"reporter_name":"Fixture","total_assets_reported_usd":"100"}
        self.assertEqual(m.current_metadata(self.q,r,self.current,meta)["source"],r["source"])
        with self.assertRaises(ValueError):m.current_metadata(self.q,r|{"source":"https://example.invalid/wrong"},self.current,meta)
    def test_selected_wrong_denominator(self):
        r=self.current|{"holdings":[],"reported_position_count":1,"total_assets_reported":"100"}
        with self.assertRaises(ValueError):m.current_metadata(self.q,r,self.current,{"reporter_name":"Fixture","total_assets_reported_usd":"100"})
    def test_selected_wrong_assets(self):
        r=self.current|{"holdings":[{}],"reported_position_count":1,"total_assets_reported":"99"}
        with self.assertRaises(ValueError):m.current_metadata(self.q,r,self.current,{"reporter_name":"Fixture","total_assets_reported_usd":"100"})

class MarketTests(unittest.TestCase):
    def setUp(self):
        self.row=dict(security_id_candidate="cusip:037833100",issuer="Fixture",source_reporter_id="series:S000000001",accession="fixture-1",ordinal=1,public_filing_date="2026-11-24",source_uri="https://example.invalid/source",portfolio_date="2026-09-30",quantity="10",value_usd="20")
        self.m=["fund","cusip:037833100","Fixture","series:S000000001","Fixture Fund","10.000","20.000","fixture-1",1,"2026-11-24","https://example.invalid/source","2026-09-30"]
    def test_exact_source_ordinal_economics(self):
        self.assertEqual(m.source_market_state(self.row,[self.m],"Fixture Fund"),("exact_source_ordinal_economic_and_literal_match",[]))
    def test_source_ordinal_conflict(self):
        q=list(self.m);q[5]="11"
        self.assertEqual(m.source_market_state(self.row,[q],"Fixture Fund"),("source_ordinal_economic_or_literal_conflict",["shares"]))
    def test_source_ordinal_absence_and_duplicate(self):
        self.assertEqual(m.source_market_state(self.row,[],"Fixture Fund")[0],"source_ordinal_not_in_incumbent_reporter_asset")
        self.assertEqual(m.source_market_state(self.row,[self.m,self.m],"Fixture Fund")[0],"held_duplicate_incumbent_source_ordinal")
    def test_exact_asset_pin_and_denominator(self):
        key=self.m[3]; name=m.bucket(key,"r")
        b=gzip.compress((json.dumps(self.m)+"\n").encode(),mtime=0)
        manifest={"report_period":"2026-09-30","tag":"fixture","assets":{name:{"bytes":len(b),"sha256":m.w.h(b),"rows":1}}}
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/name;p.write_bytes(b)
            rows,receipt=m.market_asset(p,manifest,"reporter",{key})
            self.assertEqual(rows,[self.m]);self.assertEqual(receipt["manifest_rows"],1)
            manifest["assets"][name]["rows"]=2
            with self.assertRaises(ValueError):m.market_asset(p,manifest,"reporter",{key})
            manifest["assets"][name]["rows"]=1;p.write_bytes(b+b"bad")
            with self.assertRaises(ValueError):m.market_asset(p,manifest,"reporter",{key})

if __name__=="__main__":unittest.main()
