from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from verify_ownership_d1_originals import verify_originals


class VerifyOwnershipD1OriginalsTests(unittest.TestCase):
    def setUp(self):
        self.firm = {
            "accession": "0000000001-26-000001", "manager_cik": "0000000001", "report_date": "2026-09-30",
            "normalized_sha256": "a" * 64, "cover_sha256": "b" * 64, "table_sha256": "c" * 64,
            "verified_positions": [[1, "49271V100", "5", "100"]],
        }
        self.fund = {
            "accession": "0000000002-26-000001", "series_id": "S000000001", "report_date": "2026-09-30",
            "normalized_sha256": "d" * 64, "xml_sha256": "e" * 64,
            "verified_positions": [[2, "49271V100", "3.5000", "69.375"]],
        }
        self.audit = {
            "period": "2026-09-30", "coverage": {"firm:KDP": 1, "fund:KDP": 1},
            "filings": {doc["accession"]: doc["normalized_sha256"] for doc in (self.firm, self.fund)},
            "rows": [
                ["firm", "cusip:49271V100", "cik:0000000001", "Manager", "2026-09-30", "5", "100.00",
                 self.firm["accession"], 1, "2026-11-01", "https://www.sec.gov/Archives/edgar/data/1/firm.txt"],
                ["fund", "cusip:49271V100", "series:S000000001", "Fund", "2026-09-30", "3.5", "69.375000",
                 self.fund["accession"], 2, "2026-11-02", "https://www.sec.gov/Archives/edgar/data/2/fund.txt"],
            ],
        }

    def verify(self):
        return verify_originals(self.audit, [self.firm, self.fund])

    def test_reconciles_both_lanes_with_exact_decimal_equality(self):
        self.assertEqual(self.verify(), {"verified_positions": 2, "by_lane": {"firm": 1, "fund": 1},
                                        "coverage": {"firm:KDP": 1, "fund:KDP": 1}})

    def test_requires_evidence_for_every_accession(self):
        with self.assertRaisesRegex(ValueError, "missing SEC XML receipt"):
            verify_originals(self.audit, [self.firm])
        with self.assertRaisesRegex(ValueError, "duplicate or unexpected"):
            verify_originals(self.audit, [self.firm, self.firm])

    def test_rejects_changed_value_or_identity_at_same_ordinal(self):
        self.fund["verified_positions"][0][3] = "69.376"
        with self.assertRaisesRegex(ValueError, "candidate position differs"):
            self.verify()
        self.fund["verified_positions"][0][3] = "69.375"
        self.fund["series_id"] = "S000000002"
        with self.assertRaisesRegex(ValueError, "candidate position differs"):
            self.verify()

    def test_rejects_a_receipt_from_a_different_archive_or_period(self):
        self.firm["normalized_sha256"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "source pin differs"):
            self.verify()
        self.firm["normalized_sha256"] = "a" * 64
        self.firm["report_date"] = "2026-06-30"
        with self.assertRaisesRegex(ValueError, "another period"):
            self.verify()
