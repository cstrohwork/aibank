import copy, tempfile, unittest
from pathlib import Path
from xml.etree import ElementTree as ET
import prepare_ownership_retained_baron_internal_id_overlay as v

NS=v.NS
def node(ids='<other otherDesc="Internal Identifier" value="LOCAL9"/>'):
    return ET.fromstring(f'<invstOrSec xmlns="{NS[1:-1]}"><name>Example</name><lei>N/A</lei><title>Example Class A</title><cusip>000000000</cusip><identifiers>{ids}</identifiers><balance>12.5</balance><valUSD>24.0</valUSD></invstOrSec>')
def row(n):
    return {"accession":"0000000000-26-000001","ordinal":1,"portfolio_date":"2026-03-31","public_filing_date":"2026-05-20","accepted_at":"2026-05-20T12:00:00-04:00","reporter_id_candidate":"series:S000000001","raw_source_ordinal_xml_sha256":v.sha(ET.tostring(n,encoding="utf-8")),"quantity":"12.5","value_usd":"24.0","canonical_eligible":False,"cusip_reported":"000000000","isin_reported":None,"security_id_candidate":None,"issuer":"Example","position_title":"Example Class A","issuer_lei":"N/A","asset_category":"EC","quantity_unit":"NS","source_denomination_currency":"USD","holds":["unresolved_security_identifier"],"source_sha256":"0"*64,"normalized_ordinal_sha256":"1"*64,"normalized_git_blob":"2"*40,**{x:None for x in v.NULLS}}

class Identifier(unittest.TestCase):
    def test_exact_literal_preserves_hold_and_dates(self):
        n=node();r=row(n);e=v.evidence(r,n)
        self.assertEqual(e["source_local_identifier"]["literal"],"LOCAL9")
        self.assertEqual(e["source_local_identifier"]["registrant_cik"],v.CIK)
        self.assertEqual(e["existing_holds"],r["holds"]);self.assertIsNone(e["canonical_security_id"])
        self.assertIsNone(e["security_id_candidate"]);self.assertFalse(e["canonical_eligible"])
        self.assertTrue(all(e[k] is None for k in v.NULLS))
        self.assertEqual(e["source_row_sha256"],v.sha(v.enc(r)))
    def test_other_identifier_type_not_promoted(self):
        self.assertEqual(v.identifiers(node('<other otherDesc="Other" value="LOCAL9"/>')),[])
    def test_duplicate_internal_token(self):
        with self.assertRaisesRegex(ValueError,"ambiguous multiple"):v.identifiers(node('<other otherDesc="Internal Identifier" value="A"/><other otherDesc="Internal Identifier" value="B"/>'))
    def test_wrong_namespace(self):
        with self.assertRaisesRegex(ValueError,"namespace"):v.identifiers(node('<other xmlns="urn:bad" otherDesc="Internal Identifier" value="A"/>'))
    def test_nested_internal_token(self):
        with self.assertRaisesRegex(ValueError,"nested"):v.identifiers(node('<wrapper><other otherDesc="Internal Identifier" value="A"/></wrapper>'))
    def test_nested_container(self):
        n=node();ET.SubElement(n,NS+"wrapper").append(ET.Element(NS+"identifiers"))
        with self.assertRaisesRegex(ValueError,"nested identifier"):v.identifiers(n)
    def test_non_scalar_extra_attribute(self):
        with self.assertRaisesRegex(ValueError,"attribute scope"):v.identifiers(node('<other otherDesc="Internal Identifier" value="A" extra="yes"/>'))
    def test_whitespace_not_normalized(self):
        with self.assertRaisesRegex(ValueError,"token literal"):v.identifiers(node('<other otherDesc="Internal Identifier" value=" A "/>'))
    def test_false_master_promotion(self):
        n=node();r=row(n);r["security_id_candidate"]="cusip:LOCAL9"
        with self.assertRaisesRegex(ValueError,"unresolved held source basis"):v.evidence(r,n)
    def test_false_temporal_promotion(self):
        n=node();r=row(n);r["trade_date"]="2026-03-31"
        with self.assertRaisesRegex(ValueError,"unexpected prior"):v.evidence(r,n)
    def test_wrong_issuer_label(self):
        n=node();r=row(n);r["issuer"]="Other"
        with self.assertRaisesRegex(ValueError,"reported label"):v.evidence(r,n)
    def test_raw_count_tuple_mismatch(self):
        n=node();r=row(n);r["quantity"]="99"
        with self.assertRaisesRegex(ValueError,"arithmetic"):v.evidence(r,n)
    def test_wrong_raw_pin(self):
        n=node();r=row(n);r["raw_source_ordinal_xml_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"raw ordinal hash"):v.evidence(r,n)
    def test_group_repeated_and_conflicting_labels_are_review_only(self):
        n=node();a=v.evidence(row(n),n);b=copy.deepcopy(a);b["ordinal"]=2;b["reported_title"]="Different share class"
        g=v.groups([a,b],{})[0]
        self.assertTrue(g["same_series_portfolio_repeated"]);self.assertTrue(g["label_or_basis_conflict_review"])
        self.assertIsNone(g["cross_period_position_identity"]);self.assertFalse(g["canonical_eligible"])
    def test_group_namespace_collision_rejected(self):
        n=node();a=v.evidence(row(n),n);b=copy.deepcopy(a);b["registrant_id"]="cik:0000000001"
        with self.assertRaisesRegex(ValueError,"namespace collision"):v.groups([a,b],{})
    def test_existing_output_never_overwritten(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);out=p/"stage";out.mkdir();(out/"sentinel").write_text("immutable")
            with self.assertRaisesRegex(ValueError,"immutable output"):v.prepare(p,p,p,p,out)
            self.assertEqual((out/"sentinel").read_text(),"immutable")
if __name__=="__main__":unittest.main()
