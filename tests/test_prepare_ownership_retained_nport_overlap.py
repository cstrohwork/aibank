import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_retained_nport_overlap as m

A="0000000001-26-000001"
B="0000000001-26-000002"

def source(form, refs="", confidential="false"):
    return f"""<DOCUMENT>
<TYPE>{form}
<XML><edgarSubmission><headerData><submissionType>{form}</submissionType><isConfidential>{confidential}</isConfidential>{refs}</headerData><formData><invstOrSecs><invstOrSec><name>test</name></invstOrSec></invstOrSecs></formData></edgarSubmission></XML>
</DOCUMENT>""".encode()

def meta(accession, form, prior=None, day="2026-05-26"):
    return {"accession":accession,"form":form,"direct_prior_accession":prior,"portfolio_date":m.PERIOD,
            "reporter_id":"series:S000000001","registrant_id":"cik:0000000001","series_id":"S000000001",
            "accepted_at":day+"T11:00:00-04:00","public_filing_date":day,"position_container_sha256":"b"*64}

def row(accession, ordinal=1, raw="c"*64, holds=()):
    return {"accession":accession,"ordinal":ordinal,"source_sha256":"1"*64,"normalized_git_blob":"2"*40,
            "normalized_ordinal_sha256":"3"*64,"raw_source_ordinal_xml_sha256":raw,
            "quantity":"12","value_usd":"23","asset_category":"EC","quantity_unit":"NS",
            "security_id_candidate":"cusip:037833100","holds":list(holds)}

class SourceOverlap(unittest.TestCase):
    def setUp(self):
        self.a=meta(A,"NPORT-P")
        self.b=meta(B,"NPORT-P/A",A,"2026-06-25")
        self.ar=[row(A)]
        self.br=[row(B)]

    def test_explicit_reference(self):
        self.assertEqual(m.primary_link(source("NPORT-P/A",f"<accessionNumber>{A}</accessionNumber>"),"NPORT-P/A",A)["direct_prior_accession"],A)
        self.assertIsNone(m.primary_link(source("NPORT-P"),"NPORT-P",None)["direct_prior_accession"])

    def test_reference_failures(self):
        for refs in ("",f"<accessionNumber>{B}</accessionNumber>",f"<accessionNumber>{A}</accessionNumber>"*2):
            with self.subTest(refs=refs), self.assertRaises(ValueError):
                m.primary_link(source("NPORT-P/A",refs),"NPORT-P/A",A)
        with self.assertRaises(ValueError):
            m.primary_link(source("NPORT-P/A",f"<accessionNumber>{A}</accessionNumber>","true"),"NPORT-P/A",A)

    def test_unchanged_observed_date_not_amendment_date(self):
        e=m.compare(self.a,self.ar,self.b,self.br)[0]
        self.assertEqual(e["event"],"unchanged_reported_source_ordinal")
        self.assertEqual(e["pair_latest_observed_position_update"],self.a["public_filing_date"])
        self.assertNotEqual(e["pair_latest_observed_position_update"],e["amendment_public_filing_date"])
        self.assertIsNone(e["latest_position_specific_update"])
        self.assertIsNone(e["first_public_disclosure"])
        self.assertIsNone(e["effective_date"])
        self.assertIsNone(e["trade_date"])
        self.assertFalse(e["canonical_eligible"])

    def test_intrinsic_holds_persist_narrow_date_unknown(self):
        self.br[0]["holds"]=["multiple_same_source_instrument_lines"]
        e=m.compare(self.a,self.ar,self.b,self.br)[0]
        self.assertEqual(e["event"],"unchanged_reported_source_ordinal")
        self.assertIsNone(e["pair_latest_observed_position_update"])
        self.assertFalse(e["narrow_source_comparison"])
        self.assertFalse(e["canonical_eligible"])

    def test_changed_roster_not_ordinal_joined(self):
        self.br[0]["raw_source_ordinal_xml_sha256"]="d"*64
        e=m.compare(self.a,self.ar,self.b,self.br)[0]
        self.assertEqual(e["event"],"held")
        self.assertEqual(len(e["before"])+len(e["after"]),2)
        self.assertFalse(e["canonical_eligible"])

    def test_reordered_roster_not_ordinal_joined(self):
        a=[row(A,1,"c"*64), row(A,2,"d"*64)]
        b=[row(B,1,"d"*64), row(B,2,"c"*64)]
        e=m.compare(self.a,a,self.b,b)[0]
        self.assertEqual(e["event"],"held")
        self.assertEqual(len(e["before"])+len(e["after"]),4)

    def test_wrong_reporter_target_or_time(self):
        for change in ({"series_id":"S000000002"},{"direct_prior_accession":B},{"accepted_at":"2026-05-25T11:00:00-04:00"},{"portfolio_date":"2026-06-30"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                m.compare(self.a,self.ar,self.b|change,self.br)

    def test_denomination_no_inference(self):
        self.br[0]["quantity"]="NaN"
        e=m.compare(self.a,self.ar,self.b,self.br)[0]
        self.assertIsNone(e["pair_latest_observed_position_update"])
        self.assertFalse(e["narrow_source_comparison"])

    def test_container_hash_mismatch(self):
        e=m.compare(self.a,self.ar,self.b|{"position_container_sha256":"a"*64},self.br)[0]
        self.assertEqual(e["event"],"held")

if __name__=="__main__": unittest.main()
