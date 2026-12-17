"""Offline regression tests for N-PX discovery. No SEC requests."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from discover_npx import parse_index

HEADER = "CIK|Company Name|Form Type|Date Filed|Filename\n-----\n"
def row(form="N-PX", date="2026-08-01", path="edgar/data/123/0000000123-26-000001.txt"):
    return f"123|Example Fund|{form}|{date}|{path}\n"

class DiscoveryTests(unittest.TestCase):
    def test_original_and_amendment(self):
        records = list(parse_index(HEADER + row() + row("N-PX/A", path="edgar/data/123/0000000123-26-000002.txt") + row("13F-HR")))
        self.assertEqual([r["form"] for r in records], ["N-PX", "N-PX/A"])
        self.assertTrue(all(r["cycle_status"] == "unverified" for r in records))
        self.assertEqual(records[0]["accession"], "0000000123-26-000001")
        self.assertEqual(records[0]["source"], "https://www.sec.gov/Archives/edgar/data/123/0000000123-26-000001.txt")
    def test_missing_header(self):
        with self.assertRaises(ValueError):
            list(parse_index("Access denied"))
    def test_bad_path(self):
        with self.assertRaises(ValueError):
            list(parse_index(HEADER + row(path="https://example.com/file.txt")))
    def test_bad_date(self):
        with self.assertRaises(ValueError):
            list(parse_index(HEADER + row(date="2026-99-01")))
    def test_empty_index(self):
        self.assertEqual(list(parse_index(HEADER)), [])
    def test_malformed_row(self):
        with self.assertRaises(ValueError):
            list(parse_index(HEADER + "123|broken"))

if __name__ == "__main__":
    unittest.main()
