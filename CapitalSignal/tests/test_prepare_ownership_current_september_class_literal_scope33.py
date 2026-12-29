"""Scope33 regression fixture; no synthetic record is included in actual handoff."""
import copy
import json
import gzip
import os
import sys
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_current_september_class_literal_scope33 as p

class Repair(unittest.TestCase):
    def setUp(self):
        x=p.role.TNS[1:-1]
        self.node=ET.fromstring(f'<infoTable xmlns="{x}"><nameOfIssuer>EXAMPLE</nameOfIssuer><titleOfClass> CL A </titleOfClass><cusip>123456789</cusip><value>12</value><shrsOrPrnAmt><sshPrnamt>3</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt><investmentDiscretion>SOLE</investmentDiscretion></infoTable>')
        self.cache={"class":"CL A"}
        self.row=dict(accession="fixture",ordinal=1,class_ignored=None,**{"class":"CL A"},cusip_reported="123456789",issuer="EXAMPLE",
                      quantity="3",quantity_unit="SH",value_usd="12",investment_discretion="SOLE",other_managers=[],
                      raw_source_ordinal_xml_sha256=p.role.sha(ET.tostring(self.node,encoding="utf-8")),
                      normalized_ordinal_sha256=p.role.sha(p.role.stable(self.cache)),source_raw_tuple_validated=True,canonical_eligible=False)
        self.error=dict(raw_class=" CL A ",normalized_class="CL A",raw_cusip="123456789",normalized_cusip="123456789",
                        raw_ordinal_xml_sha256=self.row["raw_source_ordinal_xml_sha256"],normalized_ordinal_sha256=self.row["normalized_ordinal_sha256"])
    def test_repair_exact_literal_only(self):
        original=copy.deepcopy(self.cache)
        refs,fix=p.repair_literal(self.node,self.row,self.cache,self.error)
        self.assertEqual(refs,[]);self.assertEqual(fix["raw_class"]," CL A ")
        self.assertEqual(self.row["class"]," CL A ");self.assertEqual(self.row["class_normalized_original"],"CL A")
        self.assertEqual(self.cache,original)
    def test_unspecified_trim_rejected(self):
        with self.assertRaisesRegex(ValueError,"unexpected_class_difference"):p.repair_literal(self.node,self.row,self.cache,None)
    def test_fingerprint_rejected(self):
        self.error["raw_ordinal_xml_sha256"]="bad"
        with self.assertRaisesRegex(ValueError,"prior_error_fingerprint"):p.repair_literal(self.node,self.row,self.cache,self.error)
    def test_nonclass_value_defect_rejected(self):
        self.row["value_usd"]="13"
        with self.assertRaisesRegex(ValueError,"source_economic_tuple"):p.repair_literal(self.node,self.row,self.cache,self.error)
    def test_different_identifier_rejected(self):
        self.row["cusip_reported"]="987654321"
        with self.assertRaisesRegex(ValueError,"source_cusip_drift"):p.repair_literal(self.node,self.row,self.cache,self.error)

class ActualOutput(unittest.TestCase):
    @unittest.skipUnless(os.getenv("CS_SCOPE33_DIR"),"actual private handoff directory not supplied")
    def test_conservation_and_holds(self):
        d=Path(os.environ["CS_SCOPE33_DIR"]);r=json.loads((d/"receipt.json").read_text())
        rows=[json.loads(x) for x in gzip.decompress((d/"source_rows.jsonl.gz").read_bytes()).splitlines()]
        fixes=[json.loads(x) for x in gzip.decompress((d/"exact_class_repairs.jsonl.gz").read_bytes()).splitlines()]
        self.assertEqual(len(rows),6115);self.assertEqual(len(fixes),7)
        self.assertEqual(sum(x["class_source_literal_repaired"] for x in rows),7)
        self.assertEqual(r["canonical_admitted"],0)
        self.assertTrue(all(not x["canonical_eligible"] and x["role_disposition"]!="clear_role_only" and all(x[k] is None for k in ("first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")) for x in rows))

if __name__=="__main__":unittest.main()
