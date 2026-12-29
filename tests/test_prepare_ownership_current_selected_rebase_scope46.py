"""Nonproduction ledger regression cases, never counted as actual source evidence."""
import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_current_selected_rebase_scope46 as m
def row(**kwargs):
    r=dict(accession="a",ordinal=1,issuer="Issuer A",cusip_reported_literal="67066G104",isin_reported="US67066G1040",source_reporter_id="series:S",source_ordinal_xml_sha256="0"*64,value_usd="510",quantity="5",investment_country="US",asset_category="EC",quantity_unit="NS",preliminary_US_equity_source_review_candidate=False,primary_source_screen_hold="US_CUSIP_ISIN_conflict");r.update(kwargs);return r
def market(state="exact_source_ordinal_economic_and_literal_match"):
    return dict(market_state=state,incumbent_market_row_fingerprints=["1"*64])
def recip(state):return dict(reciprocal_state=state)
class Tests(unittest.TestCase):
    def test_reporter_only_never_reciprocal(self):
        r=row(preliminary_US_equity_source_review_candidate=True)
        self.assertEqual(m.classify(r,market(),None,True),"strict_existing_reporter_only_reciprocal_not_checked")
        self.assertEqual(m.classify(r,market("source_ordinal_not_in_incumbent_reporter_asset"),None,True),"strict_reporter_absent_security_reciprocal_not_checked")
        self.assertEqual(m.classify(r,market("source_ordinal_economic_or_literal_conflict"),None,True),"strict_reporter_conflict_security_reciprocal_not_checked")
    def test_exact_pilot_reciprocal_existing_and_absent(self):
        r=row(preliminary_US_equity_source_review_candidate=True)
        self.assertEqual(m.classify(r,market(),recip("exact_reciprocal_existing_incumbent_market_row"),True),"legacy_selected_cache_stale_existing_market_duplicate")
        self.assertEqual(m.classify(r,market("source_ordinal_not_in_incumbent_reporter_asset"),recip("source_ordinal_absent_in_both_exact_literal_assets"),True),"strict_source_candidate_absent_both_market_assets_needs_canonical_review")
    def test_reciprocal_conflict_held(self):
        self.assertEqual(m.classify(row(preliminary_US_equity_source_review_candidate=True),market(),recip("reciprocal_ordinal_or_literal_conflict"),True),"market_source_or_reciprocal_conflict_held")
    def test_prior_comparator_required(self):
        self.assertEqual(m.classify(row(preliminary_US_equity_source_review_candidate=True),market(),None,False),"prior_selection_comparator_held")
    def test_source_hold_cannot_promote(self):
        self.assertEqual(m.classify(row(),market(),recip("exact_reciprocal_existing_incumbent_market_row"),True),"source_scope_held")
    def test_non_us_isin_preserves_hold_embedded(self):
        r=row(cusip_reported_literal="94106B101",isin_reported="CA94106B1013")
        z=m.identity_review([r],{("a",1):market()})[0]
        self.assertEqual(z["diagnostic_status"],"valid_non_US_ISIN_with_US_investment_country_literal_match")
        self.assertTrue(z["valid_isin_checksum"])
        self.assertFalse(z["canonical_eligible"])
        self.assertEqual(z["original_hold_reason"],"US_CUSIP_ISIN_conflict")
        self.assertIsNone(z["trade_date"])
    def test_non_us_isin_not_remapped(self):
        r=row(cusip_reported_literal="G6700G107",isin_reported="IE00BDVJJQ56")
        z=m.identity_review([r],{("a",1):market()})[0]
        self.assertEqual(z["diagnostic_status"],"valid_non_US_ISIN_with_US_investment_country_literal_differs")
        self.assertFalse(z["isin_nsin_literal_equals_cusip"])
        self.assertEqual(z["cusip_literal"],r["cusip_reported_literal"])
    def test_invalid_isin_and_nonidentity_hold(self):
        r=row(isin_reported="US67066G1041");z=m.identity_review([r],{("a",1):market()})[0]
        self.assertEqual(z["diagnostic_status"],"invalid_or_missing_ISIN")
        self.assertEqual(m.identity_review([row(primary_source_screen_hold="outside_US_EC_NS")],{}),[])
    def test_distinct_labels_literal_group_never_admit(self):
        rr=[row(),row(ordinal=2,issuer="Issuer B")]
        z=m.literal_conflicts(rr)[0]
        self.assertEqual(z["ordinals"],[1,2]);self.assertFalse(z["canonical_eligible"])
        self.assertEqual(m.literal_conflicts([row(),row(ordinal=2)]),[])
    def test_conflicting_group_cannot_be_clear(self):
        with self.assertRaisesRegex(ValueError,"contradictory_literal_not_held"):
            m.literal_conflicts([row(),row(ordinal=2,issuer="Issuer B",preliminary_US_equity_source_review_candidate=True)])
if __name__=="__main__":unittest.main()
