import json
from pathlib import Path
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_ownership_13f_reported_scope_handoff as m


def summary(seq="1", count="1", c="123", name="Included Manager"):
    return ET.fromstring(f"""<summaryPage><otherIncludedManagersCount>{count}</otherIncludedManagersCount>
    <otherManagers2Info><otherManager2><sequenceNumber>{seq}</sequenceNumber>
    <otherManager><cik>{c}</cik><name>{name}</name><form13FFileNumber>028-1</form13FFileNumber></otherManager>
    </otherManager2></otherManagers2Info></summaryPage>""")


class ReportedScopeTests(unittest.TestCase):
    def test_included_source_role(self):
        d=m.included(summary())
        self.assertEqual(d["1"]["reported_cik"],"0000000123")
        self.assertEqual(d["1"]["reported_role"],"included_manager")
        self.assertEqual(m.refs(["1"],d),([d["1"]],True))

    def test_missing_references_are_not_assumed(self):
        d=m.included(summary())
        self.assertEqual(m.refs([],d),([],True))
        for invalid in [["2"],["1,1"],["1","1"],["1;2"],["0"],[""]]:
            self.assertEqual(m.refs(invalid,d),([],False))

    def test_duplicate_sequence_and_count_fail(self):
        s=summary(count="2")
        with self.assertRaisesRegex(ValueError,"count_conflict"):
            m.included(s)
        wrapper=s.find("otherManagers2Info")
        wrapper.append(ET.fromstring(ET.tostring(wrapper[0])))
        with self.assertRaisesRegex(ValueError,"duplicate"):
            m.included(s)

    def test_zero_sequence_and_bad_cik(self):
        for s in [summary(seq="0"), summary(c="0000000000"),summary(c="abc")]:
            with self.assertRaises(ValueError):
                m.included(s)

    def test_reference_without_cik_is_held(self):
        s=summary()
        s.find(".//otherManager").remove(s.find(".//cik"))
        d=m.included(s)
        self.assertIsNone(d["1"]["reported_cik"])
        self.assertEqual(m.refs(["1"],d),([],False))

    def test_multiple_reference_source_provenance(self):
        d=m.included(summary())
        d["2"]={**d["1"],"included_manager_sequence":"2"}
        self.assertEqual(m.refs(["1, 2"],d),([d["1"],d["2"]],True))

    def test_vote_arithmetic_no_option_inference(self):
        v={"Sole":"4","Shared":"3","None":"3"}
        self.assertEqual(m.vote_review("SH","","10",v),(10,0,"equal"))
        self.assertEqual(m.vote_review("SH","","9",v),(10,1,"review"))
        self.assertEqual(m.vote_review("SH","","11",v),(10,-1,"review"))
        self.assertEqual(m.vote_review("SH","PUT","9",v),(10,None,"not_compared_option_or_nonshare_unit"))
        self.assertEqual(m.vote_review("PRN","","9",v),(10,None,"not_compared_option_or_nonshare_unit"))
        with self.assertRaises(ValueError):
            m.vote_review("SH","","10",{**v,"Sole":"-1"})

    def test_tuple_preserves_votes_and_manager_scope(self):
        a=ET.fromstring('<r><value>1</value><vote>2</vote><manager>1</manager></r>')
        b=ET.fromstring('<r> <value>1</value> <vote>2</vote> <manager>1</manager> </r>')
        self.assertEqual(m.semantic_node(a),m.semantic_node(b))
        b.find("manager").text="2"
        self.assertNotEqual(m.semantic_node(a),m.semantic_node(b))
        b.find("manager").text="1"
        b.find("vote").text="3"
        self.assertNotEqual(m.semantic_node(a),m.semantic_node(b))

    def original(self, primary_cik="123", count="1", value="7", header_cik="123"):
        return f"""<SEC-HEADER>
<ACCEPTANCE-DATETIME>20260526100000
ACCESSION NUMBER: 0000000000-26-000001
CONFORMED SUBMISSION TYPE: 13F-HR
CONFORMED PERIOD OF REPORT: 20260331
FILED AS OF DATE: 20260526
FILER:
    COMPANY DATA:
        CENTRAL INDEX KEY: {header_cik}
</SEC-HEADER>
<DOCUMENT>
<TYPE>13F-HR
<XML><edgarSubmission><headerData><submissionType>13F-HR</submissionType><filerInfo>
<filer><credentials><cik>{primary_cik}</cik></credentials></filer><periodOfReport>03-31-2026</periodOfReport>
</filerInfo></headerData><formData><coverPage><reportCalendarOrQuarter>03-31-2026</reportCalendarOrQuarter>
<isAmendment>false</isAmendment><filingManager><name>Fixture Reporter</name></filingManager>
<reportType>13F HOLDINGS REPORT</reportType></coverPage><summaryPage>
<otherIncludedManagersCount>1</otherIncludedManagersCount><otherManagers2Info><otherManager2>
<sequenceNumber>1</sequenceNumber><otherManager><cik>123</cik><name>Fixture Included</name></otherManager>
</otherManager2></otherManagers2Info><tableEntryTotal>{count}</tableEntryTotal><tableValueTotal>{value}</tableValueTotal>
</summaryPage></formData></edgarSubmission></XML></DOCUMENT>
<DOCUMENT><TYPE>INFORMATION TABLE
<XML><informationTable><infoTable><value>7</value></infoTable></informationTable></XML></DOCUMENT>""".encode()

    def test_strict_filer_scope_not_included_manager(self):
        a="0000000000-26-000001"
        meta, refs, positions=m.parse_original(self.original(),a,"0000000123")
        self.assertEqual(meta["reported_table_count"],1)
        self.assertEqual(meta["reported_table_usd_value"],"7")
        self.assertEqual(len(positions),1)
        self.assertEqual(refs["1"]["reported_cik"],"0000000123")
        # The expected filer CIK appears elsewhere in the cover, but that is not the credential role.
        with self.assertRaisesRegex(ValueError,"primary_filer_cik_conflict"):
            m.parse_original(self.original(primary_cik="456"),a,"0000000123")
        with self.assertRaisesRegex(ValueError,"header_filer_cik_conflict"):
            m.parse_original(self.original(header_cik="456"),a,"0000000123")

    def test_cover_totals_fail_closed(self):
        a="0000000000-26-000001"
        for args, reason in [({"count":"2"},"summary_count_conflict"),({"value":"8"},"summary_value_conflict")]:
            with self.assertRaisesRegex(ValueError,reason):
                m.parse_original(self.original(**args),a,"0000000123")

    def test_manifest_mismatch_is_not_repaired(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"p.zip"
            with zipfile.ZipFile(p,"w") as z:
                z.writestr("x","z")
                z.writestr("PACKAGE-MANIFEST.json", json.dumps({"x":{"bytes":1,"sha256":"0"*64}}))
            with zipfile.ZipFile(p) as z:
                with self.assertRaisesRegex(ValueError,"manifest_payload_pin"):
                    m.verify_package(z)
            with self.assertRaisesRegex(ValueError,"external_package_pin"):
                m.build(p,Path(td)/"out")
            self.assertFalse((Path(td)/"out").exists())


if __name__=="__main__":
    unittest.main()
