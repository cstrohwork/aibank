"""Position identifiers and currencies must use only literal direct N-PORT fields."""
import pathlib
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from refresh_funds import parse, parse_position
from stream_nport import parse_xml


def position(fields):
    return ET.fromstring("<invstOrSec xmlns='urn:sec:nport'><name>Issuer</name>"
                         "<valUSD>10</valUSD>" + fields + "</invstOrSec>")


class PositionIdentifierTests(unittest.TestCase):
    def test_actual_source_shape_and_zero_placeholder(self):
        row = parse_position(position(
            '<cusip>000000000</cusip><identifiers><isin value="GB00BMBVGQ36"/>'
            '</identifiers><currencyConditional curCd="GBP"/>'))
        self.assertIsNone(row["cusip"])
        self.assertEqual(row["isin"], "GB00BMBVGQ36")
        self.assertEqual(row["currency_code"], "GBP")
        self.assertEqual(row["reported_value_usd"], 10)

    def test_direct_legacy_and_matching_duplicates(self):
        row = parse_position(position(
            '<cusip>123456789</cusip><isin>US1234567890</isin>'
            '<identifiers><isin value="US1234567890"/></identifiers>'
            '<curCd>USD</curCd><currencyConditional curCd="USD"/>'))
        self.assertEqual((row["cusip"], row["isin"], row["currency_code"]),
                         ("123456789", "US1234567890", "USD"))

    def test_conflicts_and_nested_leg_never_select_identity(self):
        row = parse_position(position(
            '<cusip>123456789</cusip><cusip>987654321</cusip>'
            '<identifiers><isin value="US1234567890">GB00BMBVGQ36</isin></identifiers>'
            '<curCd>USD</curCd><currencyConditional curCd="GBP"/>'
            '<derivative><isin>JP3407200009</isin><curCd>JPY</curCd></derivative>'))
        self.assertEqual((row["cusip"], row["isin"], row["currency_code"]),
                         (None, "", None))
        nested = parse_position(position(
            '<derivative><cusip>123456789</cusip><identifiers>'
            '<isin value="JP3407200009"/></identifiers>'
            '<currencyConditional curCd="JPY"/></derivative>'))
        self.assertEqual((nested["cusip"], nested["isin"], nested["currency_code"]),
                         (None, "", None))

    def test_regular_and_stream_parser_agree(self):
        raw = b'''<edgarSubmission xmlns="urn:sec:nport"><genInfo>
          <seriesId>S000000001</seriesId><seriesName>Fixture</seriesName>
          <repPdDate>2026-10-31</repPdDate></genInfo><fundInfo><totAssets>100</totAssets>
          </fundInfo><invstOrSecs><invstOrSec><name>Issuer</name><valUSD>10</valUSD>
          <cusip>000000000</cusip><identifiers><isin value="JP3407200009"/></identifiers>
          <currencyConditional curCd="JPY"/></invstOrSec></invstOrSecs></edgarSubmission>'''
        regular = parse(raw, "fixture")
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "primary.xml"
            path.write_bytes(raw)
            streamed = parse_xml(path, "2025-09-30")
        self.assertEqual(regular["holdings"], streamed["holdings"])
        self.assertEqual(regular["holdings"][0]["isin"], "JP3407200009")
        self.assertEqual(regular["holdings"][0]["currency_code"], "JPY")
        self.assertEqual(regular["report_date"], streamed["report_date"])


if __name__ == "__main__":
    unittest.main()
