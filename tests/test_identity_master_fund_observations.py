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
            "series_id": None,
            "series_name_reported": "N/A",
            "series_lei_reported": "N/A",
        }

    def project(self, document):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            funds = root / "funds"
            funds.mkdir()
            (funds / "index.json").write_text(json.dumps({"funds": [self.row]}))
            if document is not None:
                (funds / "selected.json").write_text(json.dumps(document))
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
