"""Fixture-only negative tests and optional private actual receipt conservation."""
import copy,json,os,sys,unittest
from pathlib import Path
from xml.etree import ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_current_september_mixed_tuple_scope35 as p

class Literal(unittest.TestCase):
    def fixture(self,i=1,klass="COM ",unit="SH ",q="3",v="12"):
        node=ET.fromstring(f'<infoTable xmlns="{p.role.TNS[1:-1]}"><nameOfIssuer>EXAMPLE</nameOfIssuer><titleOfClass>{klass}</titleOfClass><cusip>12345AB89</cusip><value>{v}</value><shrsOrPrnAmt><sshPrnamt>{q}</sshPrnamt><sshPrnamtType>{unit}</sshPrnamtType></shrsOrPrnAmt><investmentDiscretion>SOLE</investmentDiscretion></infoTable>')
        cache={"class":"COM","cusip":"12345AB89","share_type":"SH","shares":"3","value_usd":12}
        row=dict(accession="fixture",ordinal=i,**{"class":"COM"},cusip_reported="12345AB89",
            security_id_candidate="cusip:12345AB89",issuer="EXAMPLE",quantity="3",quantity_unit="SH",value_usd="12",
            investment_discretion="SOLE",other_managers=[],raw_source_ordinal_xml_sha256=p.role.sha(ET.tostring(node,encoding="utf-8")),
            normalized_ordinal_sha256=p.role.sha(p.role.stable(cache)),source_raw_tuple_validated=True,canonical_eligible=False)
        e=dict(ordinal=i,raw_class=klass,normalized_class="COM",raw_cusip="12345AB89",normalized_cusip="12345AB89",
               raw_ordinal_xml_sha256=row["raw_source_ordinal_xml_sha256"],normalized_ordinal_sha256=row["normalized_ordinal_sha256"],
               reason="source_economic_tuple" if i in p.ECON else "source_security_class")
        return node,row,cache,e
    def test_two_exact_literals(self):
        n,r,c,e=self.fixture()
        old=copy.deepcopy(c)
        refs,fix=p.repair(n,r,c,e)
        self.assertEqual(refs,[])
        self.assertEqual((r["class"],r["quantity_unit"]),("COM ","SH "))
        self.assertEqual((r["class_normalized_original"],r["quantity_unit_normalized_original"]),("COM","SH"))
        self.assertEqual((r["quantity"],r["value_usd"]),("3","12"))
        self.assertTrue(fix["economic_amounts_equal"])
        self.assertEqual(c,old)
    def test_unit_only(self):
        n,r,c,e=self.fixture(9,"COM")
        _,f=p.repair(n,r,c,e)
        self.assertFalse(f["class_literal_repaired"])
        self.assertTrue(f["quantity_unit_literal_repaired"])
    def test_changed_quantity_cannot_be_waived(self):
        with self.assertRaisesRegex(ValueError,"economic_amount_mismatch"):
            p.repair(*self.fixture(q="4"))
    def test_changed_value_cannot_be_waived(self):
        with self.assertRaisesRegex(ValueError,"economic_amount_mismatch"):
            p.repair(*self.fixture(v="13"))
    def test_unit_change_cannot_be_waived(self):
        with self.assertRaisesRegex(ValueError,"not_exact_share_unit_padding"):
            p.repair(*self.fixture(unit="PRN "))
    def test_class_change_cannot_be_waived(self):
        with self.assertRaisesRegex(ValueError,"not_exact_class_padding"):
            p.repair(*self.fixture(klass="OTHER "))
    def test_pin_mismatch(self):
        n,r,c,e=self.fixture();e["normalized_ordinal_sha256"]="bad"
        with self.assertRaisesRegex(ValueError,"prior_error_fingerprint"):p.repair(n,r,c,e)
    def test_nonspace_padding_rejects(self):
        with self.assertRaisesRegex(ValueError,"not_exact_share_unit_padding"):
            p.repair(*self.fixture(unit="SH\t"))
class Actual(unittest.TestCase):
    @unittest.skipUnless(os.getenv("CS_SCOPE35_DIR"),"private exact output not provided")
    def test_actual_conservation(self):
        d=Path(os.environ["CS_SCOPE35_DIR"]);r=json.loads((d/"receipt.json").read_text())
        rr=p.old.old.load_rows(d/"source_rows.jsonl.gz")
        fx=p.old.old.load_rows(d/"exact_literal_repairs.jsonl.gz")
        self.assertEqual(len(rr),127);self.assertEqual(len(fx),127)
        self.assertEqual(sum(x["class_literal_repaired"] for x in fx),124)
        self.assertEqual(tuple(x["ordinal"] for x in fx if not x["class_literal_repaired"]),p.ECON)
        self.assertEqual(sum(p.Decimal(x["value_usd"]) for x in rr),p.Decimal("552023455"))
        self.assertEqual(r["canonical_admitted"],0)
        self.assertTrue(all(not x["canonical_eligible"] and x["role_disposition"]=="clear_role_only" and p.LITERAL_HOLD in x["admission_holds"] and x["quantity_unit"]=="SH " and x["quantity_unit_normalized_original"]=="SH" and all(x[k] is None for k in ("first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")) for x in rr))
if __name__=="__main__":unittest.main()
