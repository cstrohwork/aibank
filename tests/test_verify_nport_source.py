from contextlib import redirect_stderr, redirect_stdout
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from verify_nport_source import main, verify_positions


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

    def test_checks_direct_isin_attributes_and_legacy_text(self):
        isin = "US49271V1008"
        self.doc["holdings"][0]["isin"] = isin
        for field in (b'<isin value="US49271V1008"/>', b"<isin>US49271V1008</isin>"):
            with self.subTest(field=field):
                xml = self.with_position_isin(field)
                result = verify_positions(xml, self.doc, self.cusips, verify_isins=True)
                self.assertEqual(result["verified_position_isins"], [(1, isin)])
                self.assertEqual(result["scoped_position_counts"], {"037833100": 0, "49271V100": 1})

    def test_detects_a_dropped_or_replaced_normalized_isin(self):
        xml = self.with_position_isin(b'<isin value="US49271V1008"/>')
        self.assertNotIn("verified_position_isins", verify_positions(xml, self.doc, self.cusips))
        for value in ("", "US0378331005"):
            with self.subTest(value=value):
                self.doc["holdings"][0]["isin"] = value
                with self.assertRaisesRegex(ValueError, r"ISIN differs at source rows \[1\]"):
                    verify_positions(xml, self.doc, self.cusips, verify_isins=True)

    def test_does_not_use_a_derivative_leg_or_synthesize_an_isin(self):
        nested = b'<derivativeInfo><identifiers><isin value="US49271V1008"/></identifiers></derivativeInfo>'
        xml = XML.replace(b"<balance>10.25000000", nested + b"<balance>10.25000000")
        result = verify_positions(xml, self.doc, self.cusips, verify_isins=True)
        self.assertEqual(result["verified_position_isins"], [(1, None)])
        self.doc["holdings"][0]["isin"] = "US49271V1008"
        with self.assertRaisesRegex(ValueError, "ISIN differs"):
            verify_positions(xml, self.doc, self.cusips, verify_isins=True)

    def test_rejects_conflicts_duplicates_and_invalid_direct_identifiers(self):
        for field in (
            b'<isin value="US49271V1008">US0378331005</isin>',
            b'<isin value="US49271V1008"/><isin value="US49271V1008"/>',
            b'<isin value="US49271V1009"/>',
            b'<isin value="US0378331005"/>',
        ):
            with self.subTest(field=field):
                xml = self.with_position_isin(field)
                with self.assertRaisesRegex(ValueError, "direct SEC ISIN"):
                    verify_positions(xml, self.doc, self.cusips, verify_isins=True)

    @staticmethod
    def with_position_isin(field):
        return XML.replace(b"<balance>10.25000000",
                           b"<identifiers>" + field + b"</identifiers><balance>10.25000000")

    def amendment_fixture(self, marker=None):
        predecessor = "0000036405-26-000654"
        if marker is None:
            marker = f"<accessionNumber>{predecessor}</accessionNumber>".encode()
        xml = XML.replace(b"<submissionType>NPORT-P</submissionType>",
                          b"<submissionType>NPORT-P/A</submissionType>" + marker)
        doc = dict(self.doc, form="NPORT-P/A", filing_date="2026-11-20")
        submission = (
            f"<SEC-DOCUMENT>{doc['accession']}.txt : 20261120\r\n"
            f"<SEC-HEADER>{doc['accession']}.hdr.sgml : 20261120\r\n"
            f"ACCESSION NUMBER:\t{doc['accession']}\r\nCONFORMED SUBMISSION TYPE:\tNPORT-P/A\r\n"
            "PUBLIC DOCUMENT COUNT:\t1\r\nFILED AS OF DATE:\t20261120\r\n</SEC-HEADER>\r\n"
            "<DOCUMENT>\r\n<TYPE>NPORT-P/A\r\n<FILENAME>primary_doc.xml\r\n<TEXT>\r\n<XML>\r\n"
        ).encode() + xml + b"\r\n</XML>\r\n</TEXT>\r\n</DOCUMENT>\r\n</SEC-DOCUMENT>\r\n"
        return xml, doc, submission, predecessor

    def test_binds_exact_child_submission_and_predecessor(self):
        xml, doc, raw, predecessor = self.amendment_fixture()
        proof = verify_positions(xml, doc, self.cusips, submission=raw, expected_predecessor=predecessor)
        self.assertEqual(proof["accession"], doc["accession"])
        self.assertEqual(proof["verified_predecessor_accession"], predecessor)
        self.assertEqual(proof["verified_source_rows"], [1])
        self.assertNotIn("verified_predecessor_accession", verify_positions(xml, doc, self.cusips))
        exhibit = b"<DOCUMENT>\n<TYPE>NPORT-EX\n<TEXT>Supporting exhibit only.\n</TEXT>\n</DOCUMENT>\n"
        with_exhibit = raw.replace(b"PUBLIC DOCUMENT COUNT:\t1", b"PUBLIC DOCUMENT COUNT:\t2")
        with_exhibit = with_exhibit.replace(b"</SEC-DOCUMENT>", exhibit + b"</SEC-DOCUMENT>")
        same = verify_positions(xml, doc, self.cusips, submission=with_exhibit, expected_predecessor=predecessor)
        self.assertEqual(same, proof)

    def test_rejects_mismatched_submission_even_if_positions_match(self):
        xml, doc, raw, predecessor = self.amendment_fixture()
        cases = (
            (raw.replace(doc["accession"].encode(), b"0000036405-26-000658"), "header differs"),
            (raw.replace(b"20261120", b"20261121"), "header differs"),
            (raw.replace(b"1234.567890", b"1234.567891"), "primary XML does not match"),
            (raw.replace(b"<TYPE>NPORT-P/A", b"<TYPE>NPORT-P"), "unique N-PORT amendment document"),
            (raw.replace(b"</SEC-HEADER>", b"<DOCUMENT></SEC-HEADER>"), "complete SEC submission header"),
            (raw + raw[raw.index(b"<DOCUMENT>"):], "envelope|document"),
        )
        for other, error in cases:
            with self.subTest(error=error):
                with self.assertRaisesRegex(ValueError, error):
                    verify_positions(xml, doc, self.cusips, submission=other, expected_predecessor=predecessor)

    def test_rejects_truncated_or_unconsumed_submission_bytes(self):
        xml, doc, raw, predecessor = self.amendment_fixture()
        closing = b"</SEC-DOCUMENT>"
        no_xml = b"<DOCUMENT>\n<TYPE>NPORT-P/A\n<TEXT>No XML was filed here.\n</TEXT>\n</DOCUMENT>\n"
        extra = (
            (raw.replace(closing, b""), "envelope"),
            (raw + b"unexpected tail", "trailing content"),
            (raw.replace(closing, no_xml + closing), "unique N-PORT amendment document"),
            (raw.replace(closing, no_xml.replace(b"<TYPE>NPORT-P/A", b"<TYPE>nport-p/a") + closing),
             "unique N-PORT amendment document"),
            (raw.replace(b"<TYPE>NPORT-P/A", b"<TYPE>NPORT-P/A\r\n<type>nport-p/a"),
             "unique type or text block"),
            (raw.replace(closing, no_xml.replace(b"</DOCUMENT>\n", b"") + closing), "envelope|document"),
            (raw.replace(b"</TEXT>", b""), "document text is incomplete"),
            (raw.replace(b"</SEC-HEADER>", no_xml + b"</SEC-HEADER>"), "nested envelope tags"),
            (raw.replace(b"</SEC-HEADER>", no_xml.lower() + b"</SEC-HEADER>"), "nested envelope tags"),
            (raw.replace(b"</SEC-HEADER>", b"\t  <DoCuMeNt>\n</SEC-HEADER>"), "nested envelope tags"),
        )
        for invalid, error in extra:
            with self.subTest(error=error):
                with self.assertRaisesRegex(ValueError, error):
                    verify_positions(xml, doc, self.cusips, submission=invalid, expected_predecessor=predecessor)

    def test_binds_declared_count_to_all_complete_documents(self):
        xml, doc, raw, predecessor = self.amendment_fixture()
        count = b"PUBLIC DOCUMENT COUNT:\t1\r\n"
        for invalid in (
            b"", b"PUBLIC DOCUMENT COUNT:\t2\r\n", b"PUBLIC DOCUMENT COUNT:\t0\r\n",
            b"PUBLIC DOCUMENT COUNT:\t+1\r\n", b"PUBLIC DOCUMENT COUNT:\tX\r\n",
            count + count, count + b"\tPublic Document Count:\t2\r\n",
        ):
            with self.subTest(invalid=invalid):
                with self.assertRaisesRegex(ValueError, "public document count"):
                    verify_positions(xml, doc, self.cusips, submission=raw.replace(count, invalid),
                                     expected_predecessor=predecessor)

    def test_rejects_missing_nested_duplicate_and_wrong_predecessors(self):
        tag = b"<accessionNumber>0000036405-26-000654</accessionNumber>"
        for marker in (b"", b"<filerInfo>" + tag + b"</filerInfo>", tag + tag,
                       tag.replace(b"000654", b"000655")):
            with self.subTest(marker=marker):
                xml, doc, raw, predecessor = self.amendment_fixture(marker)
                with self.assertRaisesRegex(ValueError, "predecessor differs"):
                    verify_positions(xml, doc, self.cusips, submission=raw, expected_predecessor=predecessor)
        xml, doc, raw, predecessor = self.amendment_fixture()
        with self.assertRaisesRegex(ValueError, "distinct predecessor"):
            verify_positions(xml, doc, self.cusips, submission=raw, expected_predecessor=doc["accession"])
        with self.assertRaisesRegex(ValueError, "together"):
            verify_positions(xml, doc, self.cusips, expected_predecessor=predecessor)

    def test_cli_requires_the_complete_submission_digest(self):
        xml, doc, raw, predecessor = self.amendment_fixture()
        def digest(content):
            return hashlib.sha256(content).hexdigest()

        with TemporaryDirectory() as temp:
            xml_path = Path(temp) / "primary_doc.xml"
            normalized = Path(temp) / (doc["accession"] + ".json.gz")
            raw_path = Path(temp) / "submission.txt"
            doc_bytes = json.dumps(doc).encode()
            xml_path.write_bytes(xml)
            normalized.write_bytes(gzip.compress(doc_bytes))
            raw_path.write_bytes(raw)
            args = ["verify_nport_source", str(xml_path), digest(xml), str(normalized), digest(doc_bytes),
                    "--cusip", "49271V100", "--expected-predecessor", predecessor,
                    "--complete-submission", str(raw_path)]
            with patch.object(sys, "argv", args + [digest(raw)]), redirect_stdout(io.StringIO()) as out:
                main()
            proof = json.loads(out.getvalue())
            self.assertEqual(proof["complete_submission_sha256"], digest(raw))
            self.assertEqual(proof["verified_predecessor_accession"], predecessor)
            with patch.object(sys, "argv", args + ["0" * 64]), redirect_stderr(io.StringIO()) as out:
                with self.assertRaises(SystemExit):
                    main()
            self.assertIn("complete SEC submission checksum differs", out.getvalue())

    def test_rejects_a_truncated_archive(self):
        self.doc["holdings"].pop()
        with self.assertRaisesRegex(ValueError, "position count differs"):
            verify_positions(XML, self.doc, self.cusips)


if __name__ == "__main__":
    unittest.main()
