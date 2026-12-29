import argparse
import importlib.util
import json
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "international_ownership_stage", ROOT / "scripts" / "international_ownership_stage.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
SPEC.loader.exec_module(MODULE)


TR1_TEXT = """TR-1: Standard form for notification of major holdings
 NOTIFICATION OF MAJOR HOLDINGS
 1a. Identity of the issuer or the underlying issuer
 of existing shares to which voting rights are at-                         UPLAND RESOURCES LIMITED
 tached ii:
 3. Details of person subject to the notification obligation iv
 Name                                                           Mohamad Norza Bin Zakaria
 5. Date on which the threshold was crossed or
                                                                05 June 2024
 reached vi:
 6. Date on which issuer notified (DD/MM/YYYY):                 06/06/2024
 Resulting situation
 on the date on which
 threshold was
                          14.04                    0                           14.04                 186,280,535
 crossed or reached
 A: Voting rights attached to shares
 JE00BJXN4P16               186,280,535                 0                      14.04                    0
"""


def write_minimal_xlsx(path: Path, extra_rows=None):
    content_types = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
 <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
 <Default Extension="xml" ContentType="application/xml"/>
 <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
 <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
</Types>"""
    relationships = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
 <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""
    workbook = """<?xml version="1.0" encoding="UTF-8"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
 <sheets><sheet name="Listed Equity" sheetId="1" r:id="rId1"/></sheets>
</workbook>"""
    workbook_rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
 <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
</Relationships>"""
    rows = [
        ["Holding name", "ISIN", "Shares", "Market value", "Currency", "Investment manager", "Portfolio weight"],
        ["Example plc", "GB0000000009", "100", "1250.50", "GBP", "Example Manager", "1.25"],
        ["Example plc", "GB0000000009", "100", "1250.50", "GBP", "Example Manager", "1.25"],
        ["Unidentified asset", "", "7", "10", "GBP", "Example Manager", "0.01"],
    ]
    rows.extend(extra_rows or [])
    xml_rows = []
    for ridx, row in enumerate(rows, 1):
        cells = []
        for cidx, value in enumerate(row):
            ref = chr(65 + cidx) + str(ridx)
            cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{value}</t></is></c>')
        xml_rows.append(f'<row r="{ridx}">{"".join(cells)}</row>')
    sheet = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(xml_rows)}</sheetData></worksheet>'
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", relationships)
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        archive.writestr("xl/worksheets/sheet1.xml", sheet)


class InternationalOwnershipStageTests(unittest.TestCase):
    def replay_fixture(self, tmp):
        workbook = Path(tmp) / "holdings.xlsx"
        write_minimal_xlsx(workbook)
        return argparse.Namespace(
            input_xlsx=str(workbook), output_root=str(Path(tmp) / "out"),
            source_url="https://example.gov.uk/holdings.xlsx",
            source_record_id="test-2026-06-30", as_of="2026-06-30",
            publication_date="2026-09-18", retrieved_at="2026-12-22T23:00:00Z",
        )

    def create_legacy_eapf_fixture(self, args):
        # Synthetic pre-existing v1 fixture only. The public EAPF adapter must
        # never call finalized_bundle to create a fresh generic workbook stage.
        raw, document, positions, entities, securities, quarantines, retrieved = MODULE._legacy_eapf_payload(args)
        return MODULE.finalized_bundle(
            Path(args.output_root), MODULE.EAPF_SOURCE, raw, ".xlsx", document,
            positions, entities, securities, quarantines, retrieved,
        )

    def test_fresh_eapf_generic_stage_fails_closed_before_parser_or_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = self.replay_fixture(tmp)
            with patch.object(MODULE, "parse_eapf_workbook", side_effect=AssertionError("must not parse fresh XLSX")):
                with self.assertRaisesRegex(MODULE.StageError, "legacy replay only"):
                    MODULE.stage_eapf(args)
            self.assertFalse(Path(args.output_root).exists())

    def test_replay_preserves_first_retrieval_and_all_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = self.replay_fixture(tmp)
            d = self.create_legacy_eapf_fixture(args)
            first = {p.name: p.read_bytes() for p in d.iterdir()}
            args.retrieved_at = "2026-12-23T00:00:00Z"
            self.assertEqual(MODULE.stage_eapf(args), d)
            self.assertEqual(first, {p.name: p.read_bytes() for p in d.iterdir()})

    def test_pinned_replay_preserves_original_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = self.replay_fixture(tmp)
            d = self.create_legacy_eapf_fixture(args)
            original = {p.name: p.read_bytes() for p in d.iterdir()}
            args.expected_manifest_sha256 = MODULE.sha256_bytes(original["manifest.json"])
            args.retrieved_at = "2026-12-23T00:00:00Z"
            self.assertEqual(MODULE.stage_eapf(args), d)
            self.assertEqual(original, {p.name: p.read_bytes() for p in d.iterdir()})

    def test_pinned_replay_rejects_jointly_rehashed_retrieval_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = self.replay_fixture(tmp)
            d = self.create_legacy_eapf_fixture(args)
            manifest_path = d / "manifest.json"
            args.expected_manifest_sha256 = MODULE.sha256_bytes(manifest_path.read_bytes())
            manifest = json.loads(manifest_path.read_text())
            new_time = manifest["retrieved_at"].replace("23:00:00", "22:00:00")
            doc_path = d / "source_documents.jsonl"
            changed = doc_path.read_bytes().replace(manifest["retrieved_at"].encode(), new_time.encode())
            self.assertNotEqual(changed, doc_path.read_bytes())
            self.assertEqual(len(changed), doc_path.stat().st_size)
            doc_path.write_bytes(changed)
            manifest["retrieved_at"] = new_time
            manifest["files"]["source_documents.jsonl"]["sha256"] = MODULE.sha256_bytes(changed)
            manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
            modified = {p.name: p.read_bytes() for p in d.iterdir()}
            args.retrieved_at = "2026-12-23T00:00:00Z"
            with self.assertRaises(MODULE.StageError):
                MODULE.stage_eapf(args)
            self.assertEqual(modified, {p.name: p.read_bytes() for p in d.iterdir()})

    def test_pinned_replay_rejects_wrong_or_malformed_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = self.replay_fixture(tmp)
            d = self.create_legacy_eapf_fixture(args)
            original = {p.name: p.read_bytes() for p in d.iterdir()}
            for pin in ("0" * 64, "not-a-digest", ""):
                with self.subTest(pin=pin):
                    args.expected_manifest_sha256 = pin
                    with self.assertRaises(MODULE.StageError):
                        MODULE.stage_eapf(args)
            self.assertEqual(original, {p.name: p.read_bytes() for p in d.iterdir()})

    def test_pinned_replay_cannot_create_missing_vintage(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = self.replay_fixture(tmp)
            args.expected_manifest_sha256 = "0" * 64
            with self.assertRaises(MODULE.StageError):
                MODULE.stage_eapf(args)
            self.assertFalse(Path(args.output_root).exists())

    def test_all_stage_cli_commands_accept_independent_manifest_pin(self):
        pin = "a" * 64
        for command in ("fca-tr1", "fca-tr1-html", "eapf-xlsx", "afm-csv"):
            argv = [command, "input", "output", "--source-url", "https://example.com",
                    "--source-record-id", "record", "--expected-manifest-sha256", pin]
            if command == "eapf-xlsx":
                argv += ["--as-of", "2026-06-30"]
            self.assertEqual(MODULE.parser().parse_args(argv).expected_manifest_sha256, pin)

    def test_replay_holds_same_length_modified_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = self.replay_fixture(tmp)
            d = self.create_legacy_eapf_fixture(args)
            p = d / "positions.jsonl"
            changed = p.read_bytes().replace(b"1250.50", b"2250.50")
            self.assertNotEqual(changed, p.read_bytes())
            p.write_bytes(changed)
            with self.assertRaises(MODULE.StageError):
                MODULE.stage_eapf(args)
            self.assertEqual(p.read_bytes(), changed)

    def test_replay_holds_missing_payload_without_recreating_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = self.replay_fixture(tmp)
            d = self.create_legacy_eapf_fixture(args)
            (d / "entities.jsonl").unlink()
            with self.assertRaises(MODULE.StageError):
                MODULE.stage_eapf(args)
            self.assertFalse((d / "entities.jsonl").exists())

    def test_replay_holds_changed_reported_portfolio_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = self.replay_fixture(tmp)
            d = self.create_legacy_eapf_fixture(args)
            original = (d / "positions.jsonl").read_bytes()
            args.as_of = "2026-09-30"
            with self.assertRaises(MODULE.StageError):
                MODULE.stage_eapf(args)
            self.assertEqual((d / "positions.jsonl").read_bytes(), original)

    def test_replay_holds_rehashed_payload_even_if_manifest_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = self.replay_fixture(tmp)
            d = self.create_legacy_eapf_fixture(args)
            p = d / "positions.jsonl"
            data = p.read_bytes().replace(b"1250.50", b"2250.50")
            self.assertNotEqual(data, p.read_bytes())
            p.write_bytes(data)
            m = d / "manifest.json"
            doc = json.loads(m.read_text())
            doc["files"]["positions.jsonl"]["sha256"] = MODULE.sha256_bytes(data)
            m.write_text(json.dumps(doc))
            with self.assertRaises(MODULE.StageError):
                MODULE.stage_eapf(args)
            self.assertEqual(p.read_bytes(), data)

    def test_parses_real_fca_tr1_shape_without_inferred_dates(self):
        row = MODULE.parse_fca_tr1_text(TR1_TEXT)
        self.assertEqual(row["issuer_name"], "UPLAND RESOURCES LIMITED")
        self.assertEqual(row["notifier_name"], "Mohamad Norza Bin Zakaria")
        self.assertEqual(row["portfolio_as_of_date"], "2024-06-05")
        self.assertEqual(row["issuer_notified_date"], "2024-06-06")
        self.assertEqual(row["isin"], "JE00BJXN4P16")
        self.assertEqual(row["total_voting_rights"], "186280535")
        self.assertEqual(row["total_voting_pct"], "14.04")

    def test_parses_current_fca_rns_html_without_inventing_direct_split(self):
        fixture = b"""<html><body>
<p>London Stock Exchange Group PLC</p><p>08 December 2026</p>
<h1>TR-1: Standard form for notification of major holdings</h1>
<p>1. Issuer Details</p><p>ISIN</p><p>GB00B0SWJX34</p>
<p>Issuer Name</p><p>LONDON STOCK EXCHANGE GROUP PLC</p>
<p>3. Details of person subject to the notification obligation</p>
<p>Name</p><p>BlackRock, Inc.</p>
<p>5. Date on which the threshold was crossed or reached</p><p>04-Dec-2026</p>
<p>6. Date on which Issuer notified</p><p>07-Dec-2026</p>
<p>Resulting situation on the date on which threshold was crossed or reached</p>
<p>5.050000</p><p>2.790000</p><p>7.840000</p><p>37577278</p>
<p>Class/Type of shares ISIN code(if possible)</p><p>GB00B0SWJX34</p>
<p>24138668</p><p>5.050000</p><p>Sub Total 8.A</p>
</body></html>"""
        with self.assertRaisesRegex(MODULE.AmbiguousShareClass, "mismatch"):
            MODULE.parse_fca_tr1_html(fixture.replace(b"GB00B0SWJX34", b"JE00BJXN4P16", 1))
        with self.assertRaisesRegex(MODULE.AmbiguousShareClass, "exactly one"):
            MODULE.parse_fca_tr1_html(fixture.replace(b"<p>Sub Total 8.A", b"<p>JE00BJXN4P16</p><p>100</p><p>1</p><p>Sub Total 8.A"))
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "ambiguous.html"
            source.write_bytes(fixture.replace(b"GB00B0SWJX34", b"JE00BJXN4P16", 1))
            output = MODULE.stage_fca_html(argparse.Namespace(
                input_html=str(source), output_root=str(Path(tmp) / "out"),
                source_url="https://example.gov.uk/tr1", source_record_id="test",
                publication_date=None, latest_amendment_date=None,
                retrieved_at="2026-12-23T00:00:00Z"))
            manifest = json.loads((output / "manifest.json").read_text())
            self.assertEqual(manifest["counts"]["positions"], 0)
            self.assertEqual(manifest["counts"]["quarantined"], 1)
            self.assertEqual((output / "source.html").read_bytes(), source.read_bytes())
            self.assertEqual(manifest["schema_version"], MODULE.THRESHOLD_SCHEMA_VERSION)
            source.write_bytes(fixture)
            args = argparse.Namespace(
                input_html=str(source), output_root=str(Path(tmp) / "typed"),
                source_url="https://example.gov.uk/tr1", source_record_id="test-valid",
                publication_date=None, latest_amendment_date="2026-12-09",
                retrieved_at="2026-12-23T00:00:00Z")
            out = MODULE.stage_fca_html(args)
            original = {p.name: p.read_bytes() for p in out.iterdir()}
            doc = json.loads(original["source_documents.jsonl"])
            pos = json.loads(original["positions.jsonl"])
            self.assertEqual(json.loads(original["manifest.json"])["schema_version"], MODULE.THRESHOLD_SCHEMA_VERSION)
            for item in (doc, pos):
                self.assertIsNone(item["portfolio_as_of_date"])
                self.assertIsNone(item["original_public_filing_date"])
                self.assertIsNone(item["latest_position_specific_amendment_date"])
                self.assertEqual(item["threshold_crossing_date"], "2026-12-04")
                self.assertEqual(item["issuer_notified_date"], "2026-12-07")
                self.assertEqual(item["source_document_publication_date"], "2026-12-08")
                self.assertEqual(item["supplied_position_amendment_date_unverified"], "2026-12-09")
                self.assertFalse(item["canonical_eligible"])
            self.assertIsNone(pos["effective_or_transaction_date"])
            self.assertIsNone(pos["trade_date"])
            self.assertIsNone(pos["shares"])
            self.assertEqual(pos["attached_voting_rights"], "24138668")
            self.assertEqual(pos["total_voting_rights"], "37577278")
            self.assertIn("withheld", pos["aggregation_eligibility"])
            args.expected_manifest_sha256 = MODULE.sha256_bytes(original["manifest.json"])
            args.retrieved_at = "2026-12-24T00:00:00Z"
            self.assertEqual(MODULE.stage_fca_html(args), out)
            self.assertEqual(original, {p.name: p.read_bytes() for p in out.iterdir()})

            # A current-document date conflict may not be silently resolved or
            # promoted to first disclosure. Preserve both actual claims.
            args.expected_manifest_sha256 = None
            args.output_root = str(Path(tmp) / "conflict")
            args.publication_date = "2026-12-10"
            conflict = MODULE.stage_fca_html(args)
            conflict_doc = json.loads((conflict / "source_documents.jsonl").read_text())
            self.assertEqual(conflict_doc["reported_document_publication_date"], "2026-12-08")
            self.assertEqual(conflict_doc["supplied_document_publication_date"], "2026-12-10")
            self.assertIsNone(conflict_doc["source_document_publication_date"])
            self.assertIsNone(conflict_doc["original_public_filing_date"])
            self.assertEqual(conflict_doc["document_publication_date_status"], "conflicting_reported_and_supplied_dates_held")

            # Build the historical v1 bytes using the unchanged legacy parser
            # and writer, then verify actual replay path never rewrites them.
            args.output_root = str(Path(tmp) / "legacy")
            args.publication_date = None
            with patch.object(MODULE, "THRESHOLD_SCHEMA_VERSION", MODULE.SCHEMA_VERSION), patch.object(MODULE, "type_threshold_stage"):
                legacy = MODULE.stage_fca_html(args)
            old = {p.name: p.read_bytes() for p in legacy.iterdir()}
            self.assertEqual(json.loads(old["manifest.json"])["schema_version"], MODULE.SCHEMA_VERSION)
            self.assertEqual(json.loads(old["positions.jsonl"])["portfolio_as_of_date"], "2026-12-04")
            args.expected_manifest_sha256 = MODULE.sha256_bytes(old["manifest.json"])
            args.retrieved_at = "2026-12-25T00:00:00Z"
            self.assertEqual(MODULE.stage_fca_html(args), legacy)
            self.assertEqual(old, {p.name: p.read_bytes() for p in legacy.iterdir()})
        row = MODULE.parse_fca_tr1_html(fixture)
        self.assertEqual(row["notifier_name"], "BlackRock, Inc.")
        self.assertEqual(row["portfolio_as_of_date"], "2026-12-04")
        self.assertEqual(row["document_publication_date"], "2026-12-08")
        self.assertEqual(row["attached_voting_rights"], "24138668")
        self.assertEqual(row["total_voting_rights"], "37577278")
        self.assertIsNone(row["direct_voting_rights"])

    def test_eapf_workbook_quarantines_duplicates_and_missing_identifiers(self):
        with tempfile.TemporaryDirectory() as tmp:
            workbook = Path(tmp) / "holdings.xlsx"
            write_minimal_xlsx(workbook)
            positions, entities, securities, quarantine = MODULE.parse_eapf_workbook(
                workbook, "source:test", "2026-06-30"
            )
        self.assertEqual(len(positions), 1)
        self.assertEqual(len(securities), 1)
        self.assertEqual(len(entities), 2)
        self.assertEqual({item["reason"] for item in quarantine}, {
            "exact_source_duplicate_held_out", "missing_security_identifier"
        })
        self.assertEqual(positions[0]["native_currency"], "GBP")
        self.assertEqual(positions[0]["portfolio_as_of_date"], "2026-06-30")
        self.assertIsNone(positions[0]["trade_date"])
        self.assertEqual(
            positions[0]["aggregation_eligibility"],
            "direct_asset_owner_only_no_manager_or_parent_rollup",
        )

    def test_eapf_stage_verifies_legacy_checksum_addressed_idempotent_handoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            workbook = Path(tmp) / "holdings.xlsx"
            output = Path(tmp) / "out"
            write_minimal_xlsx(workbook)
            args = argparse.Namespace(
                input_xlsx=str(workbook), output_root=str(output),
                source_url="https://example.gov.uk/holdings.xlsx",
                source_record_id="eapf-2026-06-30", as_of="2026-06-30",
                publication_date="2026-09-18", retrieved_at="2026-12-22T23:00:00Z",
            )
            first = self.create_legacy_eapf_fixture(args)
            second = self.create_legacy_eapf_fixture(args)
            manifest = json.loads((first / "manifest.json").read_text())
            source = json.loads((first / "source_documents.jsonl").read_text())
            position = json.loads((first / "positions.jsonl").read_text())
        self.assertEqual(first, second)
        self.assertEqual(manifest["counts"]["positions"], 1)
        self.assertEqual(manifest["counts"]["quarantined"], 2)
        self.assertFalse(manifest["canonical_merge_performed"])
        self.assertEqual(source["license_status"], "permitted_open_government_licence_v3")
        self.assertEqual(source["portfolio_as_of_date"], "2026-06-30")
        self.assertEqual(source["original_public_filing_date"], "2026-09-18")
        self.assertEqual(position["original_public_filing_date"], "2026-09-18")
        self.assertIsNone(position["latest_position_specific_amendment_date"])

    def test_eapf_html_block_is_not_misrepresented_as_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            blocked = Path(tmp) / "holdings.xlsx"
            blocked.write_text("<html><body>access denied</body></html>")
            args = argparse.Namespace(
                input_xlsx=str(blocked), output_root=str(Path(tmp) / "out"),
                source_url="https://example.gov.uk/holdings.xlsx",
                source_record_id="blocked", as_of="2026-06-30",
                publication_date=None, retrieved_at=None,
            )
            with self.assertRaisesRegex(MODULE.StageError, "returned HTML"):
                MODULE.stage_eapf(args)

    def test_eapf_header_preserves_disclosed_gbp_and_percent_units(self):
        row = [
            "ISIN", "Issuer", "Quantity", "Market Value (£)", "% of Pension Fund"
        ]
        mapping = {
            "isin": 0, "name": 1, "shares": 2, "market_value": 3, "weight": 4
        }
        self.assertEqual(MODULE.disclosed_currency_from_headers(row, mapping), "GBP")
        self.assertEqual(MODULE.portfolio_weight_multiplier(row, mapping), MODULE.Decimal("100"))

    def test_gbp_header_word_boundary(self):
        self.assertEqual(MODULE.disclosed_currency_from_headers(["Market Value (GBP)"], {"market_value": 0}), "GBP")
        self.assertIsNone(MODULE.disclosed_currency_from_headers(["Market Value (GBPX)"], {"market_value": 0}))

    def test_distinct_values_not_discarded_and_invalid_checksum_quarantined(self):
        with tempfile.TemporaryDirectory() as tmp:
            workbook = Path(tmp) / "holdings.xlsx"
            write_minimal_xlsx(workbook, [
                ["Example plc", "GB0000000009", "100", "1300", "GBP", "Example Manager", "1.30"],
                ["Example plc", "GB0000000009", "100", "1300", "GBP", "Example Manager", "1.31"],
                ["Invalid checksum", "GB0000000001", "100", "1300", "GBP", "Example Manager", "1.30"],
            ])
            positions, _, _, quarantines = MODULE.parse_eapf_workbook(workbook, "source:test", "2026-06-30")
        self.assertEqual(len(positions), 3)
        self.assertEqual({p["pct_portfolio"] for p in positions}, {"1.25", "1.30", "1.31"})
        self.assertEqual(len({p["position_id"] for p in positions}), 3)
        self.assertTrue(all(p["aggregation_eligibility"].startswith("withheld_pending") for p in positions))
        self.assertEqual({q["reason"] for q in quarantines}, {"exact_source_duplicate_held_out", "missing_security_identifier", "invalid_reported_isin"})

    def test_multiple_pdf_classes_are_rejected(self):
        with self.assertRaisesRegex(MODULE.AmbiguousShareClass, "multiple share-class"):
            MODULE.parse_fca_tr1_text(TR1_TEXT + "\nGB00B0SWJX34 100 0 1.0 0\n")

    def test_invalid_dates_and_isins_fail_closed(self):
        with self.assertRaises(MODULE.StageError):
            MODULE.iso_date("06/30/2026", field="as_of", required=True)
        bad = TR1_TEXT.replace("JE00BJXN4P16", "NOT-AN-ISIN")
        with self.assertRaisesRegex(MODULE.StageError, "share-class"):
            MODULE.parse_fca_tr1_text(bad)

    def test_afm_threshold_components_are_idempotent_and_not_parent_rolled(self):
        headers = list(MODULE.AFM_HEADERS)
        # Use the regulator's published column order rather than set order.
        headers = [
            "Datum meldingsplicht", "Uitgevende instelling", "Meldingsplichtige", "Kvk-nr",
            "Plaats", "Soort aandeel", "Kapitaalbelang", "Stemrecht",
            "Wijze van beschikken", "Aantal aandelen", "Aantal stemmen",
            "Aantal equivalente aandelen", "Soort aandeel ENG", "Toelichting",
            "Soort aandeel procentuele verdeling", "Totale deelneming",
            "Rechtstreeks reëel", "Rechtstreeks potentieel", "Middellijk reëel",
            "Middellijk potentieel", "Totaal kapitaalbelang", "Rechtstreeks", "Middellijk",
        ]
        current = {
            "Datum meldingsplicht": "2026-12-21 00:00:00",
            "Uitgevende instelling": "Example N.V.",
            "Meldingsplichtige": "Example Group plc",
            "Kvk-nr": "12345678",
            "Plaats": "Amsterdam",
            "Soort aandeel": "Gewoon aandeel",
            "Kapitaalbelang": "Reëel",
            "Stemrecht": "Reëel",
            "Wijze van beschikken": "Middellijk<BR>(Example Manager Ltd)",
            "Aantal aandelen": "2049560.00000",
            "Aantal stemmen": "2049560.00000",
            "Aantal equivalente aandelen": "",
            "Soort aandeel ENG": "Ordinary share",
            "Toelichting": "",
            "Soort aandeel procentuele verdeling": "Kapitaalbelang",
            "Totale deelneming": "4,91 %",
            "Rechtstreeks reëel": "0,00 %",
            "Rechtstreeks potentieel": "0,00 %",
            "Middellijk reëel": "4,91 %",
            "Middellijk potentieel": "0,00 %",
            "Totaal kapitaalbelang": "",
            "Rechtstreeks": "",
            "Middellijk": "",
        }
        old = dict(current, **{"Datum meldingsplicht": "2025-12-31 00:00:00"})
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "afm.csv"
            with csv_path.open("w", encoding="cp1252", newline="") as handle:
                writer = MODULE.csv.DictWriter(handle, fieldnames=headers, delimiter=";", quoting=MODULE.csv.QUOTE_ALL)
                writer.writeheader()
                writer.writerow(current)
                writer.writerow(current)
                writer.writerow(old)
                handle.write("\"Disclaimer CSV\"\r\n\"Datum laatste update 23 Dec 2026\"\r\n")
            args = argparse.Namespace(
                input_csv=str(csv_path), output_root=str(Path(tmp) / "out"),
                source_url="https://www.afm.nl/export.aspx?format=csv&type=test",
                source_record_id="afm-full-2026-12-23", since="2026-01-01",
                retrieved_at="2026-12-23T06:36:47Z",
            )
            first = MODULE.stage_afm(args)
            second = MODULE.stage_afm(args)
            manifest = json.loads((first / "manifest.json").read_text())
            source = json.loads((first / "source_documents.jsonl").read_text())
            position = json.loads((first / "positions.jsonl").read_text())
            quarantine = json.loads((first / "quarantine.jsonl").read_text())
        self.assertEqual(first, second)
        self.assertEqual(manifest["counts"]["positions"], 1)
        self.assertEqual(manifest["counts"]["quarantined"], 1)
        self.assertEqual(quarantine["reason"], "exact_source_duplicate_held_out")
        self.assertEqual(source["source_last_update_date"], "2026-12-23")
        self.assertEqual(source["coverage_denominator"]["raw_disclosure_components_in_full_export"], 3)
        self.assertEqual(manifest["schema_version"], MODULE.THRESHOLD_SCHEMA_VERSION)
        self.assertIsNone(position["portfolio_as_of_date"])
        self.assertEqual(position["notification_obligation_date"], "2026-12-21")
        self.assertEqual(position["event_date_basis"], "afm_date_notification_obligation_not_trade_date")
        self.assertIsNone(position["effective_or_transaction_date"])
        self.assertIsNone(position["shares"])
        self.assertIn("reported_share_count_component", position)
        self.assertFalse(position["canonical_eligible"])
        self.assertFalse(source["canonical_eligible"])
        self.assertIsNone(position["trade_date"])
        self.assertIsNone(position["original_public_filing_date"])
        self.assertIsNone(position["latest_position_specific_amendment_date"])
        self.assertIsNone(position["native_currency"])
        self.assertEqual(position["total_participation_pct"], "4.91")
        self.assertEqual(position["parent_rollup_status"], "unknown_not_inferred")
        self.assertEqual(
            position["aggregation_eligibility"],
            "withheld_pending_notification_and_share_class_reconciliation",
        )


if __name__ == "__main__":
    unittest.main()

