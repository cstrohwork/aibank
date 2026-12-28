import sys
from pathlib import Path
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_ownership_october_fund_scoped_handoffs_09 as s

class Scope09(unittest.TestCase):
    def test_disjoint_and_pins(self):
        self.assertFalse(set(s.SCOPE)&(set(s.p.SCOPE)|set(s.prior.SCOPE)|set(s.h.SCOPE)|set(s.scope04.SCOPE)|set(s.scope05.SCOPE)|set(s.scope06.SCOPE)|set(s.scope07.SCOPE)|set(s.scope08.SCOPE)))
        self.assertEqual(sum(x[2] for x in s.SCOPE.values()),242)
        self.assertEqual(s.h.pin(Path(s.prior.__file__).read_bytes())["git_blob"],s.PRIOR_CODE_BLOB)
    def test_overlap_fails_before_read(self):
        with patch.object(s,"SCOPE",s.scope08.SCOPE):
            with self.assertRaisesRegex(ValueError,"prior_scope_overlap"):s.verify_scope(Path("/not-exists"))
    def test_pins_restored_after_failure(self):
        attrs=("MAIN","LEDGER_BLOB","LEDGER_SHA","NORMALIZED_TREE","FUND_TREE")
        before={k:getattr(s.h,k) for k in attrs};scope=s.p.SCOPE
        def error(*args):
            self.assertEqual(s.p.SCOPE,s.SCOPE)
            for k in attrs:self.assertEqual(getattr(s.h,k),getattr(s,k))
            raise ValueError("bounded failure")
        with patch.object(s,"verify_scope"),patch.object(s.p,"prepare",side_effect=error):
            with self.assertRaisesRegex(ValueError,"bounded failure"):s.prepare(None,None,None)
        self.assertIs(s.p.SCOPE,scope)
        self.assertEqual({k:getattr(s.h,k) for k in attrs},before)

    def pilot_fixture(self):
        r={"accession":"x","source_row":1,"cusip_reported":"037833100","security_id_candidate":"cusip:037833100",
           "reporter_id":"series:x","quantity":"1","value_usd":"2","public_filing_date":"2026-12-23",
           "accepted_at":"2026-12-23T17:15:10-05:00","portfolio_date":"2026-10-31","source_url":"https://example.com",
           "source_row_xml_sha256":"x","normalized_row_sha256":"y","raw_submission_sha256":"z",
           "candidate_status":"source_witnessed_admission_candidate","holds":[]}
        c={"accession":"x","source_row":1,"security_id":"cusip:037833100","reporter_id":"series:x",
           "shares":"1","value_usd":"2","filing_date":"2026-12-23","report_period":"2026-10-31","source_url":"https://example.com"}
        return r,c
    def test_pilot_direct_cursor_not_approval(self):
        r,c=self.pilot_fixture()
        v=s.pilot_review_cursor([r],[c],[c])
        self.assertEqual(v[0]["ticker"],"AAPL");self.assertEqual(v[0]["canonical_admitted"],0)
        self.assertEqual(v[0]["independent_review"],"pending")
        self.assertEqual(v[0]["reciprocal_source_candidate"],c)
    def test_pilot_held_not_reciprocal_and_no_trade_inference(self):
        r,c=self.pilot_fixture();r.update(candidate_status="held",holds=["blocked"])
        v=s.pilot_review_cursor([r],[],[])
        self.assertIsNone(v[0]["reciprocal_source_candidate"])
        with self.assertRaisesRegex(ValueError,"pilot_candidate_scope"):
            s.pilot_review_cursor([r],[c],[c])
        r["trade_date"]="2026-10-31"
        with self.assertRaisesRegex(ValueError,"pilot_dates"):
            s.pilot_review_cursor([r],[],[])
    def test_pilot_rejects_reciprocal_mismatch(self):
        r,c=self.pilot_fixture()
        with self.assertRaisesRegex(ValueError,"pilot_reciprocal_mismatch"):
            s.pilot_review_cursor([r],[c],[{**c,"shares":"9"}])
        with self.assertRaisesRegex(ValueError,"pilot_source_link"):
            s.pilot_review_cursor([r],[{**c,"shares":"9"}],[{**c,"shares":"9"}])

    def test_git_tree_digest_order_and_content(self):
        import hashlib
        a="ab"*20;b="cd"*20
        raw=b"100644 a\0"+bytes.fromhex(a)+b"100644 b\0"+bytes.fromhex(b)
        expected=hashlib.sha1(b"tree "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
        self.assertEqual(s.git_tree_digest({"b":b,"a":a}),expected)
        self.assertNotEqual(s.git_tree_digest({"a":b,"b":a}),expected)

    def test_delta_pin_rejects_modified_manifest(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"delta-pins.json").write_text("{}")
            with self.assertRaisesRegex(ValueError,"delta_manifest_pin"):
                s.reconcile_normalized_delta(root,{})
