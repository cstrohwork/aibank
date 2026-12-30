import gzip
import hashlib
import io
import json
import pathlib
import sqlite3
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import npx_voting as v
import npx_source_scope_overlay as s

A="0000000001-26-000001"; B="0000000001-26-000002"
C="0000000001-26-000003"; CY="0000000001"
S1="S000000001"; S2="S000000002"
NEST="<voteManager><otherManagers><otherManager>19</otherManager></otherManagers></voteManager>"
DECL="<otherManagers2><investmentManagers><serialNo>19</serialNo><name>Source Manager</name><leiNumber>00000000000000000000</leiNumber></investmentManagers></otherManagers2>"

def specimen(a=A, form="N-PX", period="2026-06-30", kind="FUND VOTING REPORT",
             declared=S1, actual=S1, ref=NEST, decl=DECL, count="1"):
    mm,dd,yyyy=period[5:7],period[8:10],period[:4]
    amendment="<amendmentInfo><isAmendment>Y</isAmendment><amendmentNo>1</amendmentNo><amendmentType>RESTATEMENT</amendmentType></amendmentInfo>" if form=="N-PX/A" else ""
    cover=f'''<edgarSubmission xmlns="{s.COVER_NS}"><headerData><submissionType>{form}</submissionType><filerInfo><filer><issuerCredentials><cik>{CY}</cik></issuerCredentials></filer><periodOfReport>{mm}/{dd}/{yyyy}</periodOfReport><registrantType>RMIC</registrantType></filerInfo><seriesClass><reportSeriesClass><rptSeriesClassInfo><seriesId>{declared}</seriesId></rptSeriesClassInfo></reportSeriesClass></seriesClass></headerData>
      <formData><coverPage><reportingPerson><name>Source Fund</name></reportingPerson><fileNumber>811-00001</fileNumber><yearOrQuarter>YEAR</yearOrQuarter><reportCalendarYear>{yyyy}</reportCalendarYear>{amendment}<reportInfo><reportType>{kind}</reportType></reportInfo><leiNumber>11111111111111111111</leiNumber><explanatoryInformation><explanatoryChoice>N</explanatoryChoice></explanatoryInformation></coverPage>
      <summaryPage><otherIncludedManagersCount>{count}</otherIncludedManagersCount>{decl}</summaryPage><seriesPage><seriesCount>1</seriesCount><seriesDetails><seriesReports><idOfSeries>{declared}</idOfSeries></seriesReports></seriesDetails></seriesPage></formData></edgarSubmission>'''
    ballot=f'''<proxyVoteTable xmlns="{s.BALLOT_NS}"><proxyTable><issuerName>NVIDIA</issuerName><cusip>67066G104</cusip><meetingDate>06/15/{yyyy}</meetingDate><voteDescription>Vote</voteDescription><sharesVoted>1</sharesVoted><sharesOnLoan>0</sharesOnLoan><vote><voteRecord><howVoted>FOR</howVoted><sharesVoted>1</sharesVoted><managementRecommendation>AGAINST</managementRecommendation></voteRecord></vote>{ref}<voteSeries>{actual}</voteSeries></proxyTable></proxyVoteTable>'''
    raw=f'<SEC-HEADER>\nACCESSION NUMBER: {a}\nCONFORMED SUBMISSION TYPE: {form}\nCENTRAL INDEX KEY: {CY}\nCONFORMED PERIOD OF REPORT: {period.replace("-","")}\nFILED AS OF DATE: 20260801\n<SERIES-ID>{declared}\n</SEC-HEADER><XML>{cover}</XML>'
    if "NOTICE" not in kind:raw+=f"<XML>{ballot}</XML>"
    raw=raw.encode()
    src={"accession":a,"cik":CY,"form":form,"name":"Source Fund","filing_date":"2026-08-01","status":"archived","source":"https://www.sec.gov/Archives/example/"+a,"sha256":hashlib.sha256(raw).hexdigest()}
    return raw,src

def overlay():
    db=sqlite3.connect(":memory:")
    db.executescript(s.SCHEMA)
    return db

def capture(db,raw,src):
    p,typ,am,state,count,dig=v.parse_stream(io.BytesIO(raw),lambda i,r:None)
    with db:
        db.execute("INSERT INTO filing_scope VALUES (?,?,?,?,?,?,?,?,?,?,0)",(src["accession"],src["cik"],src["form"],p,typ,dig,src["source"],count,"{}","[]"))
        c=s.Capture(db,src["accession"]);result=v.parse_stream(io.BytesIO(raw),lambda i,r:None,source_scope=c)
        return c.finish(src,result)

class ScopeTest(unittest.TestCase):
    def test_strict_path_multiplicity_and_wrong_path(self):
        node=ET.fromstring(f'<proxyTable xmlns="{s.BALLOT_NS}"><voteManager>8</voteManager>{NEST}{NEST}<vote><otherManager>77</otherManager></vote><voteManager xmlns="urn:fake">9</voteManager></proxyTable>')
        refs,issues=s.source_manager_tokens(node)
        self.assertEqual(refs,[("voteManager","8"),("voteManager/otherManagers/otherManager","19"),("voteManager/otherManagers/otherManager","19")])
        self.assertIn("manager_element_outside_supported_path",issues)
        self.assertIn("duplicate_literal_manager_reference",issues)
    def test_nested_declaration_not_canonical_and_exact_prefix(self):
        db=overlay(); raw,src=specimen();c,_=capture(db,raw,src)
        self.assertEqual(c["reporting_lei"],"11111111111111111111")
        self.assertEqual(db.execute("select token,status,xml_path from manager_reference").fetchall(),[("19","declared_in_this_accession","voteManager/otherManagers/otherManager")])
        self.assertEqual(db.execute("select admitted from filing_scope").fetchone(),(0,))
        self.assertEqual(v.parse(raw)[4][0][4],[]) # legacy immutable tuple unchanged
        db.close()
    def test_cross_accession_serial_not_resolved(self):
        db=overlay()
        for a,decl,count in [(A,DECL,"1"),(B,"","0")]:
            raw,src=specimen(a=a,decl=decl,count=count);capture(db,raw,src)
        self.assertEqual(db.execute("select status from manager_reference where accession=?",(B,)).fetchone(),("unresolved_source_reference",))
        self.assertIn("unresolved_manager_reference",s.roster_gate(db,CY,[A,B])["reasons"])
        db.close()
    def test_missing_reporting_lei_never_borrowed_from_manager(self):
        db=overlay(); raw,src=specimen()
        raw=raw.replace(b"<leiNumber>11111111111111111111</leiNumber>",b"")
        src["sha256"]=hashlib.sha256(raw).hexdigest()
        c,reasons=capture(db,raw,src)
        self.assertIsNone(c["reporting_lei"])
        self.assertIn("missing_reporting_person_lei",reasons)
        db.close()
    def test_duplicate_declaration_is_ambiguous(self):
        db=overlay(); double=DECL.replace("</otherManagers2>",DECL.split("<otherManagers2>")[1])
        raw,src=specimen(decl=double,count="2");c,reasons=capture(db,raw,src)
        self.assertIn("invalid_or_duplicate_manager_serial",reasons)
        self.assertEqual(db.execute("select status from manager_reference").fetchone(),("ambiguous_source_reference_association",))
        db.close()
    def test_actual_series_notice_overlap_without_declared_overlap(self):
        db=overlay()
        raw,src=specimen(declared=S1,actual=S2,ref="",decl="",count="0");capture(db,raw,src)
        raw,src=specimen(a=B,kind="FUND NOTICE REPORT",declared=S2,ref="",decl="",count="0");capture(db,raw,src)
        gate=s.roster_gate(db,CY,[A,B]);self.assertIn("actual_ballot_series_overlaps_notice",gate["reasons"])
        self.assertNotIn("overlapping_declared_series_within_cycle",gate["reasons"])
        self.assertEqual(gate["actual_ballot_notice_overlap"],[["2026-06-30",A,S2,1]])
        self.assertEqual(gate["annual_admission"],0)
        self.assertIn("incomplete_or_duplicate_calendar_roster",s.roster_gate(db,CY,[A,B,C])["reasons"])
        db.close()
    def test_notice_and_amendment_are_cycle_scoped(self):
        db=overlay()
        raw,src=specimen(declared=S1,actual=S2,ref="",decl="",count="0");capture(db,raw,src)
        raw,src=specimen(a=B,form="N-PX/A",period="2025-06-30",kind="FUND NOTICE REPORT",declared=S2,ref="",decl="",count="0");capture(db,raw,src)
        gate=s.roster_gate(db,CY,[A,B])
        self.assertNotIn("actual_ballot_series_overlaps_notice",gate["reasons"])
        self.assertEqual(gate["amendment_periods_without_original"],["2025-06-30"])
        self.assertEqual(gate["current_original_rows_without_current_amendment"],1)
        raw,src=specimen(a=C,form="N-PX/A",declared=S1,actual=S1,ref="",decl="",count="0");capture(db,raw,src)
        self.assertEqual(s.roster_gate(db,CY,[A,B,C])["current_original_rows_without_current_amendment"],0)
        db.close()
    def test_wrong_series_path_and_multiplicity(self):
        n=ET.fromstring(f'<proxyTable xmlns="{s.BALLOT_NS}"><voteSeries>{S1}</voteSeries><voteSeries>{S1}</voteSeries><vote><voteSeries>{S2}</voteSeries></vote></proxyTable>')
        refs,reasons=s.source_series_tokens(n)
        self.assertEqual(refs,[S1,S1]);self.assertIn("duplicate_literal_series_reference",reasons);self.assertIn("series_element_outside_supported_path",reasons)
    def test_physical_replay_late_digest_rolls_back_and_preserves_input(self):
        raw,src=specimen()
        physical=v.open_db(":memory:");v.inventory(physical,[(A,src),(B,dict(src,form="N-PX/A",sha256=None,status="waiting"))]);v.ingest(physical,A,raw)
        ledger={"report_period":"2026-06-30","report_type":"FUND VOTING REPORT","amendment_type":None,"parse_state":"parsed","as_filed_proposals":1,"annual_proposals":0}
        db=overlay()
        with tempfile.TemporaryDirectory() as tmp:
            f=pathlib.Path(tmp)/"source.gz";f.write_bytes(gzip.compress(raw+b"trailer"))
            with self.assertRaisesRegex(ValueError,"physical census mismatch"):s.replay(db,physical,src,ledger,f)
            for table in ("filing_scope","source_ballot","manager_declaration","manager_reference","series_declaration","series_reference"):
                self.assertEqual(db.execute("SELECT count(*) FROM "+table).fetchone(),(0,))
            f.write_bytes(gzip.compress(raw));s.replay(db,physical,src,ledger,f)
            self.assertEqual(physical.execute("select count(*) from proposal_managers").fetchone(),(0,))
            self.assertEqual(physical.execute("select count(*) from annual_votes").fetchone(),(0,))
            self.assertEqual(db.execute("select count(*) from manager_reference").fetchone(),(1,))
        db.close();physical.close()
if __name__=="__main__":unittest.main()
