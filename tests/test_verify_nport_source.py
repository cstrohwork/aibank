from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from verify_nport_source import verify_positions


XML = b"""<edgarSubmission xmlns="http://www.sec.gov/edgar/nport">
  <headerData><submissionType>NPORT-P</submissionType></headerData>
  <formData>
    <genInfo><regCik>0000036405</regCik><seriesId>S000002839</seriesId>
      <repPdDate>2026-09-30</repPdDate></genInfo>
    <invstOrSecs>
      <invstOrSec><cusip>49271V100</cusip><assetCat>EC</assetCat><units>NS</units>
        <balance>10.25000000</balance><valUSD>1234.567890</valUSD></invstOrSec>
      <invstOrSec><cusip>037833100</cusip><assetCat>DE</assetCat><units>NC</units>
        <balance>1</balance><valUSD>50</valUSD></invstOrSec>
    </invstOrSecs>
  </formData>
</edgarSubmission>"""


class VerifyNportSourceTests(unittest.TestCase):
    def setUp(self):
        self.doc = {
            "accession": "0000036405-26-000657", "form": "NPORT-P", "report_date": "2026-09-30",
            "registrant_cik": "0000036405", "series_id": "S000002839",
            "holdings": [
                {"cusip": "49271V100", "asset_category": "EC", "balance_units": "NS",
                 "balance": "10.25", "reported_value_usd": "1234.56789"},
                {"cusip": "037833100", "asset_category": "DE", "balance_units": "NC",
                 "balance": "1", "reported_value_usd": "50"},
            ],
        }
        self.cusips = {"49271V100", "037833100"}

    def test_reconciles_decimal_scale_and_preserves_known_zero_scope(self):
        result = verify_positions(XML, self.doc, self.cusips)
        self.assertEqual(result["filing_position_count"], 2)
        self.assertEqual(result["verified_source_rows"], [1])
        self.assertEqual(result["scoped_position_counts"], {"037833100": 0, "49271V100": 1})

    def test_rejects_same_count_value_and_order_changes(self):
        row = self.doc["holdings"][0]
        original = row["reported_value_usd"]
        row["reported_value_usd"] = "1234.56788"
        with self.assertRaisesRegex(ValueError, "source rows"):
            verify_positions(XML, self.doc, self.cusips)
        row["reported_value_usd"] = original
        self.doc["holdings"].reverse()
        with self.assertRaisesRegex(ValueError, "source rows"):
            verify_positions(XML, self.doc, self.cusips)

    def test_rejects_a_different_series_even_at_the_same_registrant_and_period(self):
        self.doc["series_id"] = "S000002848"
        with self.assertRaisesRegex(ValueError, "series, registrant or reporting period"):
            verify_positions(XML, self.doc, self.cusips)

    def test_rejects_a_truncated_archive(self):
        self.doc["holdings"].pop()
        with self.assertRaisesRegex(ValueError, "position count differs"):
            verify_positions(XML, self.doc, self.cusips)


if __name__ == "__main__":
    unittest.main()
