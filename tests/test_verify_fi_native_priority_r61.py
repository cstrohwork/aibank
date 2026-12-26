import copy, importlib.util, json, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("fi",ROOT/"scripts"/"verify_fi_native_priority_r61.py")
fi=importlib.util.module_from_spec(spec);spec.loader.exec_module(fi)
receipt=json.loads((ROOT/"CapitalSignal"/"source-handoffs"/"se_fi_priority_native_identity_r61.json").read_text())

class FIReviewTests(unittest.TestCase):
    def test_literal_checksums(self):
        self.assertTrue(fi.valid_isin("US0378331005"))
        self.assertTrue(fi.valid_isin("US49271V1008"))
        self.assertFalse(fi.valid_isin("US0378331006"))
        self.assertTrue(fi.valid_lei("549300XAI1VJ0ST5K176"))
        self.assertFalse(fi.valid_lei("549300XAI1VJ0ST5K177"))
    def test_pinned_receipt(self):
        self.assertEqual(set(fi.PINS),{v["source_dates"]["portfolio_as_of_date"] for v in receipt["vintages"]})
        for v in receipt["vintages"]:fi.validate_result(v,v["source_dates"]["portfolio_as_of_date"])
        self.assertEqual([v["exclusive_dispositions"]["source_native_ID_candidate"] for v in receipt["vintages"]],[16561,16990,21161])
        self.assertEqual([v["strict_no_other_raw_fund_same_manager_security_rows"] for v in receipt["vintages"]],[1953,2013,3135])
        self.assertEqual([v["source_rows"] for v in receipt["vintages"]],[112193,116720,122262])
        self.assertEqual(receipt["candidate_fund_identity_variant_group_count"],3)
        self.assertEqual(receipt["candidate_rows_in_cross_date_literal_variant_groups"],1531)
        self.assertIsNone(receipt["marketwide_denominator"])
    def test_wrong_artifact_pin(self):
        with tempfile.TemporaryDirectory() as td:
            invalid=Path(td)/"archive.zip";invalid.write_bytes(b"tampered")
            with self.assertRaisesRegex(AssertionError,"outer artifact pin mismatch"):fi.audit(invalid,Path(td)/"output","2026-06-30")
            self.assertFalse((Path(td)/"output").exists())
    def test_wrong_vintage_rejected(self):
        with self.assertRaises(AssertionError):fi.validate_result(receipt["vintages"][0],"2026-06-30")
    def test_legacy_promoted_to_verified_rejected(self):
        v=copy.deepcopy(receipt["vintages"][2]);v["canonical_eligible"]=1
        with self.assertRaises(AssertionError):fi.validate_result(v,"2026-06-30")
    def test_fabricated_filing_date_rejected(self):
        v=copy.deepcopy(receipt["vintages"][2]);v["source_dates"]["initial_public_filing_date"]="2026-06-30"
        with self.assertRaises(AssertionError):fi.validate_result(v,"2026-06-30")
    def test_bad_partition_rejected(self):
        v=copy.deepcopy(receipt["vintages"][2]);v["exclusive_dispositions"]["source_native_ID_candidate"]+=1
        with self.assertRaises(AssertionError):fi.validate_result(v,"2026-06-30")
    def test_impossible_stricter_count_rejected(self):
        v=copy.deepcopy(receipt["vintages"][2]);v["strict_no_other_raw_fund_same_manager_security_rows"]=v["exclusive_dispositions"]["source_native_ID_candidate"]+1
        with self.assertRaises(AssertionError):fi.validate_result(v,"2026-06-30")
if __name__=="__main__":unittest.main()
