import unittest
from xml.etree import ElementTree as ET
from prepare_ownership_raw_alt_identifier_holds import direct_ids,cins_valid,disposition,collision_groups
def node(xml): return ET.fromstring(xml)
BASE={"holds":["unresolved_security_identifier"],"quantity_unit":"NS","payoff_profile":"Long","reporter_id_candidate":"series:S000000001","quantity":"5"}
class AltIdentifierTests(unittest.TestCase):
    def test_valid_cins_distinct_namespace(self):
        # Check digit hand-calculated from A1234567 (sum 27, check 3).
        values=[f"A1234567{i}" for i in range(10)]
        valid=[v for v in values if cins_valid(v)]
        self.assertEqual(valid,["A12345673"])
        v=valid[0]
        ids=direct_ids(node(f'<inv><identifiers><other otherDesc="CINS" value="{v}"/></identifiers></inv>'))
        self.assertEqual(ids[0]["status"],"valid_reported_cins")
        self.assertEqual(disposition(ids,BASE,"EC"),("cins_source_evidence_candidate_only",v))
        self.assertEqual(disposition(ids,BASE,"LON"),("original_hold_retained",None))
        self.assertFalse(cins_valid("012345678"))
    def test_nested_derivative_identifier_not_promoted(self):
        ids=direct_ids(node('<inv><derivative><identifiers><other otherDesc="CINS" value="A12345671"/></identifiers></derivative></inv>'))
        self.assertEqual(ids,[])
        self.assertEqual(disposition(ids,BASE,"EC"),("original_hold_retained",None))
    def test_internal_and_inhouse_sedol_labels_are_not_standard(self):
        for label in ["Internal Identifier","Inhouse Sedol","LoanX ID","Trade Identifier","ISO Currency code","Bloomberg Identifier"]:
            ids=direct_ids(node(f'<inv><identifiers><other otherDesc="{label}" value="A12345671"/></identifiers></inv>'))
            self.assertEqual(ids[0]["status"],"source_specific_namespace_unresolved")
            self.assertEqual(disposition(ids,BASE,"EC"),("original_hold_retained",None))
    def test_ticker_without_venue_remains_held(self):
        ids=direct_ids(node('<inv><identifiers><ticker value="ABC"/></identifiers></inv>'))
        self.assertEqual(ids[0]["status"],"local_ticker_unresolved")
    def test_attribute_text_conflict(self):
        ids=direct_ids(node('<inv><identifiers><other otherDesc="CINS" value="A12345671">different</other></identifiers></inv>'))
        self.assertEqual(ids[0]["status"],"attribute_text_conflict")
        self.assertEqual(disposition(ids,BASE,"EC"),("original_hold_retained",None))
    def test_unrelated_holds_and_duplicate_literal_fail_closed(self):
        valid=next(v for v in [f"A1234567{i}" for i in range(10)] if cins_valid(v))
        ids=direct_ids(node(f'<inv><identifiers><other otherDesc="CINS" value="{valid}"/></identifiers></inv>'))
        self.assertEqual(disposition(ids,{**BASE,"holds":BASE["holds"]+["invalid_source_isin"]},"EC"),("original_hold_retained",None))
        self.assertEqual(disposition(ids+ids,BASE,"EC"),("original_hold_retained",None))
        self.assertEqual(disposition(ids,{**BASE,"payoff_profile":"Short"},"EC"),("original_hold_retained",None))
        self.assertEqual(disposition(ids,{**BASE,"quantity":"0"},"EC"),("original_hold_retained",None))
    def test_literal_collision_not_canonical_equivalence(self):
        ids=direct_ids(node('<inv><identifiers><other otherDesc="Internal Identifier" value="same"/></identifiers></inv>'))
        r={"accession":"A","ordinal":1,"registrant_id":"R1","reporter_id_candidate":"S1","asset_category":"EC","source_sha256":"a","native_id_evidence":ids}
        q={**r,"accession":"B","registrant_id":"R2","reporter_id_candidate":"S2","asset_category":"LON"}
        result,counts=collision_groups([r,q])
        self.assertEqual(counts["cross_registrant_literal"],1)
        self.assertEqual(counts["cross_asset_category_literal"],1)
        self.assertIsNone(result[0]["canonical_equivalence"])
        self.assertEqual(result[0]["disposition"],"hold_no_literal_only_dedup")
if __name__=="__main__":unittest.main()
