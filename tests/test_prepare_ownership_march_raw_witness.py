import sys
from pathlib import Path
from xml.etree import ElementTree as E
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from prepare_ownership_march_raw_witness import position,raw_isins,originals,pair_events,h,isin_valid

def fund(ident='<isin value="US0378331005"/>',cusip="037833100",extra=""):
 return E.fromstring(f"<invstOrSec><name>Apple</name><cusip>{cusip}</cusip><identifiers>{ident}</identifiers><balance>5.00000000</balance><units>NS</units><curCd>USD</curCd><valUSD>123.123456789012345678</valUSD><pctVal>2</pctVal><assetCat>EC</assetCat>{extra}</invstOrSec>")
def row(**kw):
 return dict({"issuer":"Apple","cusip":"037833100","isin":"","asset_category":"EC","balance":"5","balance_units":"NS","currency_code":"USD","reported_value_usd":"123.12345678901235","reported_percentage":"2"},**kw)
class Witness(unittest.TestCase):
 def test_attribute_recovery_and_exact_precision(self):
  out,held=position(fund(),row(),"fund")
  self.assertFalse(held);self.assertTrue(out["isin_attribute_recovery"]);self.assertTrue(out["cache_float_projection"]);self.assertEqual(out["value_usd"],"123.123456789012345678")
 def test_valid_isin_without_cusip(self):
  out,held=position(fund(cusip="N/A"),row(cusip=None),"fund")
  self.assertFalse(held);self.assertEqual(out["security_id_candidate"],"isin:US0378331005")
 def test_derivative_leg_never_promoted(self):
  out,held=position(fund(ident="",cusip="N/A",extra='<deriv><identifiers><isin value="US0378331005"/></identifiers></deriv>'),row(cusip=None),"fund")
  self.assertIsNone(out["security_id_candidate"]);self.assertIn("unresolved_security_identifier",held)
 def test_conflict_isin_and_cusip(self):
  out,held=position(fund(ident='<isin value="US5949181045"/>'),row(),"fund")
  self.assertIn("cusip_isin_conflict",held)
 def test_conflicting_attribute_text(self):
  with self.assertRaisesRegex(ValueError,"isin_attribute_text_conflict"):
   raw_isins(fund(ident='<isin value="US0378331005">US5949181045</isin>'))
 def test_multiple_recorded_ids(self):
  _,holds=position(fund(ident='<isin value="US0378331005"/><isin value="US5949181045"/>'),row(),"fund")
  self.assertIn("multiple_source_isins",holds)
 def test_cash_and_scope_mismatch_not_silent(self):
  _,holds=position(fund(),row(currency_code="EUR",balance="10",issuer="Other"),"fund")
  self.assertTrue({"cache_currency_mismatch","cache_quantity_mismatch","cache_issuer_mismatch"}<=set(holds))
 def test_firm_negative_class_option_identity(self):
  n=E.fromstring("<infoTable><nameOfIssuer>Apple</nameOfIssuer><titleOfClass>COM</titleOfClass><cusip>037833100</cusip><value>10</value><shrsOrPrnAmt><sshPrnamt>5</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt><putCall>PUT</putCall><investmentDiscretion>SOLE</investmentDiscretion></infoTable>")
  _,held=position(n,{"issuer":"Apple","class":"PREF","cusip":"037833100","value_usd":10,"shares":"5","share_type":"SH","put_call":"CALL"},"firm")
  self.assertTrue({"cache_class_mismatch","cache_option_mismatch"}<=set(held))
 def test_pair_all_event_types(self):
  a={"form":"13F-HR","accession":"a","reporter_id":"cik:1","portfolio_date":"2025-12-31","public_filing_date":"2026-02-13","accepted_at":"2026-02-13T12:00:00-05:00"}
  b={**a,"form":"13F-HR/A","accession":"b","amendment_type":"RESTATEMENT","amendment_number":"1","public_filing_date":"2026-05-27","accepted_at":"2026-05-27T09:00:00-04:00"}
  def r(k,ord,v):return {"security_id_candidate":k,"quantity_unit":"SH","put_call":"","class":"COM","investment_discretion":"SOLE","other_managers":[],"quantity":str(v),"value_usd":str(v),"ordinal":ord,"holds":[]}
  ev=pair_events((a,[r("a",1,1),r("b",2,2),r("c",3,3)]),(b,[r("a",1,1),r("b",2,5),r("d",3,3)]))
  self.assertEqual({x["event"] for x in ev},{"unchanged","amended","removed","new"})
  self.assertEqual(next(x for x in ev if x["event"]=="unchanged")["latest_position_specific_update_candidate"],a["public_filing_date"])
  self.assertTrue(all(x["trade_date"] is None and x["effective_date"] is None for x in ev))
  with self.assertRaisesRegex(ValueError,"unverified_pair"):pair_events((a,[]),({**b,"amendment_type":"NEW HOLDINGS"},[]))
  self.assertEqual(pair_events((a,[r("a",1,1),r("a",2,1)]),(b,[]))[0]["hold_reason"],"ambiguous_pair_line")
  partial=pair_events((a,[r("a",1,1),r(None,2,2)]),(b,[r("a",1,5),r("b",2,1)]))
  self.assertEqual({x["event"] for x in partial},{"held","amended"})
  self.assertEqual({x.get("hold_reason") for x in partial if x["event"]=="held"},{"unresolved_source_identity","unmatched_with_unresolved_source_scope"})
 def test_header_calendar_and_portfolio(self):
  raw=b"<ACCEPTANCE-DATETIME>20260527090752\nACCESSION NUMBER: 0001619124-26-000005\nCONFORMED SUBMISSION TYPE: 13F-HR/A\nCONFORMED PERIOD OF REPORT: 20251231\nFILED AS OF DATE: 20260527\n CENTRAL INDEX KEY: 0001619124\n<DOCUMENT>\n<TYPE>13F-HR/A\n<XML><edgarSubmission><cik>0001619124</cik><coverPage><reportCalendarOrQuarter>12-31-2025</reportCalendarOrQuarter><filingManager><name>Cardano</name></filingManager><amendmentNo>1</amendmentNo><amendmentInfo><amendmentType>RESTATEMENT</amendmentType></amendmentInfo></coverPage></edgarSubmission></XML></DOCUMENT>"
  def rec(x):return {"raw_bytes":len(x),"sha256":h(x),"accession":"0001619124-26-000005","form":"13F-HR/A","filing_date":"2026-05-27","cik":"0001619124","source":"https://sec.gov/example","release_asset_sha256":"a"*64,"raw_file":"a.gz"}
  m,_=originals(raw,rec(raw));self.assertEqual(m["portfolio_date"],"2025-12-31");self.assertEqual(m["accepted_at"],"2026-05-27T09:07:52-04:00")
  for bad in (raw.replace(b"20260527090752",b"20260527250752"),raw.replace(b"12-31-2025",b"03-31-2026"),raw.replace(b"FILED AS OF DATE: 20260527",b"FILED AS OF DATE: 20260230"),raw.replace(b"20260527090752",b"20251230090752")):
   with self.assertRaises(ValueError):originals(bad,rec(bad))
if __name__=="__main__":unittest.main()
