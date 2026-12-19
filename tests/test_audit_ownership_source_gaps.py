from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

try:
    from audit_ownership_source_gaps import classify, gap_inventory
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for ownership audit tooling") from error


def submission(accession, period):
    return f"""<SEC-HEADER>
<ACCEPTANCE-DATETIME>20261110211518
ACCESSION NUMBER: {accession}
CONFORMED SUBMISSION TYPE: 13F-HR
FILED AS OF DATE: 20261112
CENTRAL INDEX KEY: 0001710785
</SEC-HEADER>
<DOCUMENT>
<TYPE>13F-HR
<XML><form><reportCalendarOrQuarter>{period}</reportCalendarOrQuarter></form></XML>
</DOCUMENT>
""".encode()


class OwnershipSourceGapTests(unittest.TestCase):
    def setUp(self):
        self.accession = "0001710785-26-000008"
        self.archive = {
            "accession": self.accession, "form": "13F-HR", "cik": "0001710785",
            "filing_date": "2026-11-10", "status": "archived", "sha256": "a" * 64,
        }
        self.catalogue = {**self.archive, "filing_date": "2026-11-12"}

    def test_primary_header_separates_filed_and_accepted_dates(self):
        result = classify("metadata_conflict", self.catalogue, self.archive,
                          submission(self.accession, "2026-09-30"), "2025-09-30")
        self.assertEqual(result["classification"], "official_filing_date_matches_catalogue")
        self.assertEqual(result["official_filing_date"], "2026-11-12")
        self.assertEqual(result["acceptance_date"], "2026-11-10")
        self.assertEqual(result["reporting_period"], "2026-09-30")

    def test_cutoff_requires_actual_ownership_cover_period(self):
        old = classify("no_normalized_document", None, self.archive,
                       submission(self.accession, "2025-06-30"), "2025-09-30")
        new = classify("no_normalized_document", None, self.archive,
                       submission(self.accession, "2025-09-30"), "2025-09-30")
        self.assertEqual(old["classification"], "reporting_period_before_cutoff")
        self.assertEqual(new["classification"], "normalization_gap_in_scope")

    def test_excludes_undownloaded_rows_and_refuses_header_identity_mismatch(self):
        missing = {**self.archive, "accession": "0001710785-26-000009", "status": "pending"}
        counts, groups = gap_inventory([self.catalogue, missing], {self.accession: self.archive},
                                       "2026-10-01", "2027-01-01")
        self.assertEqual(dict(counts), {"metadata_conflict": 1, "not_archived": 1})
        self.assertEqual(len(groups[None]), 1)
        with self.assertRaisesRegex(ValueError, "identifiers disagree"):
            classify("metadata_conflict", self.catalogue, self.archive,
                     submission(missing["accession"], "2026-09-30"), "2025-09-30")
