import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from npx_cycle import cycle_status

def header(value):
    return b"<SEC-HEADER>\nCONFORMED PERIOD OF REPORT: " + value + b"\n</SEC-HEADER>"

class CycleTests(unittest.TestCase):
    def test_target(self):
        self.assertEqual(cycle_status(header(b"20260630")), "confirmed")
    def test_prior(self):
        self.assertEqual(cycle_status(header(b"20250630")), "out_of_cycle")
    def test_invalid(self):
        self.assertEqual(cycle_status(header(b"20260230")), "unverified")
    def test_missing_header(self):
        self.assertEqual(cycle_status(b"CONFORMED PERIOD OF REPORT: 20260630"), "unverified")
    def test_conflict(self):
        self.assertEqual(cycle_status(b"<SEC-HEADER>\nCONFORMED PERIOD OF REPORT: 20260630\nCONFORMED PERIOD OF REPORT: 20250630\n</SEC-HEADER>"), "unverified")
