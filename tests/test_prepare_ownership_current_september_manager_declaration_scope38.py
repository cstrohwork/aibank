"""Exact declaration references, alternative identity literals, no attribution."""
import json,os,sys,unittest
from pathlib import Path
from xml.etree import ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_current_september_manager_declaration_scope38 as p

class DeclarationEvidence(unittest.TestCase):
    def node(self,ref=None):
        return ET.fromstring(f'<infoTable xmlns="{p.TNS[1:-1]}">'+(f'<otherManager>{ref}</otherManager>' if ref is not None else "")+'</infoTable>')
    def test_exact_leading_zero_no_attribution(self):
        a=p.reference(self.node("01"),{"01":{"cik":"0000000001"}})
        self.assertEqual(a,(["01"],["01"],"exact_lexical_declaration_reference_role_held"))
    def test_alias_not_exact(self):
        self.assertEqual(p.reference(self.node("01"),{"1":{}})[2],"decimal_alias_only_no_lexical_match_role_held")
    def test_absent_reference_remains_filing_held(self):
        self.assertEqual(p.reference(self.node(),{"1":{}})[2],"no_row_reference_observed_filing_role_held")
    def test_undeclared_not_matched(self):
        self.assertEqual(p.reference(self.node("2"),{"1":{}})[2],"undeclared_reference_role_held")
    def test_duplicate_decimal_alias_or_zero_rejected(self):
        for r in ("1,01","0","00","1,1"):
            with self.assertRaises(ValueError):p.reference(self.node(r),{"1":{}})
    def test_nested_and_literal_malformed_rejected(self):
        for r in ("NONE","N/A"," ","<nested>1</nested>"):
            with self.assertRaises(ValueError):p.reference(self.node(r),{"1":{}})
    def test_optional_cik_not_manufactured(self):
        node=ET.fromstring(f'<otherManager xmlns="{p.NS[1:-1]}"><crdNumber>1234</crdNumber><secFileNumber>801-1</secFileNumber><name>Fixture</name></otherManager>')
        self.assertEqual(p.literal_manager(node),{"crdNumber":"1234","secFileNumber":"801-1","name":"Fixture"})
        self.assertNotIn("cik",p.literal_manager(node))
    def test_duplicate_or_malformed_cik_not_accepted(self):
        for content in ('<name>A</name><name>B</name>','<name>A</name><cik>123</cik>','<name>A</name><hidden>1</hidden>'):
            with self.assertRaises(ValueError):p.literal_manager(ET.fromstring(f'<otherManager xmlns="{p.NS[1:-1]}">{content}</otherManager>'))
    def test_self_and_cross_role_conflicts_retained(self):
        ns=p.NS[1:-1]
        xml=f'<edgarSubmission xmlns="{ns}"><coverPage><otherManagersInfo><otherManager><cik>0000000001</cik><name>External</name></otherManager></otherManagersInfo></coverPage><summaryPage><otherManagers2Info><otherManager2><sequenceNumber>01</sequenceNumber><otherManager><cik>0000000001</cik><name>Included</name></otherManager></otherManager2></otherManagers2Info></summaryPage></edgarSubmission>'
        root=ET.fromstring(xml)
        d,e,f=p.declarations(root,root[0],root[1],"0000000001",p.role.PARTIAL,1)
        self.assertEqual(d["01"]["name"],"Included")
        self.assertEqual(e[0]["name"],"External")
        self.assertEqual(f["included_self_cik"],1)
        self.assertEqual(f["included_external_cik_overlap"],["0000000001"])
        self.assertEqual(f["leading_zero_sequences"],["01"])
    def test_case_literal_separate_and_pinned(self):
        pin=("raw","cache")
        self.assertTrue(p.case_literal("12345aB89","12345AB89",pin,pin))
        self.assertFalse(p.case_literal("12345AB89","12345AB89",None,pin))
        for args in (("12345aB89","12345AB89",None,pin),("12345aB89","12345AB89",pin,("other","cache")),("12345aB89","12345CB89",pin,pin),("12345AB89","12345AB89",pin,pin)):
            with self.assertRaises(ValueError):p.case_literal(*args)
    def test_economic_fixture_no_identity(self):
        n=ET.fromstring(f'<infoTable xmlns="{p.TNS[1:-1]}"><nameOfIssuer>EXAMPLE</nameOfIssuer><titleOfClass>COM</titleOfClass><cusip>123456789</cusip><value>12</value><shrsOrPrnAmt><sshPrnamt>3</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt><investmentDiscretion>SOLE</investmentDiscretion><otherManager>01</otherManager><votingAuthority><Sole>3</Sole><Shared>0</Shared><None>0</None></votingAuthority></infoTable>')
        c=dict(issuer="EXAMPLE",cusip="123456789",**{"class":"COM"},share_type="SH",put_call="",shares=3,value_usd=12,value_thousands=12)
        row=p.economic(n,c,{"01":{"name":"Fixture"}});self.assertFalse(row["canonical_eligible"]);self.assertFalse(row["source_role_attribution_verified"]);self.assertIsNone(row["security_id_candidate"])
        with self.assertRaises(ValueError):p.economic(n,c|{"shares":4},{"01":{}})
class Actual(unittest.TestCase):
    @unittest.skipUnless(os.getenv("CS_SCOPE38_DIR"),"private actual output not supplied")
    def test_exact_actual_conservation(self):
        d=Path(os.environ["CS_SCOPE38_DIR"]);r=json.loads((d/"receipt.json").read_bytes())
        rows=p.prev.prev.old.old.load_rows(d/"source_economic_witnesses.jsonl.gz")
        filings=p.prev.prev.old.old.load_rows(d/"filing_declaration_witnesses.jsonl.gz")
        held=p.prev.prev.old.old.load_rows(d/"remaining_source_rejections.jsonl.gz")
        self.assertEqual(len(rows)+sum(x["reported_rows"] for x in held),1446)
        self.assertEqual(len(filings)+len(held),8)
        self.assertEqual(r["cumulative_economic_source_witness_rows"]+r["remaining_role_risk_whole_source_rejected_rows"],51328)
        self.assertEqual(r["prior_strict_role_witness_rows"]+r["remaining_strict_role_rejected_rows"],51328)
        self.assertEqual(r["canonical_admitted"],0)
        self.assertEqual(r["role_attributed_rows"],0)
        self.assertEqual(r["cusip_case_literal_witness_rows"],sum(x["cusip_literal_case_only_drift"] for x in rows))
        self.assertTrue(all(x["cusip_reported"].upper()==x["cusip_normalized_original"] and x["cusip_reported"]!=x["cusip_normalized_original"] for x in rows if x["cusip_literal_case_only_drift"]))
        self.assertTrue(all(not x["canonical_eligible"] and x["role_disposition"]==p.HOLD and not x["source_role_attribution_verified"] and all(x[k] is None for k in ("security_id_candidate","reporter_id_candidate","first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")) for x in rows))
        self.assertTrue(all(x["portfolio_date"]=="2026-09-30" and x["public_filing_date"] and x["accepted_at"] and x["knowledge_date"] for x in rows))
        q=p.prev.prev.old.old.load_rows
        order=lambda x:sorted(x,key=lambda z:(z["accession"],z["ordinal"]))
        self.assertEqual(order(q(d/"issuer_pilot_diagnostic.jsonl.gz")),order(q(d/"reporter_pilot_diagnostic.jsonl.gz")))
if __name__=="__main__":unittest.main()
