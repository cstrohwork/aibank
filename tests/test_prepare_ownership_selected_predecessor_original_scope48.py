"""Synthetic regression cases only, never data acceptance evidence."""
import copy,sys,unittest,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_selected_predecessor_original_scope48 as m

def meta(period,accession,day,classes=None):
    return dict(portfolio_date=period,form="NPORT-P",reporter_id="series:S000000001",series_id="S000000001",registrant_id="cik:0000000001",accession=accession,accepted_at=day+"T09:00:00-04:00",public_filing_date=day,knowledge_date=day,series_share_class_ids=classes or ["C000000001"])
OLD=meta(m.JULY,"old","2026-09-28")
NEW=meta(m.OCT,"new","2026-12-29",["C000000001","C000000002"])
def row(meta,cusip="037833100",name="Apple Inc",ordinal=1):
    return dict(accession=meta["accession"],portfolio_date=meta["portfolio_date"],public_filing_date=meta["public_filing_date"],accepted_at=meta["accepted_at"],source_reporter_id=meta["reporter_id"],source_registrant_id=meta["registrant_id"],ordinal=ordinal,cusip_reported_literal=cusip,isin_reported="US0378331005",all_reported_isins=["US0378331005"],issuer=name,position_title="COMMON",issuer_lei=None,investment_country="US",reported_native_currency="USD",payoff_profile="Long",asset_category="EC",quantity_unit="NS",quantity="10",value_usd="100",source_identity_tuple_verified=True,source_economic_tuple_verified=True,source_cusip_occurrences_in_filing=1)

class TestPredecessor(unittest.TestCase):
    def test_common_literal_not_position_event(self):
        rs,cc=m.compare_pair(OLD,NEW,[row(OLD)],[row(NEW)])
        self.assertEqual(rs[0]["status"],"common_literal_review")
        for k in ("position_event","canonical_security_id","first_public_disclosure","latest_position_specific_update","effective_date","trade_date","quantity_delta","value_delta"):self.assertIsNone(rs[0][k])
        self.assertFalse(rs[0]["canonical_eligible"])
        self.assertEqual(cc["literal_classes_only_in_october"],["C000000002"])
        self.assertIsNone(cc["class_position_allocation"])
    def test_changed_name_isin_and_title_held(self):
        n=row(NEW,name="Another Inc");n["isin_reported"]="US9999999999";n["position_title"]="PREFERRED"
        out,_=m.compare_pair(OLD,NEW,[row(OLD)],[n])
        self.assertEqual(out[0]["status"],"common_literal_identity_or_scope_held")
        self.assertEqual(set(out[0]["source_attribute_changes"]),{"issuer","position_title","isin_reported"})
    def test_unmatched_are_not_new_removed(self):
        a,b=m.compare_pair(OLD,NEW,[row(OLD)],[row(NEW,"67066G104")])
        self.assertEqual({r["status"] for r in a},{"july_only_literal_observation","october_only_literal_observation"})
        self.assertTrue(all(r["position_event"] is None for r in a))
    def test_duplicate_literal(self):
        a,b=m.compare_pair(OLD,NEW,[row(OLD),row(OLD,ordinal=2)],[row(NEW)])
        self.assertEqual(a[0]["status"],"duplicate_literal_scope_held")
        self.assertEqual(len(a[0]["july"]),2)
    def test_not_full_filing_unique(self):
        a=row(OLD);a["source_cusip_occurrences_in_filing"]=2
        p,_=m.compare_pair(OLD,NEW,[a],[row(NEW)])
        self.assertIn("nonunique_literal_in_full_filing",p[0]["review_reasons"])
    def test_source_tuple_hold(self):
        a=row(OLD);a["source_identity_tuple_verified"]=False
        p,_=m.compare_pair(OLD,NEW,[a],[row(NEW)])
        self.assertEqual(p[0]["status"],"common_literal_identity_or_scope_held")
    def test_wrong_registration_form_period_or_clock(self):
        for key,v,reason in [("registrant_id","other","series_registrant_scope"),("form","NPORT-P/A","two_original_distinct_periods"),("portfolio_date",m.JULY,"two_original_distinct_periods"),("public_filing_date","2026-09-01","ordered_source_dates")]:
            mm=dict(NEW);mm[key]=v
            with self.assertRaisesRegex(ValueError,reason):m.compare_pair(OLD,mm,[row(OLD)],[row(NEW)])
    def test_row_scope_and_noneligible(self):
        a=row(OLD);a["source_reporter_id"]="wrong"
        with self.assertRaisesRegex(ValueError,"row_pair_scope"):m.compare_pair(OLD,NEW,[a],[row(NEW)])
        for key,value in [("asset_category","DBT"),("quantity_unit","PA"),("cusip_reported_literal","000000000"),("quantity","0"),("value_usd","-1")]:
            z=row(OLD);z[key]=value;self.assertFalse(m.eligible_literal(z))
    def test_acceptance_clocks(self):
        v=dict(OLD,accepted_at="2026-09-27T23:59:00-04:00")
        self.assertEqual(m.acceptance(v,{}),("source_acceptance_recovered_normalized_null","2026-09-27"))
        self.assertEqual(m.acceptance(v,{"accepted_at":"2026-09-28T03:59:00+00:00"})[0],"normalized_acceptance_already_exact")
        self.assertEqual(m.acceptance(v,{"accepted_at":"2026-09-28T03:59:01+00:00"})[0],"normalized_acceptance_conflict_held")
        with self.assertRaisesRegex(ValueError,"knowledge_cutoff"):m.acceptance(dict(v,knowledge_date="2026-09-27"),{})
    def test_immutable_path(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,"immutable_output_exists"):m.build(None,Path(d))
if __name__=="__main__":unittest.main()
