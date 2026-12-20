from datetime import date
import gzip
import hashlib
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from verify_13f_filing_periods import read_pinned_json, reconcile_periods


class Verify13FFilingPeriodsTests(unittest.TestCase):
    def setUp(self):
        target = "0000000100-26-000002"
        older = "0000000100-26-000001"
        self.catalogue = [
            {"accession": target, "cik": "100", "form": "13F-HR", "filing_date": "2026-11-10"},
            {"accession": older, "cik": "100", "form": "13F-HR/A", "filing_date": "2026-11-05"},
        ]
        self.recent = {
            "accessionNumber": [target, older, "0000000100-26-000000"],
            "form": ["13F-HR", "13F-HR/A", "8-K"],
            "filingDate": ["2026-11-10", "2026-11-05", "2026-09-20"],
            "reportDate": ["2026-09-30", "2025-03-31", ""],
        }
        self.submissions = {"cik": "0000000100", "filings": {"recent": self.recent}}

    def reconcile(self):
        return reconcile_periods(self.catalogue, self.submissions, cik="100",
                                 period=date(2026, 9, 30), start=date(2026, 10, 1), end=date(2026, 12, 20))

    def test_uses_report_period_to_classify_an_amendment_filed_in_the_same_window(self):
        receipt = self.reconcile()
        self.assertEqual(receipt["verified_filings"], 2)
        self.assertEqual([r["accession"] for r in receipt["target_period"]], ["0000000100-26-000002"])
        self.assertEqual([r["report_date"] for r in receipt["other_periods"]], ["2025-03-31"])

    def test_rejects_a_catalogue_missing_an_official_amendment(self):
        self.catalogue.pop()
        with self.assertRaisesRegex(ValueError, "Missing from catalogue"):
            self.reconcile()

    def test_rejects_conflicting_form_and_unresolved_report_period(self):
        self.catalogue[1]["form"] = "13F-HR"
        with self.assertRaisesRegex(ValueError, "date or form differs"):
            self.reconcile()
        self.recent["reportDate"][1] = ""
        with self.assertRaisesRegex(ValueError, "report period is missing"):
            self.reconcile()

    def test_rejects_truncated_history_and_wrong_filer(self):
        self.recent["filingDate"][2] = "2026-10-02"
        with self.assertRaisesRegex(ValueError, "do not cover the start"):
            self.reconcile()
        self.submissions["cik"] = "0000000101"
        with self.assertRaisesRegex(ValueError, "different filer"):
            self.reconcile()

    def test_checks_compressed_input_bytes_before_reading(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "catalogue.json.gz"
            payload = gzip.compress(b"[]")
            path.write_bytes(payload)
            self.assertEqual(read_pinned_json(path, hashlib.sha256(payload).hexdigest()), [])
            with self.assertRaisesRegex(ValueError, "checksum differs"):
                read_pinned_json(path, "0" * 64)


if __name__ == "__main__":
    unittest.main()
