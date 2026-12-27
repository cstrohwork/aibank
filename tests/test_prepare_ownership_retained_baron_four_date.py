import sys, unittest, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_retained_baron_four_date as p

def fixture():
    census={};fil={};rows={}
    for i in range(7):
        series=f"series:S{i:09d}"
        for n,d in enumerate(p.DATES):
            a=f"{i}-{n}";census[a]={"reporter_id_candidate":series,"portfolio_date":d}
            fil[a]={"whole_filing_holds":[]};rows[a]=[]
    return census,fil,rows

def row(a="0-0",identifier="cusip:037833100",ordinal=1,unit="NS",holds=None):
    return {"accession":a,"ordinal":ordinal,"security_id_candidate":identifier,"asset_category":"EC","quantity_unit":unit,"payoff_profile":"Long","source_denomination_currency":"USD","quantity":"1","value_usd":"2","holds":holds or [],"source_sha256":"source","raw_source_ordinal_xml_sha256":"raw","normalized_ordinal_sha256":"normal"}

class FundPresence(unittest.TestCase):
    def test_four_dates_and_not_trade(self):
        c,f,r=fixture();r["0-0"]=[row()]
        x=p.presence(c,f,r)[0]
        self.assertEqual(len(x["dates"]),4)
        self.assertEqual([d["disposition"] for d in x["dates"]],["reported_literal_present"]+["not_observed_in_this_retained_original"]*3)
        self.assertFalse(x["canonical_eligible"]);self.assertIsNone(x["economic_or_trade_inference"])
    def test_rejected_original_is_not_absence(self):
        c,f,r=fixture();r["0-0"]=[row()];del f["0-1"];del r["0-1"]
        self.assertEqual(p.presence(c,f,r)[0]["dates"][1]["disposition"],"source_original_held_or_rejected")
    def test_unresolved_original_is_not_absence(self):
        c,f,r=fixture();r["0-0"]=[row()];r["0-1"]=[row("0-1",None)]
        self.assertEqual(p.presence(c,f,r)[0]["dates"][1]["disposition"],"not_observed_identity_or_scope_incomplete")
    def test_whole_filing_hold_is_not_absence(self):
        c,f,r=fixture();r["0-0"]=[row()];f["0-1"]["whole_filing_holds"]=["conflict"]
        self.assertEqual(p.presence(c,f,r)[0]["dates"][1]["disposition"],"not_observed_identity_or_scope_incomplete")
    def test_repeated_observations_not_added(self):
        c,f,r=fixture();r["0-0"]=[row(),row(ordinal=2)]
        x=p.presence(c,f,r)[0]["dates"][0];self.assertEqual(x["disposition"],"reported_literal_present_held");self.assertEqual(len(x["observations"]),2)
    def test_held_observation_remains_held(self):
        c,f,r=fixture();r["0-0"]=[row(holds=["hold"])]
        self.assertEqual(p.presence(c,f,r)[0]["dates"][0]["disposition"],"reported_literal_present_held")
    def test_distinct_identifier_namespaces(self):
        c,f,r=fixture();r["0-0"]=[row(),row(identifier="isin:US0378331005",ordinal=2)]
        self.assertEqual(len(p.presence(c,f,r)),2)
    def test_distinct_units(self):
        c,f,r=fixture();r["0-0"]=[row(),row(ordinal=2,unit="PA")]
        self.assertEqual(len(p.presence(c,f,r)),2)
    def test_distinct_series_do_not_join(self):
        c,f,r=fixture();r["0-0"]=[row()];r["1-0"]=[row("1-0")]
        self.assertEqual(len(p.presence(c,f,r)),2)
    def test_duplicate_same_series_period_fails(self):
        c,f,r=fixture();c["extra"]=c["0-0"].copy()
        with self.assertRaisesRegex(ValueError,"competing_series_period"):p.presence(c,f,r)
    def test_missing_date_fails(self):
        c,f,r=fixture();del c["0-0"]
        with self.assertRaisesRegex(ValueError,"series_four_date_scope"):p.presence(c,f,r)
    def test_immutable_output(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaisesRegex(ValueError,"immutable_output_exists"):p.prepare(Path("unused"),Path("unused"),Path(t))
    def test_manifest_pin_required(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t)/"manifest.json").write_text("{}")
            with self.assertRaisesRegex(ValueError,"prior_manifest_pin"):p.verify_prior(Path(t))
if __name__=="__main__":unittest.main()
