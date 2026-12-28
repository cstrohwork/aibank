import gzip
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import prepare_ownership_current_october_missing_selected_scope12 as m

class ScopeTest(unittest.TestCase):
    def test_portable_writer(self):
        with tempfile.TemporaryDirectory() as d, patch("gzip.compress",side_effect=AssertionError("OS-dependent writer")):
            p=Path(d)/"a.gz";q=Path(d)/"b.gz"
            self.assertEqual(m.portable_jsonl(p,[{"a":1}]),m.portable_jsonl(q,[{"a":1}]))
            self.assertEqual(p.read_bytes()[9],255)
            self.assertEqual(gzip.decompress(p.read_bytes()),b'{"a":1}\n')
    def row(self,**kw):
        x={k:"source" for k in ("accession","reporter_id","quantity","value_usd","portfolio_date",
             "public_filing_date","accepted_at","source_url","source_row_xml_sha256","raw_submission_sha256","normalized_row_sha256")}
        x.update(candidate_status="held",holds=["selected_current_snapshot_missing"],
                 source_ready_before_selected_view=True,source_reported_investment_country="US",
                 security_id_candidate="cusip:037833100",source_row=1)
        x.update(kw);return x
    def test_review_not_admission(self):
        a,b=m.review_pointers([self.row()])
        self.assertEqual(a,b);self.assertFalse(a[0]["canonical_eligible"])
        self.assertEqual(a[0]["status"],"source_only_review_pointer")
        self.assertIsNone(a[0]["latest_position_specific_update"])
    def test_no_non_us_or_held_sources(self):
        self.assertEqual(m.review_pointers([self.row(source_ready_before_selected_view=False),
                    self.row(source_reported_investment_country="GB")]),([],[]))
    def test_reject_admission_date_inference_and_duplicate(self):
        for x in (self.row(candidate_status="source_witnessed_admission_candidate"),
                  self.row(trade_date="2026-10-31"),self.row(holds=[])):
            with self.assertRaises(ValueError):m.review_pointers([x])
        with self.assertRaisesRegex(ValueError,"pointer_unique"):m.review_pointers([self.row(),self.row()])

    def test_exact_non_month_end_retained(self):
        self.assertEqual(m.PERIODS["0000940400-26-051189"],"2026-10-30")
        self.assertEqual(sum(v=="2026-10-31" for v in m.PERIODS.values()),2)
