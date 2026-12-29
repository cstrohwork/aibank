import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from build_identity_master import build


class IdentityMasterFundObservationTests(unittest.TestCase):
    def setUp(self):
        self.row = {
            "fund_id": "CIK0000002230",
            "identity_basis": "explicit_not_applicable_series",
            "registrant_cik": "0000002230",
            "accession": "0001104659-26-120570",
            "report_date": "2026-09-30",
            "filing_date": "2026-10-30",
            "source": "https://www.sec.gov/Archives/edgar/data/2230/0001104659-26-120570.txt",
            "file": "selected.json",
        }
        self.document = {
            **self.row,
            "identity_registrant_cik": "0000002230",
            "form": "NPORT-P",
            "series_id": None,
            "series_name_reported": "N/A",
            "series_lei_reported": "N/A",
        }

    def project(self, document, *, row=None, write_archive=True, archive_overrides=None):
        if row is None:
            row = self.row
        with TemporaryDirectory() as directory:
            root = Path(directory)
            funds = root / "funds"
            funds.mkdir()
            (funds / "index.json").write_text(json.dumps({"funds": [row]}))
            if document is not None:
                (funds / "selected.json").write_text(json.dumps(document))
            if write_archive:
                archive = root / "history/normalized/funds"
                archive.mkdir(parents=True)
                with gzip.open(archive / f"{self.row['accession']}.json.gz", "wt", encoding="utf-8") as handle:
                    json.dump({**self.document, **(archive_overrides or {})}, handle)
            return build(root)

    def test_explicit_na_is_only_a_dated_legal_registrant_observation(self):
        result = self.project(self.document)
        self.assertEqual(result["relationships"], [{
            "child_id": "fund:registrant:0000002230",
            "parent_id": "cik:0000002230",
            "relationship": "registered_under",
            "observations": [{"report_date": self.row["report_date"], "source": self.row["source"]}],
            "valid_from": None,
            "valid_to": None,
        }])
        self.assertEqual(result["quarantine"], [])

    def test_index_claim_or_conflicting_selected_document_remains_held(self):
        documents = {
            "missing": None,
            "different accession": {**self.document, "accession": "0000002230-26-000001"},
            "different source": {**self.document, "source": "https://www.sec.gov/"},
            "different filing date": {**self.document, "filing_date": "2026-11-01"},
            "different registrant": {**self.document, "identity_registrant_cik": "0000018748"},
            "actual series": {**self.document, "series_id": "S000000001"},
            "unknown series name": {**self.document, "series_name_reported": ""},
            "unknown series LEI": {**self.document, "series_lei_reported": None},
        }
        for reason, document in documents.items():
            with self.subTest(reason=reason):
                result = self.project(document)
                self.assertEqual(result["relationships"], [])
                self.assertEqual(result["quarantine"][0]["reason"], "unverified_fund_identity")

    def test_two_matching_copies_do_not_override_original_provenance(self):
        for source in (
            "https://www.sec.gov/Archives/",
            "https://www.sec.gov/Archives/edgar/data/18748/0001104659-26-120570.txt",
            "https://www.sec.gov/Archives/edgar/data/2230/0001104659-26-120571.txt",
            "https://www.sec.gov.example/Archives/edgar/data/2230/0001104659-26-120570.txt",
            "https://www.sec.gov/Archives/edgar/data/2230/000110465926120570/primary_doc.xml",
        ):
            with self.subTest(source=source):
                result = self.project({**self.document, "source": source}, row={**self.row, "source": source})
                self.assertEqual(result["relationships"], [])
                self.assertEqual(result["quarantine"][0]["reason"], "unverified_fund_identity")

    def test_retained_filing_required_and_source_clocks_must_match(self):
        self.assertFalse(self.project(self.document, write_archive=False)["relationships"])
        for changes in ({"filing_date": "2026-11-01"}, {"identity_registrant_cik": "0000018748"}):
            with self.subTest(changes=changes):
                self.assertFalse(self.project(self.document, archive_overrides=changes)["relationships"])

    def test_contradictory_series_cannot_bypass_explicit_claim_check(self):
        series = "S000000001"
        self.assertFalse(self.project({**self.document, "series_id": series},
                                      row={**self.row, "series_id": series})["relationships"])

    def test_exact_compact_primary_document_locator_is_supported(self):
        source = "https://www.sec.gov/Archives/edgar/data/2230/000110465926120570/primary_doc.xml"
        result = self.project({**self.document, "source": source}, row={**self.row, "source": source},
                              archive_overrides={"source": source})
        self.assertEqual(len(result["relationships"]), 1)

    def test_selected_no_series_claim_prevents_alternate_index_routing(self):
        for changes in (
            {"identity_basis": "matching_registrant_series_lei_and_name"},
            {"identity_basis": "sec_series_id", "series_id": "S999999999", "fund_id": "S999999999"},
        ):
            with self.subTest(changes=changes):
                result = self.project(self.document, row={**self.row, **changes})
                self.assertEqual(result["relationships"], [])
                self.assertEqual(result["quarantine"][0]["reason"], "unverified_fund_identity")

    def test_index_aliases_cannot_become_source_linked_names(self):
        names = {"fund_name": "Original fund name", "registrant_name": "Original legal registrant"}
        result = self.project({**self.document, **names},
                              row={**self.row, "fund_name": "Invented fund", "registrant_name": "Invented registrant"},
                              archive_overrides=names)
        self.assertEqual(len(result["relationships"]), 1)
        self.assertEqual({name for item in result["entities"] for name in item["names"]}, set(names.values()))
        altered_selected = {**self.document, **names, "fund_name": "Invented fund"}
        self.assertFalse(self.project(altered_selected, archive_overrides=names)["relationships"])

    def test_coherent_but_invalid_dates_cannot_create_an_observation(self):
        for report, filing in (
            ("2026-12-31", "2026-10-30"),
            ("invalid", "not-a-date"),
            ("2026-02-30", "2026-10-30"),
            ("20260930", "2026-10-30"),
            ("2026-09-30", "2026-W44-5"),
        ):
            with self.subTest(report=report, filing=filing):
                dates = {"report_date": report, "filing_date": filing}
                result = self.project({**self.document, **dates}, row={**self.row, **dates}, archive_overrides=dates)
                self.assertEqual(result["relationships"], [])
                self.assertEqual(result["quarantine"][0]["reason"], "unverified_fund_identity")

    def test_alternate_route_requires_selected_and_retained_corroboration(self):
        for claimed in (
            {"identity_basis": "matching_registrant_series_lei_and_name"},
            {"identity_basis": "sec_series_id", "series_id": "S999999999", "fund_id": "S999999999"},
        ):
            with self.subTest(claimed=claimed):
                row = {**self.row, **claimed}
                self.assertFalse(self.project({**self.document, **claimed}, row=row)["relationships"])
                self.assertFalse(self.project(None, row=row)["relationships"])

    def test_ordinary_series_accepts_two_exact_sec_locator_forms(self):
        series = {"identity_basis": "sec_series_id", "series_id": "S000065432", "fund_id": "S000065432",
                  "identity_registrant_cik": None}
        compact = "https://www.sec.gov/Archives/edgar/data/2230/000110465926120570/primary_doc.xml"
        row = {**self.row, **series, "source": compact}
        selected = {**self.document, **series, "source": compact, "form": None}
        result = self.project(selected, row=row, archive_overrides=series)
        self.assertEqual(result["relationships"][0]["child_id"], "series:S000065432")
        for changes in ({"registrant_cik": "0000018748"}, {"filing_date": "2026-10-20"},
                        {"source": "https://www.sec.gov/Archives/edgar/data/2230/0001104659-26-120571.txt"}):
            with self.subTest(changes=changes):
                self.assertFalse(self.project(selected, row={**row, **changes}, archive_overrides=series)["relationships"])

    def test_zero_cusip_never_becomes_a_shared_security(self):
        document = {**self.document, "holdings": [
            {"cusip": "000000000", "issuer": "Unresolved one"},
            {"cusip": "000000000", "issuer": "Unresolved two"},
            {"cusip": "037833100", "issuer": "Apple Inc"},
        ]}
        result = self.project(document, archive_overrides={"holdings": document["holdings"]})
        self.assertEqual([item["id"] for item in result["securities"]], ["cusip:037833100"])
        self.assertEqual(len(result["relationships"]), 1)
        self.assertEqual(result["quarantine"], [
            {"reason": "placeholder_cusip", "identifier": "000000000", "source": "funds", "observation_count": 2}
        ])

    def test_matching_lei_basis_requires_both_source_roles_to_agree_with_valid_lei(self):
        valid_lei = "549300DLEPB2S2JE2L46"
        other_lei = "549300D87MQ4TEVRK235"
        for basis in ("matching_registrant_series_lei", "matching_registrant_series_lei_and_name"):
            row = {**self.row, "identity_basis": basis}
            controls = {"identity_basis": basis, "registrant_lei": valid_lei,
                        "series_lei_reported": valid_lei, "series_name_reported": "Control Fund",
                        "registrant_name": "Control Fund"}
            matched = self.project({**self.document, **controls}, row=row, archive_overrides=controls)
            self.assertEqual(len(matched["relationships"]), 1)
            for selected_lei, retained_lei, series_lei in (
                (other_lei, other_lei, valid_lei),
                ("0" * 20, "0" * 20, "0" * 20),
                (None, None, valid_lei),
                (other_lei, valid_lei, valid_lei),
                ("549300DLEPB2S2JE2L47", "549300DLEPB2S2JE2L47", "549300DLEPB2S2JE2L47"),
            ):
                with self.subTest(basis=basis, selected=selected_lei, retained=retained_lei, series=series_lei):
                    result = self.project(
                        {**self.document, **controls, "registrant_lei": selected_lei, "series_lei_reported": series_lei},
                        row=row, archive_overrides={**controls, "registrant_lei": retained_lei,
                                                    "series_lei_reported": series_lei},
                    )
                    self.assertEqual(result["relationships"], [])
                    self.assertEqual(result["quarantine"][0]["reason"], "unverified_fund_identity")

    def test_standalone_series_lei_cannot_reuse_registrant_or_placeholder(self):
        valid_lei = "549300DLEPB2S2JE2L46"
        other_lei = "549300D87MQ4TEVRK235"
        for series_lei, registrant_lei, claimed_lei in (
            (valid_lei, valid_lei, valid_lei),
            ("0" * 20, other_lei, "0" * 20),
            (valid_lei, other_lei, other_lei),
            ("549300DLEPB2S2JE2L47", other_lei, "549300DLEPB2S2JE2L47"),
            ("549300DLEPB2S2JE2L4A", other_lei, "549300DLEPB2S2JE2L4A"),
            ("00000000000000000001", other_lei, "00000000000000000001"),
        ):
            with self.subTest(series=series_lei, registrant=registrant_lei, claimed=claimed_lei):
                identity = {"identity_basis": "sec_series_lei_without_series_id", "fund_id": "LEI" + claimed_lei}
                claims = {**identity, "series_lei_reported": series_lei, "registrant_lei": registrant_lei,
                          "series_name_reported": "Named Series"}
                result = self.project({**self.document, **claims}, row={**self.row, **identity}, archive_overrides=claims)
                self.assertEqual(result["relationships"], [])
                self.assertEqual(result["quarantine"][0]["reason"], "unverified_fund_identity")

    def test_invalid_independent_lei_keeps_explicit_cik_observation(self):
        bad_lei = {"registrant_lei": "549300DLEPB2S2JE2L47"}
        result = self.project({**self.document, **bad_lei}, archive_overrides=bad_lei)
        self.assertEqual(len(result["relationships"]), 1)
        self.assertEqual(result["relationships"][0]["child_id"], "fund:registrant:0000002230")

    def test_fund_security_metadata_uses_retained_holdings_and_correlated_date(self):
        retained = [{"cusip": "037833100", "issuer": "Source issuer", "class": "Common"}]
        selected = [{**retained[0], "issuer": "Selected-only alias", "class": "Selected-only class"},
                    {"cusip": "49271V100", "issuer": "Selected-only security"}]
        doc = {**self.document, "holdings": selected}
        result = self.project(doc, archive_overrides={"holdings": retained})
        [security] = result["securities"]
        self.assertEqual(security["id"], "cusip:037833100")
        self.assertEqual(security["names"], ["Source issuer"])
        self.assertEqual(security["share_classes"], ["Common"])
        self.assertEqual(security["observed_report_dates"], [self.row["report_date"]])
        self.assertEqual(len(result["relationships"]), 1)

        for row, available in (({**self.row, "report_date": "2026-09-29"}, True), (self.row, False)):
            with self.subTest(row=row, retained_filing_available=available):
                result = self.project(doc, row=row, write_archive=available, archive_overrides={"holdings": retained})
                self.assertEqual(result["securities"], [])
                self.assertEqual(result["relationships"], [])
                self.assertIn("unverified_fund_security_observation", {q["reason"] for q in result["quarantine"]})
