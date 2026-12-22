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

    def test_verifies_alternate_reporter_from_sec_identity_fields(self):
        lei = "5493000TUAHPA5P8NM98"
        for series_name, series_lei, basis, key, expected in (
            ("Archive Fund", lei, "matching_registrant_series_lei_and_name", "CIK0000036405",
             "fund:registrant:0000036405"),
            ("N/A", "N/A", "explicit_not_applicable_series", "CIK0000036405", "fund:registrant:0000036405"),
            ("Separate Fund", "6QVMFZKY1QSOOIHD7Y77", "sec_series_lei_without_series_id",
             "LEI6QVMFZKY1QSOOIHD7Y77", "fund:lei:6QVMFZKY1QSOOIHD7Y77"),
        ):
            with self.subTest(basis=basis):
                identity = (f"<regName>Archive Fund</regName><regLei>{lei}</regLei>"
                            f"<seriesName>{series_name}</seriesName><seriesLei>{series_lei}</seriesLei>").encode()
                xml = XML.replace(b"<seriesId>S000002839</seriesId>", identity)
                doc = dict(self.doc, series_id=None, fund_id=key, identity_basis=basis,
                           identity_registrant_cik=self.doc["registrant_cik"], registrant_lei=lei,
                           series_name_reported=series_name, series_lei_reported=series_lei)
                proof = verify_positions(xml, doc, self.cusips)
                self.assertEqual(proof["reporter_id"], expected)
                self.assertEqual(proof["verified_source_rows"], [1])
                with self.assertRaisesRegex(ValueError, "alternate fund identity"):
                    verify_positions(xml, dict(doc, fund_id="CIK0000000001"), self.cusips)
                with self.assertRaisesRegex(ValueError, "alternate fund identity"):
                    verify_positions(xml, dict(doc, series_name_reported="Different Fund"), self.cusips)

    def test_rejects_distinct_series_lei_used_to_claim_a_registrant_portfolio(self):
        xml = XML.replace(
            b"<seriesId>S000002839</seriesId>",
            b"<regName>Archive Fund</regName><regLei>5493000TUAHPA5P8NM98</regLei>"
            b"<seriesName>Archive Fund</seriesName><seriesLei>6QVMFZKY1QSOOIHD7Y77</seriesLei>",
        )
        doc = dict(self.doc, series_id=None, fund_id="CIK0000036405",
                   identity_basis="matching_registrant_series_lei_and_name",
                   identity_registrant_cik="0000036405", registrant_lei="5493000TUAHPA5P8NM98",
                   series_name_reported="Archive Fund", series_lei_reported="6QVMFZKY1QSOOIHD7Y77")
        with self.assertRaisesRegex(ValueError, "alternate fund identity is unverified"):
            verify_positions(xml, doc, self.cusips)

    def test_rejects_a_truncated_archive(self):
        self.doc["holdings"].pop()
        with self.assertRaisesRegex(ValueError, "position count differs"):
            verify_positions(XML, self.doc, self.cusips)


if __name__ == "__main__":
    unittest.main()
