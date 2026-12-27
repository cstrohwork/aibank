import sys,unittest
from pathlib import Path
from xml.etree import ElementTree as E
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_retained_four_date_checkpoint as p

class StrictStructure(unittest.TestCase):
    original='<edgarSubmission><headerData><submissionType>NPORT-P</submissionType></headerData><formData><genInfo><repPdDate>2026-03-31</repPdDate><regCik>0000732697</regCik></genInfo></formData></edgarSubmission>'
    def check(self,s):return p.strict_structure(E.fromstring(s),"NPORT-P","2026-03-31","0000732697")
    def test_valid(self):self.check(self.original)
    def test_wrong_root(self):
        with self.assertRaisesRegex(ValueError,"strict_primary_root"):self.check(self.original.replace("edgarSubmission","wrongRoot"))
    def test_duplicate_header(self):
        with self.assertRaisesRegex(ValueError,"headerdata_cardinality"):self.check(self.original.replace("</headerData>","</headerData><headerData/>"))
    def test_nested_header(self):
        with self.assertRaisesRegex(ValueError,"strict_header_descendant"):self.check(self.original.replace("</formData>","<headerData/></formData>"))
    def test_non_scalar_date(self):
        with self.assertRaisesRegex(ValueError,"reppddate_literal"):self.check(self.original.replace("</repPdDate>","<extra/></repPdDate>"))
    def test_trailing_date_bytes(self):
        with self.assertRaisesRegex(ValueError,"reppddate_literal"):self.check(self.original.replace("2026-03-31","2026-03-31Tjunk"))
    def test_duplicate_malformed_date(self):
        with self.assertRaisesRegex(ValueError,"reppddate_cardinality"):self.check(self.original.replace("</repPdDate>","</repPdDate><repPdDate>2026-03-31junk</repPdDate>"))
    def test_registrant_conflict(self):
        with self.assertRaisesRegex(ValueError,"strict_registrant_id"):self.check(self.original.replace("0000732697","0000000001"))
    def test_wrong_type(self):
        with self.assertRaisesRegex(ValueError,"submissiontype_literal"):self.check(self.original.replace("NPORT-P","NPORT-P/A"))
    def test_duplicate_primary(self):
        block=("<DOCUMENT>\n<TYPE>NPORT-P\n<XML>"+self.original+"</XML></DOCUMENT>").encode()
        with self.assertRaisesRegex(ValueError,"strict_primary_document_cardinality"):p.primary_xml(block*2,"NPORT-P")
    def test_duplicate_xml(self):
        b=("<DOCUMENT>\n<TYPE>NPORT-P\n<XML>"+self.original+"</XML><XML>"+self.original+"</XML></DOCUMENT>").encode()
        with self.assertRaisesRegex(ValueError,"strict_primary_xml_cardinality"):p.primary_xml(b,"NPORT-P")
    def test_duplicate_document_type(self):
        block=("<DOCUMENT>\n<TYPE>NPORT-P\n<TYPE>NPORT-P\n<XML>"+self.original+"</XML></DOCUMENT>").encode()
        with self.assertRaisesRegex(ValueError,"strict_document_type_cardinality"):p.primary_xml(block,"NPORT-P")
    firm='<edgarSubmission><headerData><submissionType>13F-HR</submissionType><filerInfo><filer><credentials><cik>0001844345</cik></credentials></filer><periodOfReport>03-31-2026</periodOfReport></filerInfo></headerData><formData><coverPage><reportCalendarOrQuarter>03-31-2026</reportCalendarOrQuarter><reportType>13F HOLDINGS REPORT</reportType></coverPage></formData></edgarSubmission>'
    def firm_check(self,s):return p.strict_structure(E.fromstring(s),"13F-HR","2026-03-31","0001844345")
    def test_firm_valid(self):self.firm_check(self.firm)
    def test_firm_malformed_period(self):
        with self.assertRaisesRegex(ValueError,"periodofreport_literal"):self.firm_check(self.firm.replace("03-31-2026</periodOfReport>","03-31-2026x</periodOfReport>"))
    def test_firm_conflicting_header_period(self):
        with self.assertRaisesRegex(ValueError,"strict_header_xml_period"):self.firm_check(self.firm.replace("03-31-2026</periodOfReport>","12-31-2025</periodOfReport>"))
    def test_firm_notice_not_full(self):
        with self.assertRaisesRegex(ValueError,"reporttype_literal"):self.firm_check(self.firm.replace("13F HOLDINGS REPORT","13F NOTICE"))
    def test_firm_cik_conflict(self):
        with self.assertRaisesRegex(ValueError,"strict_filer_cik"):self.firm_check(self.firm.replace("0001844345","0000000001"))
    def test_wrong_archive_denominator(self):
        with self.assertRaisesRegex(ValueError,"archive_monotonicity"):p.select({}, {})
    def test_immutable_output(self):
        with self.assertRaisesRegex(ValueError,"immutable_output_exists"):p.prepare(Path("unused"),Path(__file__).parent)
    def test_absence_is_not_trade(self):
        fil={str(i):{"family":"firm","portfolio_date":d} for i,d in enumerate(p.DATES)}
        row={"security_id_candidate":"cusip:037833100","ordinal":1,"quantity":"1","value_usd":"2","holds":[],"source_sha256":"x","raw_source_ordinal_xml_sha256":"y"}
        r=p.firm_presence(fil,{"0":[row],"1":[],"2":[],"3":[]})
        self.assertEqual(len(r),1);self.assertEqual(r[0]["dates"][1]["disposition"],"not_observed_in_this_retained_original")
        self.assertIsNone(r[0]["economic_or_trade_inference"]);self.assertFalse(r[0]["canonical_eligible"])
    def test_missing_firm_date_blocked(self):
        with self.assertRaisesRegex(ValueError,"firm_four_date_scope"):p.firm_presence({}, {})
if __name__=="__main__":unittest.main()
