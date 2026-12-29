import copy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_current_october_source_comparator_scope41 as m

C="037833100"; D="78409V104"
def prior(c=C,**kw):
    return {"cusip":c,"issuer":"old text","isin":"","asset_category":"EC","balance_units":"NS","currency_code":"USD","balance":"10","reported_value_usd":100,**kw}
def current(c=C,**kw):
    return {"accession":"new","ordinal":1,"source_reporter_id":"series:X","cusip_reported_literal":c,"issuer":"new text","position_title":"title","isin_reported":None,"quantity":"12","value_usd":"150","portfolio_date":"2026-10-31","accepted_at":"2026-12-28T10:00:00-05:00","public_filing_date":"2026-12-28","source_ordinal_xml_sha256":"test",**kw}
META={"accession":"old","current_accession":"new","report_date":"2026-07-31","filing_date":"2026-09-28"}

class LiteralComparator(unittest.TestCase):
    def comp(self,p,now=None,all_literals=None,absence=True):
        now=now or [current()]
        return m.literal_comparison(now,p,META,all_literals if all_literals is not None else {r["cusip_reported_literal"] for r in now},absence)
    def test_compatible_literal_and_alias(self):
        c,_=self.comp([prior()]);r=c[0]
        self.assertEqual(r["comparison_state"],"literal_compatible_cache_comparison")
        self.assertEqual((r["quantity_difference"],r["value_usd_difference"]),("2","50"))
        self.assertEqual(r["alias_observation"],"different_issuer_text_not_identity_resolution")
        for k in ("position_event","effective_date","trade_date","first_public_disclosure","latest_position_specific_update","prior_accepted_at"):self.assertIsNone(r[k])
        self.assertFalse(r["canonical_eligible"]);self.assertFalse(r["prior_raw_verified"])
    def test_prior_duplicate_held(self):
        c,_=self.comp([prior(),prior()]);self.assertEqual(c[0]["comparison_state"],"held_duplicate_prior_literal");self.assertIsNone(c[0]["quantity_difference"])
    def test_prior_currency_and_sign_holds(self):
        for record,why in ((prior(currency_code="EUR"),"prior_incompatible_cache_class_units_currency"),(prior(balance="-1"),"prior_nonpositive_or_missing_economics"),(prior(reported_value_usd="NaN"),"prior_invalid_numeric")):
            r,_=self.comp([record]);self.assertEqual(r[0]["comparison_state"],why);self.assertIsNone(r[0]["value_usd_difference"])
    def test_prior_literal_absent_is_not_new(self):
        c,p=self.comp([prior(D)]);self.assertEqual(c[0]["comparison_state"],"literal_not_present_in_prior_selected_cache");self.assertEqual(p[0]["comparison_state"],"prior_selected_literal_not_observed_in_current_direct_rows");self.assertIsNone(p[0]["position_event"])
    def test_prior_only_uses_all_current_raw_not_candidates(self):
        _,p=self.comp([prior(D)],all_literals={C,D});self.assertEqual(p,[])
        _,p=self.comp([prior(D)],absence=False);self.assertEqual(p,[])
    def test_bad_isin_hold(self):
        c,_=self.comp([prior(isin="CA0378331001")]);self.assertEqual(c[0]["comparison_state"],"prior_cache_ISIN_conflict")
    def test_sentinel_rejected(self):
        self.assertEqual(m.prior_hold(prior("000000000")),"prior_invalid_literal")
    def test_prior_exact_immutable(self):
        # Tamper fixture: exact prior comparator must reject a changed selected index before reading files.
        q={"series_id":"X","portfolio_date":"2026-10-31","accession":"new"}
        a={"series_id":"X","file":"x.json","accession":"old"}
        b=copy.deepcopy(a);b["file"]="wrong.json"
        with self.assertRaisesRegex(ValueError,"prior_selected_index_record_mismatch"):
            m.exact_prior(q,{"source_lineage_screen_pass":True},{},{"current":[a],"incumbent":[b]},Path("."),{})
if __name__=="__main__":unittest.main()
