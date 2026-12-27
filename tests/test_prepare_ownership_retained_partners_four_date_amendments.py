import copy,hashlib,unittest
from collections import Counter
from prepare_ownership_retained_partners_four_date_amendments import strict_originals,lineage

def fixture(kind="NEW HOLDINGS"):
    form="13F-HR/A";a="0000000001-26-000002";c="0000000001"
    raw=f"""<SEC-DOCUMENT>
<ACCEPTANCE-DATETIME>20260814101600
ACCESSION NUMBER: {a}
CONFORMED SUBMISSION TYPE: {form}
CONFORMED PERIOD OF REPORT: 20260630
FILED AS OF DATE: 20260814
FILER:
 CENTRAL INDEX KEY: {c}
<DOCUMENT>
<TYPE>{form}
<XML>
<edgarSubmission xmlns="http://www.sec.gov/edgar/thirteenffiler"><headerData><submissionType>{form}</submissionType><filerInfo><filer><credentials><cik>{c}</cik></credentials></filer><periodOfReport>06-30-2026</periodOfReport></filerInfo></headerData><formData><coverPage><reportCalendarOrQuarter>06-30-2026</reportCalendarOrQuarter><isAmendment>true</isAmendment><amendmentNo>1</amendmentNo><amendmentInfo><amendmentType>{kind}</amendmentType></amendmentInfo><filingManager><name>FIXTURE</name></filingManager><reportType>13F HOLDINGS REPORT</reportType></coverPage><summaryPage><tableEntryTotal>1</tableEntryTotal><tableValueTotal>100</tableValueTotal></summaryPage></formData></edgarSubmission>
</XML>
</DOCUMENT>
<DOCUMENT>
<TYPE>INFORMATION TABLE
<XML>
<informationTable xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable"><infoTable><nameOfIssuer>FIXTURE ISSUER</nameOfIssuer><titleOfClass>COM</titleOfClass><cusip>037833100</cusip><value>100</value><shrsOrPrnAmt><sshPrnamt>10</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt><investmentDiscretion>SOLE</investmentDiscretion><votingAuthority><Sole>10</Sole><Shared>0</Shared><None>0</None></votingAuthority></infoTable></informationTable>
</XML>
</DOCUMENT>
""".encode()
    r={"accession":a,"form":form,"cik":c,"filing_date":"2026-08-14","raw_file":"test","release_asset_sha256":"a"*64,"source":"https://example.invalid/fixture"}
    return raw,r

def pinned(raw,r):return dict(r,raw_bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())

class StrictTests(unittest.TestCase):
    def test_valid_additive_and_restatement(self):
        for kind in ("NEW HOLDINGS","RESTATEMENT"):
            raw,r=fixture(kind);meta,rows=strict_originals(raw,pinned(raw,r))
            self.assertEqual((meta["amendment_type"],meta["amendment_number"],meta["reported_full_table_value_total"],len(rows)),(kind,"1",100,1))
    def test_fail_closed_source_mutations(self):
        mutations=[
        (b"<amendmentNo>1</amendmentNo>",b"<amendmentNo>1</amendmentNo><amendmentNo>1</amendmentNo>"),
        (b"<amendmentNo>1</amendmentNo>",b"<amendmentNo xmlns='urn:false'>1</amendmentNo>"),
        (b"<amendmentNo>1</amendmentNo>",b"<amendmentNo><v>1</v></amendmentNo>"),
        (b"<isAmendment>true",b"<isAmendment>false"),
        (b"<amendmentType>NEW HOLDINGS",b"<amendmentType>OTHER"),
        (b"<reportCalendarOrQuarter>06-30-2026",b"<reportCalendarOrQuarter>09-30-2026"),
        (b"<periodOfReport>06-30-2026",b"<periodOfReport xmlns='urn:false'>06-30-2026"),
        (b"<cik>0000000001",b"<cik>0000000002"),
        (b"<tableEntryTotal>1",b"<tableEntryTotal>2"),
        (b"<tableValueTotal>100",b"<tableValueTotal>101"),
        (b"<value>100",b"<value>101"),
        (b"<infoTable>",b"<infoTable xmlns='urn:false'>"),
        (b"FILED AS OF DATE: 20260814",b"FILED AS OF DATE: 20260814\nFILED AS OF DATE: 20260814"),
        ]
        for old,new in mutations:
            with self.subTest(old=old,new=new):
                raw,r=fixture();bad=raw.replace(old,new,1)
                self.assertNotEqual(raw,bad)
                with self.assertRaises(ValueError):strict_originals(bad,pinned(bad,r))
        raw,r=fixture();part=raw[raw.index(b"<DOCUMENT>\n<TYPE>INFORMATION TABLE"):]
        bad=raw+part
        with self.assertRaises(ValueError):strict_originals(bad,pinned(bad,r))

def row(i,k,qty=1,val=10,**kw):
    return dict(ordinal=i,security_id_candidate=k,quantity=str(qty),value_usd=str(val),quantity_unit="SH",put_call="",**{"class":"COM"},investment_discretion="SOLE",other_managers=[],holds=[],**{})|kw
def m(form,day,kind="",num=None):
    return {"form":form,"reporter_id":"cik:test","portfolio_date":"2026-06-30","public_filing_date":day,"accepted_at":day+"T10:00:00-04:00","amendment_type":kind,"amendment_number":num}
def pair(kind="NEW HOLDINGS",old=None,new=None):
    return {"o":m("13F-HR","2026-07-10"),"n":m("13F-HR/A","2026-08-10",kind,"1")},{"o":old if old is not None else [row(1,"a"),row(2,"b")],"n":new if new is not None else [row(1,"b",2),row(2,"c")]}

class LineageTests(unittest.TestCase):
    def test_additive_overlap_never_replaces_or_removes(self):
        f,r=pair();ev=lineage(f,r);self.assertEqual(Counter(e["event"] for e in ev),{"original_retained":1,"held":1,"new":1})
        h=next(e for e in ev if e["event"]=="held");self.assertEqual(h["hold_reason"],"additive_overlapping_literal_identity_never_replace");self.assertIsNone(h["first_public_disclosure_candidate"])
        o=next(e for e in ev if e["event"]=="original_retained");self.assertEqual(o["latest_position_source_filing_date"],"2026-07-10");self.assertEqual(o["latest_scope_filing_date"],"2026-08-10");self.assertEqual(o["latest_position_specific_update_candidate"],"2026-07-10")
    def test_restatement_four_dispositions_and_dates(self):
        f,r=pair("RESTATEMENT",[row(1,"a"),row(2,"b"),row(3,"d")],[row(1,"b",2),row(2,"c"),row(3,"d")]);ev=lineage(f,r)
        self.assertEqual(Counter(e["event"] for e in ev),{"removed":1,"amended":1,"new":1,"unchanged":1})
        for e in ev:
            self.assertIsNone(e["effective_date"]);self.assertIsNone(e["trade_date"]);self.assertFalse(e["canonical_eligible"])
        same=next(e for e in ev if e["event"]=="unchanged");self.assertEqual(same["latest_position_specific_update_candidate"],"2026-07-10");self.assertEqual(same["latest_position_source_filing_date"],"2026-08-10")
        gone=next(e for e in ev if e["event"]=="removed");self.assertEqual(gone["latest_position_source_filing_date"],"2026-07-10");self.assertEqual(gone["latest_position_specific_update_candidate"],"2026-08-10")
    def test_missing_baseline_never_new(self):
        f,r=pair();del f["o"];del r["o"];ev=lineage(f,r);self.assertTrue(all(e["event"]=="held" and e["first_public_disclosure_candidate"] is None for e in ev))
    def test_missing_amendment_held(self):
        f,r=pair();del f["n"];del r["n"];self.assertTrue(all(e["event"]=="held" for e in lineage(f,r)))
    def test_unverified_order_and_sequence(self):
        for key,val in [("accepted_at","2026-07-10T10:00:00-04:00"),("amendment_number","2"),("public_filing_date","2026-07-10"),("reporter_id","other")]:
            f,r=pair();f["n"][key]=val;self.assertTrue(all(e["event"]=="held" for e in lineage(f,r)))
    def test_changed_scope_and_repeated(self):
        f,r=pair("RESTATEMENT",[row(1,"b"),row(2,"d"),row(3,"d")],[row(1,"b",**{"class":"PREF"}),row(2,"d")]);ev=lineage(f,r);self.assertTrue(all(e["event"]=="held" for e in ev))
    def test_unresolved_source_blocks_unmatched(self):
        f,r=pair("RESTATEMENT",[row(1,None),row(2,"a")],[row(1,"b")]);self.assertTrue(all(e["event"]=="held" for e in lineage(f,r)))
    def test_duplicate_ordinals_fail(self):
        f,r=pair("RESTATEMENT",[row(1,"a"),row(1,"b")],[row(1,"c")])
        with self.assertRaises(ValueError):lineage(f,r)
    def test_row_hold_nonadditive(self):
        f,r=pair("RESTATEMENT",[row(1,"a",holds=["cache_mismatch"])],[row(1,"a")]);self.assertEqual(lineage(f,r)[0]["event"],"held")

if __name__=="__main__":unittest.main()
