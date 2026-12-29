"""Regression fixtures for economic evidence with explicitly unresolved roles."""
import os,sys,unittest,json
from pathlib import Path
from xml.etree import ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_current_september_manager_literal_scope37 as p

class LiteralGate(unittest.TestCase):
    def setUp(self):
        self.node=ET.fromstring(f'<infoTable xmlns="{p.TNS[1:-1]}"><nameOfIssuer>EXAMPLE</nameOfIssuer><titleOfClass>COM</titleOfClass><cusip>123456789</cusip><value>12</value><shrsOrPrnAmt><sshPrnamt>3</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt><investmentDiscretion>SOLE</investmentDiscretion><otherManager>N/A</otherManager><votingAuthority><Sole>3</Sole><Shared>0</Shared><None>0</None></votingAuthority></infoTable>')
        self.cache=dict(issuer="EXAMPLE",cusip="123456789",**{"class":"COM"},share_type="SH",put_call="",shares=3,value_usd=12,value_thousands=12)
    def test_exact_economic_only_hold(self):
        for literal in ("N/A","NONE"," "):
            self.node.find(p.TNS+"otherManager").text=literal
            r=p.economic(self.node,self.cache,literal)
            self.assertEqual(r["raw_manager_literals"],[literal])
            self.assertEqual(r["role_disposition"],p.HOLD)
            self.assertIsNone(r["security_id_candidate"])
            self.assertFalse(r["canonical_eligible"])
            self.assertFalse(r["source_role_attribution_verified"])
            self.assertEqual(r["voting_authority_reported"],{"Sole":"3","Shared":"0","None":"0"})
    def test_absent_not_literal(self):
        self.node.remove(self.node.find(p.TNS+"otherManager"))
        with self.assertRaises(ValueError):p.economic(self.node,self.cache,"N/A")
    def test_numeric_not_literal(self):
        self.node.find(p.TNS+"otherManager").text="1"
        with self.assertRaises(ValueError):p.economic(self.node,self.cache,"N/A")
    def test_duplicate_literal(self):
        ET.SubElement(self.node,p.TNS+"otherManager").text="N/A"
        with self.assertRaises(ValueError):p.economic(self.node,self.cache,"N/A")
    def test_nested_literal(self):
        n=self.node.find(p.TNS+"otherManager");ET.SubElement(n,p.TNS+"nested").text="N/A"
        with self.assertRaises(ValueError):p.economic(self.node,self.cache,"N/A")
    def test_cache_schema_drift(self):
        self.cache["otherManager"]="N/A"
        with self.assertRaisesRegex(ValueError,"normalized_economic_only_schema"):p.economic(self.node,self.cache,"N/A")
    def test_economic_mismatch(self):
        for key,val in (("issuer","OTHER"),("cusip","123456788"),("class","PFD"),("share_type","PRN"),("shares",4),("value_usd",13),("value_thousands",13),("put_call","PUT")):
            with self.subTest(key=key),self.assertRaises(ValueError):p.economic(self.node,self.cache|{key:val},"N/A")
    def test_negative_or_nonfinite(self):
        for val in (-1,"NaN","Infinity"):
            with self.assertRaises(ValueError):p.economic(self.node,self.cache|{"shares":val},"N/A")

class Actual(unittest.TestCase):
    @unittest.skipUnless(os.getenv("CS_SCOPE37_DIR"),"private actual output not provided")
    def test_actual_conservation(self):
        d=Path(os.environ["CS_SCOPE37_DIR"]);r=json.loads((d/"receipt.json").read_text())
        rows=p.prev.old.old.load_rows(d/"source_economic_witnesses.jsonl.gz")
        self.assertEqual(len(rows),136)
        self.assertEqual(r["literal_counts"],{" ":5,"N/A":119,"NONE":12})
        self.assertEqual(r["whole_source_rejected_rows"],0)
        self.assertEqual(r["strict_role_rejected_rows"],136)
        self.assertEqual(r["prior_strict_role_witness_rows"]+r["remaining_strict_role_rejected_rows"],51328)
        self.assertEqual(r["cumulative_economic_source_witness_rows"]+r["remaining_role_risk_whole_source_rejected_rows"],51328)
        self.assertEqual(r["canonical_admitted"],0)
        self.assertEqual(r["role_attributed_rows"],0)
        self.assertTrue(all(not x["canonical_eligible"] and x["role_disposition"]==p.HOLD and not x["source_role_attribution_verified"] and all(x[k] is None for k in ("security_id_candidate","reporter_id_candidate","first_public_disclosure","latest_position_specific_update","effective_date","trade_date","position_event")) for x in rows))
        self.assertTrue(all(x["portfolio_date"]=="2026-09-30" and x["public_filing_date"] and x["accepted_at"] and x["knowledge_date"] for x in rows))
        self.assertEqual(p.prev.old.old.load_rows(d/"issuer_pilot_diagnostic.jsonl.gz"),p.prev.old.old.load_rows(d/"reporter_pilot_diagnostic.jsonl.gz"))
if __name__=="__main__":unittest.main()
