import gzip,json,sys,unittest
from pathlib import Path
from xml.etree import ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_current_dec28_intake_scope39 as s

class Scope39(unittest.TestCase):
    def test_scope_and_current(self):
        self.assertEqual(len(s.SCOPE),16)
        self.assertEqual(sum(x[0] for x in s.FIRM.values())+sum(x[0] for x in s.FUND.values()),18466)
        self.assertEqual(s.scope_class("0002170497-26-000004"),"current_latest_retained_firm")
        self.assertEqual(s.scope_class("0002170497-26-000003"),"older_firm_context_only")
        self.assertEqual(s.scope_class("0002000324-26-007789"),"amendment_prior_lineage_not_verified")
    def sample(self):
        n=ET.fromstring('''<invstOrSec xmlns="http://www.sec.gov/edgar/nport"><name>EXAMPLE</name><title>COMMON</title><cusip>037833100</cusip><identifiers><isin value="US0378331005"/></identifiers><balance>12.3</balance><units>NS</units><currencyConditional curCd="EUR" exchangeRt="1.2"/><valUSD>12.34</valUSD><pctVal>0.1</pctVal><assetCat>EC</assetCat></invstOrSec>''')
        c=dict(issuer="EXAMPLE",cusip="037833100",isin="",asset_category="EC",balance="12.3",balance_units="NS",balance_units_description=None,reported_value_usd=12.34,currency_code=None,reported_percentage="0.1")
        return n,c
    def test_conditional_currency_and_isin_literal(self):
        n,c=self.sample();r=s.tuple_witness(n,c,"fund")
        self.assertTrue(r["source_economic_tuple_verified"])
        self.assertTrue(r["source_identity_tuple_verified"])
        self.assertEqual(r["reported_native_currency"],"EUR")
        self.assertEqual(r["reported_exchange_rate"],"1.2")
        self.assertEqual(r["isin_reported"],"US0378331005")
        self.assertIsNone(r["canonical_security_id"])
    def test_quantity_and_currency_fail_closed(self):
        n,c=self.sample();c["balance"]="12.4";r=s.tuple_witness(n,c,"fund")
        self.assertFalse(r["source_economic_tuple_verified"]);self.assertIn("cache_quantity_mismatch",r["source_tuple_issues"])
        n,c=self.sample();n.find("{http://www.sec.gov/edgar/nport}currencyConditional").set("exchangeRt","0")
        r=s.tuple_witness(n,c,"fund"); self.assertFalse(r["source_economic_tuple_verified"])
        self.assertIsNone(r["reported_native_currency"])
    def test_identity_conflict_separate(self):
        n,c=self.sample();c["cusip"]="67066G104";r=s.tuple_witness(n,c,"fund")
        self.assertTrue(r["source_economic_tuple_verified"])
        self.assertFalse(r["source_identity_tuple_verified"])
        self.assertIn("cache_cusip_mismatch",r["source_tuple_issues"])
    def test_firm_original_economic_tuple_and_voting(self):
        n=ET.fromstring('''<infoTable xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable"><nameOfIssuer>EXAMPLE</nameOfIssuer><titleOfClass>COM</titleOfClass><cusip>037833100</cusip><value>100</value><shrsOrPrnAmt><sshPrnamt>2</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt><investmentDiscretion>SOLE</investmentDiscretion><votingAuthority><Sole>2</Sole><Shared>0</Shared><None>0</None></votingAuthority></infoTable>''')
        c=dict(issuer="EXAMPLE",cusip="037833100",**{"class":"COM"},share_type="SH",put_call="",shares="2",value_usd=100,value_thousands=100)
        r=s.tuple_witness(n,c,"firm")
        self.assertTrue(r["source_economic_tuple_verified"])
        self.assertEqual(r["voting_authority_reported"],{"Sole":"2","Shared":"0","None":"0"})
        self.assertEqual(r["source_role"],"reporting_manager_no_other_manager_declaration")
        c["value_thousands"]=1
        with self.assertRaisesRegex(ValueError,"legacy_usd_unit"):s.tuple_witness(n,c,"firm")
    def test_pinned_input_and_duplicate_json(self):
        with self.assertRaisesRegex(ValueError,"duplicate"):
            s.load(b'{"accession":"one","accession":"two"}')
        self.assertEqual(s.pin(b"")[ "bytes"],0)

if __name__=="__main__":unittest.main()
