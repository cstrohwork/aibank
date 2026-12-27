import sys, unittest, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_retained_ultra_four_date as p

def fixture():
    census={};fil={};rows={}
    for i in range(12):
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

class PrimaryNamespace(unittest.TestCase):
    def xml(self,header_series="S000019110",gen_series="S000019110",extra="",root_ns="http://www.sec.gov/edgar/nport"):
        from xml.etree import ElementTree as E
        return E.fromstring(f'<edgarSubmission xmlns="{root_ns}"><headerData><submissionType>NPORT-P</submissionType><filerInfo><seriesClassInfo><seriesId>{header_series}</seriesId></seriesClassInfo></filerInfo></headerData><formData><genInfo><regCik>0000732697</regCik><repPdDate>2025-12-31</repPdDate><seriesId>{gen_series}</seriesId></genInfo><invstOrSecs><invstOrSec/></invstOrSecs>{extra}</formData></edgarSubmission>')
    def check(self,root):return p.strict_ultra_structure(root,"0001410368-26-010558","2025-12-31","S000019110")
    def test_exact_two_agreeing_series_paths(self):self.assertEqual(len(self.check(self.xml())),1)
    def test_conflicting_series_header(self):
        with self.assertRaisesRegex(ValueError,"nport_scalar_seriesId"):self.check(self.xml(header_series="S000019111"))
    def test_conflicting_series_geninfo(self):
        with self.assertRaisesRegex(ValueError,"nport_scalar_seriesId"):self.check(self.xml(gen_series="S000019111"))
    def test_third_series_held(self):
        with self.assertRaisesRegex(ValueError,"nport_descendant_seriesId"):self.check(self.xml(extra="<seriesId>S000019110</seriesId>"))
    def test_wrong_namespace(self):
        with self.assertRaisesRegex(ValueError,"nport_root_namespace"):self.check(self.xml(root_ns="https://example.invalid"))
    def test_nested_position_rejected(self):
        with self.assertRaisesRegex(ValueError,"nport_position_scope"):self.check(self.xml(extra="<extra><invstOrSec/></extra>"))
    def test_conflicting_xml_accession(self):
        with self.assertRaisesRegex(ValueError,"nport_xml_accession_conflict"):self.check(self.xml(extra="<accessionNumber>0001410368-26-999999</accessionNumber>"))
if __name__=="__main__":unittest.main()
