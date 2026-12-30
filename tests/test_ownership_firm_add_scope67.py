import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_ownership_firm_add_scope67 as bridge


class FirmAdd(unittest.TestCase):
    def setUp(self):
        self.line = dict(cusip="49271V100", issuer="test", shares="1", value_usd=25,
                         share_type="SH", put_call="", **{"class": "COM"})
        self.base = dict(manager_cik="0000000002", accession="first", filing_date="2026-10-01",
                         holdings=[self.line], manager_name="Manager", source="fixture")
        self.add = dict(self.base, accession="second", filing_date="2026-10-02",
                        holdings=[dict(self.line, issuer="alias")])
        self.row = ["cusip:037833100", "test", "cik:0000000002", "Manager", "1", "25",
                    "second", 2, "2026-10-02", "fixture", bridge.PERIOD, "add"] + [None]*4

    def records(self, rows=None):
        return list(bridge.reconcile(dict(original=self.base, add=self.add), rows or {}))

    def test_repeated_base_with_new_residual(self):
        self.add["holdings"].append(dict(self.line, cusip="037833100"))
        a, b, c = self.records({("second", 2): self.row})
        self.assertEqual(a["paired_accession_ordinal_same_label"], ["first", 1, False])
        self.assertEqual(b["disposition"], "hold_residual")
        self.assertEqual(c["disposition"], "paired_original")
        self.assertIsNone(b["first_public_filed_on"])

    def test_cannot_publish_one_leg(self):
        with self.assertRaisesRegex(ValueError, "unexpected inclusion"):
            self.records({("first", 1): self.row})

    def test_no_fuzzy_matching(self):
        for delta in ({"class": "A"}, {"value_usd": 26}, {"shares": "2"}):
            self.add["holdings"] = [dict(self.line, **delta)]
            with self.assertRaisesRegex(ValueError, "omission"):
                self.records()

    def test_wrong_manager_or_order(self):
        for delta in (dict(manager_cik="0000000003"), dict(filing_date="2026-10-01")):
            self.add = dict(self.base, **delta)
            with self.assertRaisesRegex(ValueError, "order or CIK"):
                self.records()

    def test_multiplicity(self):
        self.add["holdings"].append(self.line)
        with self.assertRaisesRegex(ValueError, "multiplicity"):
            self.records()

    def test_instrument_exclusion(self):
        self.add["holdings"].append(dict(self.line, put_call="Put"))
        self.assertEqual(self.records()[1]["disposition"], "Put")

    def test_partial_overlap_requires_separate_review(self):
        self.base["holdings"].append(dict(self.line, cusip="037833100"))
        with self.assertRaisesRegex(ValueError, "partial base"):
            self.records()

    def test_wrong_economics_or_invented_clock(self):
        self.add["holdings"].append(dict(self.line, cusip="037833100"))
        for i, v in ((5, "26"), (12, "2026-10-02")):
            row = self.row.copy()
            row[i] = v
            with self.assertRaisesRegex(ValueError, "proposal tuple"):
                self.records({("second", 2): row})
