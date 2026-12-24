import sys
import json
import tempfile
from unittest.mock import patch
from types import SimpleNamespace
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from stage_fsma_shareholding import parse_snapshot, source_number, StageError, stage
from fetch_fsma_shareholding import documents, select_disjoint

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
        self.assertIsNone(rows[0]["portfolio_as_of_date"])
        self.assertEqual(rows[0]["reported_notification_date"], "2026-08-20")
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
    def test_capture_availability_conservative_and_no_portfolio_date(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);src=p/"source.pdf";src.write_bytes(b"%PDF-fixture")
            with patch("stage_fsma_shareholding.subprocess.run",return_value=SimpleNamespace(stdout=SAMPLE.encode())):
                out=stage(src,p/"staged","https://www.fsma.be/sites/default/files/issuers/files/0123456789_en.pdf",
                          "2026-12-23T14:00:00+00:00")
            rows=[json.loads(x) for x in (out/"positions.jsonl").read_text().splitlines()]
            doc=json.loads((out/"source_documents.jsonl").read_text())
            for row in rows:
                self.assertIsNone(row["portfolio_as_of_date"])
                self.assertIsNone(row["original_public_filing_date"])
                self.assertEqual(row["reported_notification_date"],"2026-08-20")
                self.assertEqual(row["public_observed_at"],"2026-12-23T14:00:00+00:00")
                self.assertEqual(row["source_vintage_available_from"],"2026-12-23T14:00:01+00:00")
                self.assertEqual(row["source_vintage_available_from"],doc["source_vintage_available_from"])
    def test_disjoint_frozen_selector(self):
        self.assertEqual(select_disjoint(dict.fromkeys('abcdef'),['b','d'],3),['a','c','e'])
        for bad in (['b','b'],['z']):
            with self.assertRaises(ValueError):select_disjoint(dict.fromkeys('abcdef'),bad,3)
        with self.assertRaises(ValueError):select_disjoint(dict.fromkeys('abcdef'),[],13)
    def test_empty_printed_overview_held_not_zero(self):
        base = SAMPLE.split("Notification of ",1)[0]
        rows, entities, securities, held, meta = parse_snapshot(base+"\n    1/1\n", "src", "0123456789")
        self.assertEqual(rows, [])
        self.assertEqual(entities, [])
        self.assertEqual(len(securities), 1)
        self.assertEqual(held[0]["reason"], "no_printed_notification_blocks")
        self.assertIn("not evidence of zero ownership", held[0]["limitation"])
        self.assertEqual(meta["snapshot_current_denominator"], 10000)
        self.assertEqual(meta["notification_count"], 0)
        self.assertEqual(meta["notification_checks"], [])
        self.assertIn("held_not_zero", meta["snapshot_content_status"])
        for extra in ("", "unrecognized body\n1/1", "1/2", "Notification of 20/08/2026\n1/1"):
            with self.subTest(extra=extra), self.assertRaises(StageError):
                parse_snapshot(base+extra, "src", "0123456789")
    def test_invalid_date(self):
        with self.assertRaises(StageError):
            parse_snapshot(SAMPLE.replace("20/08/2026", "24/12/2026"), "src", "0123456789")

if __name__ == "__main__":
    unittest.main()
