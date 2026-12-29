"""Regression fixtures separated from actual private source rows."""
import copy,gzip,json,os,sys,unittest
from pathlib import Path
from xml.etree import ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_current_september_cusip_literal_scope36 as p

class Repair(unittest.TestCase):
    def setUp(self):
        self.node=ET.fromstring(f'<infoTable xmlns="{p.role.TNS[1:-1]}"><nameOfIssuer>EXAMPLE</nameOfIssuer><titleOfClass>COM</titleOfClass><cusip>12345aB89</cusip><value>12</value><shrsOrPrnAmt><sshPrnamt>3</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt><investmentDiscretion>SOLE</investmentDiscretion></infoTable>')
        self.cache={"class":"COM","cusip":"12345AB89"}
        self.row=dict(accession="fixture",ordinal=1,**{"class":"COM"},cusip_reported="12345AB89",
            security_id_candidate="cusip:12345AB89",issuer="EXAMPLE",quantity="3",quantity_unit="SH",value_usd="12",
            investment_discretion="SOLE",other_managers=[],raw_source_ordinal_xml_sha256=p.role.sha(ET.tostring(self.node,encoding="utf-8")),
            normalized_ordinal_sha256=p.role.sha(p.role.stable(self.cache)),source_raw_tuple_validated=True,canonical_eligible=False)
        self.error=dict(raw_class="COM",normalized_class="COM",raw_cusip="12345aB89",normalized_cusip="12345AB89",
            raw_ordinal_xml_sha256=self.row["raw_source_ordinal_xml_sha256"],normalized_ordinal_sha256=self.row["normalized_ordinal_sha256"])
    def test_literal_is_not_identity(self):
        original=copy.deepcopy(self.cache)
        refs,fix=p.repair(self.node,self.row,self.cache,self.error)
        self.assertEqual(refs,[])
        self.assertEqual(fix["raw_cusip"],"12345aB89")
        self.assertEqual(self.row["cusip_reported"],"12345aB89")
        self.assertEqual(self.row["cusip_normalized_original"],"12345AB89")
        self.assertIsNone(self.row["security_id_candidate"])
        self.assertEqual(self.cache,original)
    def test_unpinned_case_rejected(self):
        with self.assertRaisesRegex(ValueError,"unexpected_case"):p.repair(self.node,self.row,self.cache,None)
    def test_wrong_fingerprint_rejected(self):
        self.error["raw_ordinal_xml_sha256"]="bad"
        with self.assertRaisesRegex(ValueError,"prior_error_fingerprint"):p.repair(self.node,self.row,self.cache,self.error)
    def test_different_quantity_rejected(self):
        self.row["quantity"]="4"
        with self.assertRaisesRegex(ValueError,"source_economic_tuple"):p.repair(self.node,self.row,self.cache,self.error)
    def test_identifier_change_rejected(self):
        self.row["cusip_reported"]="12345CB89";self.cache["cusip"]="12345CB89"
        with self.assertRaisesRegex(ValueError,"not_case_only"):p.repair(self.node,self.row,self.cache,self.error)
    def test_class_change_rejected(self):
        self.row["class"]="OTHER"
        with self.assertRaisesRegex(ValueError,"noncase_identity_drift"):p.repair(self.node,self.row,self.cache,self.error)
class Conservation(unittest.TestCase):
    def test_prior_receipt_tamper_rejected(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/"scope35-receipt.json").write_text("{}")
            with self.assertRaisesRegex(ValueError,"scope35_receipt_pin"):
                p.prior_conservation(Path(d))
    def test_prior_scope_reject_tamper(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/"prior-receipt.json").write_text("{}")
            with self.assertRaisesRegex(ValueError,"prior_receipt_pin"):
                p.rejections(Path(d))
class Actual(unittest.TestCase):
    @unittest.skipUnless(os.getenv("CS_SCOPE36_DIR"),"private actual output not provided")
    def test_scope(self):
        d=Path(os.environ["CS_SCOPE36_DIR"])
        r=json.loads((d/"receipt.json").read_text())
        rows=p.old.old.load_rows(d/"source_rows.jsonl.gz")
        self.assertEqual(len(rows),278);self.assertEqual(r["canonical_admitted"],0)
        self.assertEqual(r["remaining_clear_screen_whole_rejected_rows"],0)
        self.assertEqual(r["remaining_role_risk_whole_rejected_rows"],1582)
        self.assertEqual(r["cumulative_source_witness_rows"]+r["remaining_role_risk_whole_rejected_rows"],51328)
        a=p.old.old.load_rows(d/"issuer_pilot_diagnostic.jsonl.gz")
        b=p.old.old.load_rows(d/"reporter_pilot_diagnostic.jsonl.gz")
        self.assertEqual(a,b)
        self.assertEqual({x["ticker_diagnostic"] for x in a},{"NVDA","AAPL"})
        self.assertTrue(all(not x["canonical_eligible"] for x in a))
        self.assertEqual(sum(x["cusip_source_literal_repaired"] for x in rows),52)
        self.assertTrue(all(x["security_id_candidate"] is None and p.CASE_HOLD in x["admission_holds"] for x in rows if x["cusip_source_literal_repaired"]))
        self.assertTrue(all(not x["canonical_eligible"] and x["role_disposition"]=="clear_role_only" and p.HOLD in x["admission_holds"] and all(x[k] is None for k in ("first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")) for x in rows))
if __name__=="__main__":unittest.main()
