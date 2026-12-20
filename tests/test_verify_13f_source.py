from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from verify_13f_source import verify_positions


COVER = b"""<edgarSubmission xmlns="http://www.sec.gov/edgar/thirteenffiler">
  <headerData><submissionType>13F-HR</submissionType><filerInfo>
    <filer><credentials><cik>0000009631</cik></credentials></filer>
    <periodOfReport>09-30-2026</periodOfReport>
  </filerInfo></headerData>
  <formData>
    <coverPage><reportCalendarOrQuarter>09-30-2026</reportCalendarOrQuarter></coverPage>
    <summaryPage><tableEntryTotal>2</tableEntryTotal><tableValueTotal>120</tableValueTotal></summaryPage>
  </formData>
</edgarSubmission>"""
TABLE = b"""<informationTable xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable">
  <infoTable><cusip>49271V100</cusip><value>100</value>
    <shrsOrPrnAmt><sshPrnamt>10</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>
  </infoTable>
  <infoTable><cusip>49271V100</cusip><value>20</value>
    <shrsOrPrnAmt><sshPrnamt>40</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>
    <putCall>Call</putCall>
  </infoTable>
</informationTable>"""


class Verify13fSourceTests(unittest.TestCase):
    def setUp(self):
        self.doc = {
            "accession": "0000009631-26-000040", "form": "13F-HR", "report_date": "2026-09-30",
            "manager_cik": "0000009631", "value_unit": "USD",
            "holdings": [
                {"cusip": "49271V100", "shares": "10", "share_type": "SH", "value_usd": 100, "put_call": ""},
                {"cusip": "49271V100", "shares": "40", "share_type": "SH", "value_usd": 20, "put_call": "Call"},
            ],
        }
        self.cusips = {"49271V100", "037833100"}

    def test_exact_source_row_and_dollar_totals_keep_options_out_of_scope(self):
        result = verify_positions(COVER, TABLE, self.doc, self.cusips)
        self.assertEqual(result["filing_position_count"], 2)
        self.assertEqual(result["verified_source_rows"], [1])
        self.assertEqual(result["scoped_position_counts"], {"037833100": 0, "49271V100": 1})
        self.assertEqual(result["information_table_usd"], "120")

    def test_preserves_cover_disagreement_and_requires_exact_expected_delta(self):
        changed = COVER.replace(b"120", b"119")
        with self.assertRaisesRegex(ValueError, "cover total is 1; expected 0"):
            verify_positions(changed, TABLE, self.doc, self.cusips)
        verified = verify_positions(changed, TABLE, self.doc, self.cusips, expected_cover_delta=1)
        self.assertEqual(verified["cover_usd"], "119")
        self.assertEqual(verified["cover_delta_usd"], "1")

    def test_rejects_same_total_scope_corruption_and_reordered_rows(self):
        self.doc["holdings"][0]["value_usd"] = 99
        self.doc["holdings"][1]["value_usd"] = 21
        with self.assertRaisesRegex(ValueError, "source rows"):
            verify_positions(COVER, TABLE, self.doc, self.cusips)
        self.doc["holdings"][0]["value_usd"] = 100
        self.doc["holdings"][1]["value_usd"] = 20
        self.doc["holdings"].reverse()
        with self.assertRaisesRegex(ValueError, "source rows"):
            verify_positions(COVER, TABLE, self.doc, self.cusips)

    def test_rejects_unsupported_value_units_and_wrong_manager(self):
        self.doc["manager_cik"] = "0000002230"
        with self.assertRaisesRegex(ValueError, "manager"):
            verify_positions(COVER, TABLE, self.doc, self.cusips)
        self.doc["value_unit"] = "thousands"
        with self.assertRaisesRegex(ValueError, "USD-denominated"):
            verify_positions(COVER, TABLE, self.doc, self.cusips)


if __name__ == "__main__":
    unittest.main()
