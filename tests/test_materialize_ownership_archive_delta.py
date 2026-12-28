from datetime import date
from decimal import Decimal
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
import tarfile
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    import duckdb
    from materialize_ownership_archive_delta import (
        FirmCoverHold, PositionIdentityError, ReportedIdentifierConflict, exact_positions, snapshot_acceptance_coverage,
        reported_nport_predecessor, stage, verify_firm_cover,
    )
    from verify_ownership_snapshot import open_snapshot_reader
except ModuleNotFoundError as exc:
    if exc.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership archive loader") from exc


PORTFOLIO = "2026-03-31"
ACCESSION = "0000000123-26-000001"
CUSIP = "49271V100"
SOURCE = f"https://www.sec.gov/Archives/edgar/data/123/{ACCESSION}.txt"


def submission(form, xml, accession=ACCESSION):
    return (
        f"<ACCEPTANCE-DATETIME>20260527182519\nACCESSION NUMBER:\t{accession}\n"
        f"CONFORMED SUBMISSION TYPE:\t{form}\nCONFORMED PERIOD OF REPORT:\t20260331\n"
        f"FILED AS OF DATE:\t20260528\n<DOCUMENT>\n<TYPE>{form}\n<XML>{xml}</XML>\n</DOCUMENT>"
    ).encode()


def write_archive(root, raw, accession=ACCESSION, *, form="13F-HR"):
    data = gzip.compress(raw, mtime=0)
    name = f"history/raw/{accession}.txt.gz"
    shard = root / "source.tar"
    with tarfile.open(shard, "w") as archive:
        member = tarfile.TarInfo(name)
        member.size = len(data)
        archive.addfile(member, BytesIO(data))
    pin = sha256(shard.read_bytes()).hexdigest()
    record = {"accession": accession, "cik": "0000000123", "name": "Test Advisor",
              "form": form, "filing_date": "2026-05-27", "source": SOURCE.replace(ACCESSION, accession),
              "raw_file": name, "raw_bytes": len(raw), "archive_bytes": len(data),
              "status": "archived", "sha256": sha256(raw).hexdigest(),
              "release_asset_sha256": pin}
    return {accession: record}, {pin: shard}


def firm_cover(count="1", value="383", report="13F HOLDINGS REPORT", managers="0"):
    return (
        '<edgarSubmission xmlns="http://www.sec.gov/edgar/thirteenffiler">'
        '<formData><coverPage><reportCalendarOrQuarter>2026-03-31</reportCalendarOrQuarter>'
        '<filingManager><name>Test Advisor</name></filingManager>'
        f'<reportType>{report}</reportType></coverPage><summaryPage>'
        f'<otherIncludedManagersCount>{managers}</otherIncludedManagersCount>'
        f'<tableEntryTotal>{count}</tableEntryTotal><tableValueTotal>{value}</tableValueTotal>'
        '</summaryPage></formData></edgarSubmission>'
    )


class ArchiveDeltaMaterializationTests(unittest.TestCase):
    def test_reported_nport_predecessor_uses_only_the_primary_header(self):
        prior = "0000000123-26-000002"
        direct = f"<accessionNumber>{prior}</accessionNumber>"
        def xml(header):
            return submission("NPORT-P/A", '<edgarSubmission xmlns="urn:nport">'
                              f"<headerData>{header}</headerData><formData>{direct}</formData>"
                              "</edgarSubmission>")
        self.assertEqual(reported_nport_predecessor(xml(direct), ACCESSION), prior)
        self.assertIsNone(reported_nport_predecessor(xml(""), ACCESSION))
        for header in (direct * 2, f"<accessionNumber>{ACCESSION}</accessionNumber>",
                       "<accessionNumber>bad accession</accessionNumber>", "<accessionNumber/>"):
            with self.subTest(header=header), self.assertRaisesRegex(PositionIdentityError, "N-PORT predecessor"):
                reported_nport_predecessor(xml(header), ACCESSION)

    def test_reported_nport_predecessor_requires_canonical_primary_structure(self):
        prior = "0000000123-26-000002"
        node = f"<accessionNumber>{prior}</accessionNumber>"
        header = f"<headerData>{node}</headerData>"
        for root, body in (
            ("wrongRoot", header),
            ("edgarSubmission", header + "<headerData/>"),
            ("edgarSubmission", "<formData/>"),
            ("edgarSubmission", header.replace(prior, prior + "<child/>")),
            ("edgarSubmission", header.replace("<headerData>", '<headerData xmlns="urn:foreign">')),
            ("edgarSubmission", header.replace("<accessionNumber>", '<accessionNumber xmlns="urn:foreign">')),
        ):
            with self.subTest(root=root, body=body), self.assertRaisesRegex(PositionIdentityError, "N-PORT predecessor"):
                raw = submission("NPORT-P/A", f'<{root} xmlns="urn:nport">{body}</{root}>')
                reported_nport_predecessor(raw, ACCESSION)

    def test_nport_explicit_predecessor_survives_archive_receipt_and_replay(self):
        amendment = "0000000123-26-000002"
        invalid = "0000000123-26-000003"
        duplicate_header = "0000000123-26-000004"
        body = ("<formData><repPdDate>2026-03-31</repPdDate><seriesId>S000000123</seriesId>"
                "<seriesName>Example Fund</seriesName><invstOrSecs><invstOrSec>"
                f"<name>Example</name><cusip>{CUSIP}</cusip><balance>7</balance><units>NS</units>"
                "<assetCat>EC</assetCat><curCd>USD</curCd><valUSD>383</valUSD>"
                "</invstOrSec></invstOrSecs></formData>")
        def raw(form, accession, reference=None):
            declaration = f"<accessionNumber>{reference}</accessionNumber>" if reference else ""
            return submission(form, f"<edgarSubmission><headerData>{declaration}</headerData>{body}"
                              "</edgarSubmission>", accession)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger, shards = {}, {}
            for form, accession, reference in (("NPORT-P", ACCESSION, None), ("NPORT-P/A", amendment, ACCESSION),
                                                ("NPORT-P/A", invalid, invalid),
                                                ("NPORT-P/A", duplicate_header, ACCESSION)):
                folder = root / accession
                folder.mkdir()
                filing = raw(form, accession, reference)
                if accession == duplicate_header:
                    filing = filing.replace(b"</headerData>", b"</headerData><headerData/>")
                rows, raw_shards = write_archive(folder, filing, accession, form=form)
                ledger.update(rows)
                shards.update(raw_shards)
            out = root / "snapshot"
            receipt = stage({}, ledger, shards, "2025-12-31", {PORTFOLIO}, out)
            self.assertEqual(receipt["unchanged_on_replay"], {"fund": 2})
            self.assertNotIn("reported_predecessor_accession", receipt["filing_evidence"][ACCESSION])
            self.assertEqual(receipt["filing_evidence"][amendment]["reported_predecessor_accession"], ACCESSION)
            self.assertIn("invalid N-PORT predecessor", receipt["unresolved_position_identity"][invalid]["reason"])
            self.assertIn("N-PORT predecessor", receipt["unresolved_position_identity"][duplicate_header]["reason"])
            self.assertNotIn(duplicate_header, receipt["filing_evidence"])
            sidecar = (out / "archive-source-evidence.json").read_bytes()
            self.assertEqual(sha256(sidecar).hexdigest(), receipt["archive_source_evidence_sha256"])
            self.assertEqual(json.loads(sidecar)["filing_evidence"][amendment]["reported_predecessor_accession"],
                             ACCESSION)

    def test_firm_cover_compares_exact_dollars_count_and_reporting_scope(self):
        for cover, reasons in (
            (firm_cover(), []),
            (firm_cover(count="2", value="383000"), ["cover_count_mismatch", "cover_value_mismatch"]),
            (firm_cover(report="13F COMBINATION REPORT"), ["scope_not_standalone_full_report"]),
            (firm_cover(managers="1"), ["scope_not_standalone_full_report"]),
            (firm_cover().replace("</summaryPage>", "<tableEntryTotal>1</tableEntryTotal></summaryPage>"),
             ["cover_count_mismatch"]),
            (firm_cover().replace("<tableValueTotal>383</tableValueTotal>", ""), ["cover_value_mismatch"]),
        ):
            with self.subTest(reasons=reasons):
                raw = submission("13F-HR", cover)
                if reasons:
                    with self.assertRaises(FirmCoverHold) as caught:
                        verify_firm_cover(raw, "13F-HR", 1, Decimal("383"))
                    evidence = caught.exception.evidence
                else:
                    evidence = verify_firm_cover(raw, "13F-HR", 1, Decimal("383"))
                self.assertEqual(evidence["hold_reasons"], reasons)
                self.assertEqual((evidence["source_table_rows"], evidence["source_table_value_usd"]), (1, "383"))

    def test_mismatched_firm_cover_is_pinned_as_a_whole_filing_hold(self):
        table = (
            f"\n<DOCUMENT>\n<TYPE>INFORMATION TABLE\n<XML><informationTable><infoTable>"
            f"<nameOfIssuer>KDP</nameOfIssuer><titleOfClass>COM</titleOfClass><cusip>{CUSIP}</cusip>"
            "<value>383</value><shrsOrPrnAmt><sshPrnamt>7</sshPrnamt><sshPrnamtType>SH</sshPrnamtType>"
            "</shrsOrPrnAmt></infoTable></informationTable></XML></DOCUMENT>"
        ).encode()
        second = "0000000123-26-000002"
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            child = root / "held-source"
            child.mkdir()
            good, good_shards = write_archive(root, submission("13F-HR", firm_cover()) + table)
            held, held_shards = write_archive(child, submission("13F-HR", firm_cover(value="383000"), second) + table,
                                             second)
            output = root / "snapshot"
            receipt = stage({}, {**good, **held}, {**good_shards, **held_shards}, "2025-12-31", {PORTFOLIO}, output)
            self.assertEqual(receipt["inserted_by_family"], {"firm": 1})
            self.assertEqual(set(receipt["filing_evidence"]), {ACCESSION})
            self.assertEqual(receipt["filing_evidence"][ACCESSION]["firm_cover"]["cover_value_total_usd"], "383")
            pinned = json.loads((output / "archive-source-evidence.json").read_bytes())
            proof = pinned["unresolved_position_identity"][second]["firm_cover"]
            self.assertEqual(proof["hold_reasons"], ["cover_value_mismatch"])
            self.assertEqual((proof["cover_value_total_usd"], proof["source_table_value_usd"]), ("383000", "383"))
            with open_snapshot_reader(output, receipt["snapshot_manifest_sha256"]) as db:
                self.assertEqual(db.execute("SELECT accession FROM filings").fetchall(), [(ACCESSION,)])

    def test_13f_referenced_manager_filing_is_held_before_revision_ingestion(self):
        # The source count and amount reconcile, including when zero is literal.
        table = (
            f"\n<DOCUMENT>\n<TYPE>INFORMATION TABLE\n<XML><informationTable><infoTable>"
            f"<nameOfIssuer>KDP</nameOfIssuer><titleOfClass>COM</titleOfClass><cusip>{CUSIP}</cusip>"
            "<value>383</value><shrsOrPrnAmt><sshPrnamt>7</sshPrnamt><sshPrnamtType>SH</sshPrnamtType>"
            "</shrsOrPrnAmt>{reference}</infoTable></informationTable></XML></DOCUMENT>"
        )
        cases = (
            ("", firm_cover(), None, []),
            ("<otherManager>0</otherManager>", firm_cover(), "0",
             ["source_position_manager_reference_requires_review"]),
            ("<otherManager>1</otherManager>", firm_cover(managers="1").replace(
                "</summaryPage>", "</summaryPage><otherManagers2Info><otherManager2>"
                "<sequenceNumber>1</sequenceNumber></otherManager2></otherManagers2Info>"),
             "1", ["scope_not_standalone_full_report", "source_position_manager_reference_requires_review"]),
            ("<otherManager/>", firm_cover(), "", ["source_position_manager_reference_requires_review"]),
        )
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger, shards, expected = {}, {}, {}
            for i, (tag, cover, literal, reasons) in enumerate(cases, 1):
                accession = f"0000000123-26-{i:06d}"
                source_dir = root / accession
                source_dir.mkdir()
                raw = submission("13F-HR", cover, accession) + table.format(reference=tag).encode()
                records, tar_files = write_archive(source_dir, raw, accession)
                ledger.update(records)
                shards.update(tar_files)
                expected[accession] = (literal, reasons)

            out = root / "snapshot"
            receipt = stage({}, ledger, shards, "2025-12-31", {PORTFOLIO}, out)
            self.assertEqual(receipt["inserted_by_family"], {"firm": 1})
            self.assertEqual(receipt["unchanged_on_replay"], {"firm": 1})
            evidence = json.loads((out / "archive-source-evidence.json").read_bytes())
            for accession, (literal, reasons) in expected.items():
                with self.subTest(accession=accession):
                    section = "filing_evidence" if literal is None else "unresolved_position_identity"
                    proof = evidence[section][accession]["firm_cover"]
                    self.assertEqual(proof["hold_reasons"], reasons)
                    self.assertEqual(proof["source_manager_reference_positions"], [] if literal is None else [
                        {"source_row": 1, "raw_manager_literals": [literal]}
                    ])
            with open_snapshot_reader(out, receipt["snapshot_manifest_sha256"]) as db:
                self.assertEqual(db.execute("SELECT accession FROM filings").fetchall(), [(ACCESSION,)])

            # A caller replaying a legacy admitted accession must rebuild from a
            # reviewed base before attempting to persist a filtered snapshot.
            legacy_dir = root / "legacy-source"
            legacy_dir.mkdir()
            raw = (submission("13F-HR", firm_cover())
                   + table.format(reference="<otherManager>0</otherManager>").encode())
            legacy_ledger, legacy_shards = write_archive(legacy_dir, raw)
            replay = root / "replay"
            with self.assertRaisesRegex(ValueError, f"base snapshot contains a role-held 13F filing: {ACCESSION}"):
                stage({}, legacy_ledger, legacy_shards, "2025-12-31", {PORTFOLIO}, replay,
                      base=out, base_pin=receipt["snapshot_manifest_sha256"])
            self.assertFalse(replay.exists())

    def test_fund_amounts_use_source_decimal_and_guard_line_alignment(self):
        exact = "681200617.72000001"
        raw = submission(
            "NPORT-P",
            f"<edgarSubmission><invstOrSec><cusip>{CUSIP}</cusip><balance>32.5</balance>"
            f"<units>NS</units><valUSD>{exact}</valUSD></invstOrSec></edgarSubmission>",
        )
        row = {"cusip": CUSIP, "balance": "32.5", "balance_units": "NS",
               "reported_value_usd": float(exact)}
        filing = {"form": "NPORT-P", "holdings": [row]}
        self.assertEqual(exact_positions(raw, filing, "fund"), (1, Decimal(exact), [1], []))
        self.assertEqual(row["reported_value_usd"], exact)
        row["balance"] = "33"
        with self.assertRaisesRegex(ValueError, "quantity at ordinal 1"):
            exact_positions(raw, filing, "fund")

    def test_firm_position_identity_enforces_reported_cusip_class_issuer_and_option(self):
        raw = (b"<DOCUMENT><TYPE>INFORMATION TABLE\n<XML><informationTable><infoTable>"
               b"<nameOfIssuer>KDP</nameOfIssuer><titleOfClass>COM</titleOfClass><cusip>49271V100</cusip>"
               b"<putCall>PUT</putCall><value>30</value><shrsOrPrnAmt><sshPrnamt>5</sshPrnamt>"
               b"<sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt></infoTable></informationTable></XML></DOCUMENT>")
        row = {"cusip": CUSIP, "class": "COM", "issuer": "KDP", "put_call": "PUT",
               "value_usd": "30", "shares": "5", "share_type": "SH"}
        for key, value in (("cusip", None), ("class", "PREF"), ("issuer", "other"), ("put_call", "CALL")):
            with self.subTest(key=key), self.assertRaisesRegex(PositionIdentityError, key):
                exact_positions(raw, {"form": "13F-HR", "holdings": [dict(row, **{key: value})]}, "firm")
        self.assertEqual(exact_positions(raw, {"form": "13F-HR", "holdings": [row]}, "firm"),
                         (1, Decimal(30), [], []))

    def test_fund_position_native_isin_recovers_attribute_without_using_derivative_leg(self):
        native, nested = "US49271V1008", "US0378331005"
        raw = submission("NPORT-P", f"<filing><invstOrSec><name>KDP</name><title>Common</title><assetCat>EC</assetCat>"
                         f"<identifiers><isin value='{native}'/></identifiers>"
                         f"<derivativeInfo><isin>{nested}</isin></derivativeInfo>"
                         "<curCd>USD</curCd><balance>2</balance><units>NS</units><valUSD>50</valUSD>"
                         "</invstOrSec></filing>")
        row = {"cusip": None, "isin": "", "issuer": "KDP", "asset_category": "EC", "currency_code": "USD",
               "balance": "2", "balance_units": "NS", "reported_value_usd": "50"}
        hold = {"form": "NPORT-P", "holdings": [row]}
        for key, value in (("isin", nested), ("asset_category", "DBT"), ("currency_code", "EUR")):
            with self.subTest(key=key), self.assertRaisesRegex(PositionIdentityError, key):
                exact_positions(raw, {**hold, "holdings": [dict(row, **{key: value})]}, "fund")
        conflicting = raw.replace(f"value='{native}'/>".encode(),
                                  f"value='{native}'>{nested}</isin>".encode())
        with self.assertRaisesRegex(PositionIdentityError, "isin"):
            exact_positions(conflicting, hold, "fund")
        self.assertEqual(exact_positions(raw, hold, "fund"), (1, Decimal(50), [], [1]))
        self.assertEqual(row["isin"], native)
        self.assertIsNone(row["cusip"])

    def test_fund_native_identifiers_hold_only_valid_us_and_canadian_contradictions(self):
        for cusip, isin, conflicting in (
            ("037833100", "US0378331005", False),
            ("49271V100", "US0378331005", True),
            ("49271V100", "CA82509L1076", True),
            ("82509L107", "CA82509L1076", False),
            ("49271V100", "US0378331004", False),
            ("49271V100", "GB0002634946", False),
            ("49271V101", "US0378331005", False),
            ("000000000", "US0378331005", False),
        ):
            with self.subTest(cusip=cusip, isin=isin):
                raw = submission("NPORT-P", f"<filing><invstOrSec><cusip>{cusip}</cusip>"
                                 f"<identifiers><isin value='{isin}'/></identifiers>"
                                 "<balance>2</balance><units>NS</units><valUSD>50</valUSD></invstOrSec></filing>")
                row = {"cusip": cusip, "isin": "", "balance": "2", "balance_units": "NS",
                       "reported_value_usd": "50"}
                filing = {"form": "NPORT-P", "holdings": [row]}
                if conflicting:
                    with self.assertRaises(ReportedIdentifierConflict) as caught:
                        exact_positions(raw, filing, "fund")
                    self.assertEqual(caught.exception.evidence,
                                     {"source_row": 1, "reported_cusip": cusip, "reported_isin": isin})
                    self.assertEqual(row["isin"], "")
                else:
                    self.assertEqual(exact_positions(raw, filing, "fund"), (1, Decimal(50), [], [1]))
                    self.assertEqual((row["cusip"], row["isin"]), (cusip, isin))

    def test_fund_denomination_recovers_direct_conditional_without_converting_usd(self):
        def check(currency_xml, cached=None):
            raw = submission("NPORT-P", "<filing><invstOrSec>" + currency_xml
                             + "<derivativeInfo><currencyConditional curCd='JPY' exchangeRt='100'/></derivativeInfo>"
                             "<balance>2</balance><units>NS</units><valUSD>50</valUSD></invstOrSec></filing>")
            row = {"balance": "2", "balance_units": "NS", "reported_value_usd": "50", "currency_code": cached}
            evidence = []
            self.assertEqual(exact_positions(raw, {"form": "NPORT-P", "holdings": [row]}, "fund",
                                             denomination_evidence=evidence), (1, Decimal(50), [], []))
            self.assertEqual(row["reported_value_usd"], "50")
            return row["currency_code"], evidence

        conditional = "<currencyConditional curCd='EUR' exchangeRt='1.2500'/>"
        self.assertEqual(check(conditional), ("EUR", [{"source_row": 1, "basis": "currencyConditional",
                                                      "reported_currency": "EUR", "reported_exchange_rate": "1.2500"}]))
        self.assertEqual(check(conditional, "EUR"), check(conditional))
        self.assertEqual(check("<curCd>USD</curCd>", "USD"), ("USD", []))
        self.assertEqual(check(""), (None, []))
        self.assertEqual(check("<curCd>N/A</curCd>", "N/A"), (None, [{
            "source_row": 1, "basis": "curCd_not_applicable", "reported_currency": "N/A",
            "reported_exchange_rate": None,
        }]))
        for xml, cached in [
            (conditional, "USD"),
            (conditional + "<curCd>EUR</curCd>", None),
            ("<currencyConditional curCd='EUR'/>", None),
            ("<currencyConditional curCd='EUR' exchangeRt='0'/>", None),
            ("<currencyConditional curCd='EUR' exchangeRt='NaN'/>", None),
            ("<currencyConditional curCd='EUR' exchangeRt='1_000'/>", None),
            ("<currencyConditional curCd='EU1' exchangeRt='1'/>", None),
            ("", "JPY"),
        ]:
            with self.subTest(xml=xml, cached=cached), self.assertRaisesRegex(PositionIdentityError, "denomination"):
                check(xml, cached)

    def test_distinct_public_acceptance_dates_survive_snapshot_and_replay(self):
        cover = firm_cover()
        table = f"""<DOCUMENT>
<TYPE>INFORMATION TABLE
<XML><informationTable><infoTable><nameOfIssuer>Example</nameOfIssuer><titleOfClass>COM</titleOfClass>
<cusip>{CUSIP}</cusip><value>383</value><shrsOrPrnAmt><sshPrnamt>7</sshPrnamt>
<sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt></infoTable></informationTable></XML>
</DOCUMENT>"""
        raw = submission("13F-HR", cover) + b"\n" + table.encode()
        with TemporaryDirectory() as path:
            root = Path(path)
            after, shards = write_archive(root, raw)
            first, second = root / "first", root / "second"
            observations = {
                "collection": "security_issuer_observations",
                "records": [{
                    "security_id": "cusip:" + CUSIP,
                    "entity_id": "cik:0001418135",
                    "observed_on": "2026-03-31",
                    "source": "fixture/issuer-observations",
                    "resolution_status": "observed_mapping_only",
                }],
            }
            identity = root / "identity.json"
            identity.write_text(json.dumps(observations))
            identity_pin = sha256(identity.read_bytes()).hexdigest()
            with self.assertRaisesRegex(ValueError, "issuer observations do not match"):
                stage({}, after, shards, "2025-12-31", {PORTFOLIO}, first,
                      issuer_observations=(identity, "0" * 64))
            self.assertFalse(first.exists())
            receipt = stage({}, after, shards, "2025-12-31", {PORTFOLIO}, first,
                            issuer_observations=(identity, identity_pin))
            pin = receipt["snapshot_manifest_sha256"]
            archived_evidence = (first / "archive-source-evidence.json").read_bytes()
            self.assertEqual(sha256(archived_evidence).hexdigest(), receipt["archive_source_evidence_sha256"])
            signed = json.loads(archived_evidence)
            self.assertEqual(signed["snapshot_manifest_sha256"], pin)
            self.assertEqual(signed["issuer_observations_sha256"], identity_pin)
            self.assertEqual(receipt["issuer_observations_sha256"], identity_pin)
            self.assertEqual(signed["filing_evidence"][ACCESSION]["source_sha256"], after[ACCESSION]["sha256"])
            self.assertEqual(receipt["inserted_by_family"], {"firm": 1})
            self.assertEqual(receipt["unchanged_on_replay"], {"firm": 1})
            proof = receipt["filing_evidence"][ACCESSION]
            self.assertEqual(proof["public_filing_date"], "2026-05-28")
            self.assertEqual(proof["ledger_filing_date"], "2026-05-27")
            self.assertEqual(proof["accepted_at"], "2026-05-27T18:25:19-04:00")
            self.assertEqual(receipt["snapshot_acceptance_coverage"], [
                {"portfolio_date": date.fromisoformat(PORTFOLIO), "family": "firm", "revision": "original",
                 "acceptance": "before_official_date", "filings": 1, "source_position_rows": 1},
            ])
            with open_snapshot_reader(first, pin) as db:
                actual = db.execute("SELECT filing_date,report_date,source_position_count FROM filings").fetchone()
                self.assertEqual(tuple(map(str, actual)), ("2026-05-28", PORTFOLIO, "1"))
                mapping = db.execute("SELECT security_id, issuer_id, resolution_status FROM issuer_observations").fetchall()
                self.assertEqual(mapping, [("cusip:" + CUSIP, "cik:0001418135", "observed_mapping_only")])
            replay = stage({}, after, shards, "2025-12-31", {PORTFOLIO}, second, first, pin,
                           issuer_observations=(identity, identity_pin))
            self.assertEqual(replay["snapshot_manifest_sha256"], pin)
            self.assertEqual(replay["inserted_by_family"], {"firm": 0})
            self.assertEqual(replay["unchanged_on_replay"], {"firm": 1})
            self.assertEqual(replay["snapshot_acceptance_coverage"], receipt["snapshot_acceptance_coverage"])

    def test_acceptance_coverage_separates_lanes_and_counts_in_new_york(self):
        with duckdb.connect() as db:
            db.execute("SET TimeZone = 'UTC'")
            db.execute("""
                CREATE TABLE filings AS
                SELECT DATE '2026-09-30' AS report_date, DATE '2026-11-12' AS filing_date, *
                FROM (VALUES
                    ('firm', 'original', TIMESTAMPTZ '2026-11-12 01:00:00+00', 2),
                    ('fund', 'replace', TIMESTAMPTZ '2026-11-12 16:00:00+00', 3),
                    ('fund', 'replace', TIMESTAMPTZ '2026-11-13 16:00:00+00', 5),
                    ('firm', 'original', NULL, 7)
                ) AS v(family, revision, accepted_at, source_position_count)
            """)
            coverage = snapshot_acceptance_coverage(db)
        self.assertEqual(
            {(row["family"], row["revision"], row["acceptance"]): (row["filings"], row["source_position_rows"])
             for row in coverage},
            {("firm", "original", "before_official_date"): (1, 2),
             ("fund", "replace", "same_official_date"): (1, 3),
             ("fund", "replace", "after_official_date"): (1, 5),
             ("firm", "original", "missing"): (1, 7)},
        )

    def test_batch_limits_reject_before_publishing_partial_snapshot(self):
        cover = firm_cover()
        position = (f"<infoTable><nameOfIssuer>KDP</nameOfIssuer><titleOfClass>COM</titleOfClass>"
                    f"<cusip>{CUSIP}</cusip><value>383</value><shrsOrPrnAmt><sshPrnamt>7</sshPrnamt>"
                    "<sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt></infoTable>")
        table = f"\n<DOCUMENT>\n<TYPE>INFORMATION TABLE\n<XML><informationTable>{position}</informationTable></XML>\n</DOCUMENT>"
        second_accession = "0000000123-26-000002"
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            child = root / "second-filing"
            child.mkdir()
            a, sa = write_archive(root, submission("13F-HR", cover) + table.encode())
            b, sb = write_archive(child, submission("13F-HR", cover, second_accession) + table.encode(),
                                  second_accession)
            ledger, shards = {**a, **b}, {**sa, **sb}
            blocked = root / "blocked"
            for limits, message in [
                ({"max_filings": 1}, "selected filings exceed batch limit"),
                ({"max_position_rows": 1}, "source position rows exceed batch limit"),
            ]:
                with self.subTest(limits=limits):
                    with self.assertRaisesRegex(ValueError, message):
                        stage({}, ledger, shards, "2025-12-31", {PORTFOLIO}, blocked, **limits)
                    self.assertFalse(blocked.exists())
            accepted = stage({}, ledger, shards, "2025-12-31", {PORTFOLIO}, root / "accepted",
                             max_filings=2, max_position_rows=2)
            self.assertEqual(accepted["batch_bounds"], {"max_filings": 2, "max_position_rows": 2,
                                                         "selected_filings": 2, "source_position_rows": 2})

    def test_conflicting_primary_dates_hold_only_affected_filing(self):
        clean = firm_cover()
        conflict = clean.replace("</coverPage>", "<periodOfReport>2026-04-30</periodOfReport></coverPage>")
        second = "0000000123-26-000002"
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            child = root / "second-filing"
            child.mkdir()
            a, sa = write_archive(root, submission("13F-HR", conflict))
            good = submission("13F-HR", clean, second) + (
                f"\n<DOCUMENT>\n<TYPE>INFORMATION TABLE\n<XML><informationTable><infoTable>"
                f"<nameOfIssuer>KDP</nameOfIssuer><titleOfClass>COM</titleOfClass><cusip>{CUSIP}</cusip>"
                f"<value>383</value><shrsOrPrnAmt><sshPrnamt>7</sshPrnamt><sshPrnamtType>SH</sshPrnamtType>"
                f"</shrsOrPrnAmt></infoTable></informationTable></XML>\n</DOCUMENT>"
            ).encode()
            b, sb = write_archive(child, good, second)
            third = "0000000123-26-000003"
            chronology = good.replace(second.encode(), third.encode()).replace(b"20260527182519", b"20260527250000")
            child = root / "third-filing"
            child.mkdir()
            c, sc = write_archive(child, chronology, third)
            fourth = "0000000123-26-000004"
            identity = good.replace(second.encode(), fourth.encode()).replace(
                b"</titleOfClass>", b"</titleOfClass><titleOfClass>PREF</titleOfClass>")
            child = root / "fourth-filing"
            child.mkdir()
            d, sd = write_archive(child, identity, fourth)
            output = root / "verified"
            receipt = stage({}, {**a, **b, **c, **d}, {**sa, **sb, **sc, **sd}, "2025-12-31", {PORTFOLIO}, output,
                            max_filings=2, max_position_rows=1)
            self.assertEqual(receipt["unresolved_portfolio_dates"], {ACCESSION: "unresolved_portfolio_date"})
            self.assertIn("invalid_acceptance",
                          receipt["unresolved_filing_chronology"][third]["chronology_issues"])
            self.assertIn("class at ordinal 1", receipt["unresolved_position_identity"][fourth]["reason"])
            self.assertEqual(json.loads((output / "archive-source-evidence.json").read_bytes())
                             ["unresolved_filing_chronology"], receipt["unresolved_filing_chronology"])
            self.assertEqual(set(receipt["filing_evidence"]), {second})

    def test_empty_selection_does_not_create_snapshot(self):
        with TemporaryDirectory() as path:
            output = Path(path) / "snapshot"
            with self.assertRaisesRegex(ValueError, "no selected priority filings"):
                stage({}, {}, {}, "2025-12-31", {PORTFOLIO}, output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
