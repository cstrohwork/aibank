import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from stage_fsma_shareholding import parse_snapshot, source_number, StageError
from fetch_fsma_shareholding import documents

SAMPLE = """Financial Services and Markets Authority
Overview of the current shareholding structure
resulting from the notifications filed with the FSMA
Example issuer
Overview of 22/12/2026
Current denominator: 10.000
Notification of 20/08/2026   Denominator on 20/08/2026 : 10.000
Voting rights
Holder(s) of voting rights  Number of voting rights  % of voting rights
  1 Example parent
    Example manager            400        4,00%
    Example multiline          100        1,00%
    continuation
                  TOTAL voting rights           500          5,00%
Equivalent financial instruments
Holder(s) of equivalent financial instruments  Number of voting rights  % of voting rights
  1 Example manager           200        2,00%
   TOTAL voting rights that may be acquired by    200   2,00%
   exercising the equivalent financial instruments
   GRAND TOTAL              700       7,00%
"""

class TestFSMA(unittest.TestCase):
    def test_components_not_totals_or_shares(self):
        rows, entities, securities, quarantine, meta = parse_snapshot(SAMPLE, "src", "0123456789")
        self.assertEqual(len(rows), 2)
        self.assertEqual(len(entities), 1)
        self.assertEqual(meta["snapshot_overview_date"], "2026-12-22")
        self.assertTrue(meta["notification_checks"][0]["passed"])
        self.assertEqual({r["voting_rights"] for r in rows}, {"400", None})
        self.assertEqual({r["equivalent_instrument_voting_rights"] for r in rows}, {"200", None})
        self.assertTrue(all(r["shares"] is None and r["trade_date"] is None and r["original_public_filing_date"] is None and r["ultimate_parent_id"] is None for r in rows))
        self.assertEqual(rows[0]["portfolio_as_of_date"], "2026-08-20")
        self.assertIsNone(securities[0]["reported_isin"])
        self.assertIn("possible_wrapped_name_or_unquantified_holder", {q["reason"] for q in quarantine})
    def test_mismatch_quarantines_entire_notification(self):
        rows, _, _, quarantine, meta = parse_snapshot(SAMPLE.replace("500          5,00%", "501          5,01%"), "src", "0123456789")
        self.assertEqual(rows, [])
        self.assertFalse(meta["notification_checks"][0]["passed"])
        self.assertEqual(quarantine[0]["reason"], "notification_total_or_percentage_mismatch")
    def test_source_origin(self):
        path = "/sites/default/files/issuers/files/0123456789_en.pdf"
        self.assertEqual(source_number("https://www.fsma.be"+path), "0123456789")
        with self.assertRaises(StageError):
            source_number("https://example.com"+path)
        self.assertEqual(len(documents(f'<a href="{path}">a</a><a href="{path}">b</a>'.encode())), 1)
    def test_invalid_date(self):
        with self.assertRaises(StageError):
            parse_snapshot(SAMPLE.replace("20/08/2026", "24/12/2026"), "src", "0123456789")

if __name__ == "__main__":
    unittest.main()
