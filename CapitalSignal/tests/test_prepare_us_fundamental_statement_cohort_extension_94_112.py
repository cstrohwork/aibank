import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_statement_cohort_extension_94_112 as s

class RetainedGitCacheExtension94(unittest.TestCase):
    def test_scope_unique_and_pinned(self):
        self.assertEqual(len(set(s.SCOPE)),76)
        self.assertEqual(len(s.PRIOR),9)
        self.assertEqual(len(s.FOREIGN_STAGED),42)
        self.assertFalse(set(s.SCOPE)&s.FOREIGN_STAGED)
        self.assertIn("prepare_us_fundamental_statement_cohort_extension_78_93.py",s.PINS)

    def test_excluded_form_scope_required(self):
        with self.assertRaisesRegex(ValueError,"excluded_exact_scope"):
            s.verify_excluded(Path("/nonexistent"),{})

    def test_prior_overlap_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)
            for n in s.PRIOR:
                (p/n).write_text(json.dumps({"cohorts":[{"ciks":["0000000001"]}]}))
            with patch.object(s,"PRIOR",{n:s.w.pin(p/n)["sha256"] for n in s.PRIOR}):
                with self.assertRaisesRegex(ValueError,"prior_issuer_overlap"):
                    s.verify_previous(p)

    def test_manifest_rejects_missing(self):
        with patch.object(s,"verify_previous"):
            with tempfile.TemporaryDirectory() as t:
                with self.assertRaisesRegex(ValueError,"source_manifest_scope"):
                    s.prepare(Path(t),{"companyfacts":[],"filed_statements":[]},Path(t),Path(t))

    def fake_issuer(self):
        def v():
            return {"dispositions":[{"disposition":"candidate"}]+[{"disposition":"source_hold"}]*39,
                    "fiscal_anchor_witnesses":{"revenue":{"input":{"accession":"a"}}},
                    "view":{"statements":{"income":[{"observation":{"inputs":[{"accession":"a"}]}},{"observation":None}]}}}
        return {"source_pins":{"companyfacts":{"bytes":7,"git_blob":"x","sha256":"y"}},
                "periods":{"annual":v(),"quarterly":v()}}
    def test_cursor_conserves_counts_and_is_pending(self):
        i=self.fake_issuer();screen=[{"period_type":p,"status":"held"} for p in i["periods"]]
        u=s.review_unit("0000000001",i,"cohort.json",screen)
        self.assertEqual(u["counts"],{"candidate":2,"source_hold":78})
        self.assertEqual(u["candidate_source_refs"],2)
        self.assertEqual(u["fiscal_anchor_refs"],2)
        self.assertEqual(u["distinct_candidate_accessions"],1)
        self.assertEqual(u["issuer_view_sha256"],s.w.digest(i))
        self.assertEqual(u["independent_review"],"pending")
        self.assertEqual(u["canonical_admitted"],0)

    def test_cursor_rejects_lost_slot(self):
        i=self.fake_issuer();i["periods"]["annual"]["dispositions"].pop()
        screen=[{"period_type":p,"status":"held"} for p in i["periods"]]
        with self.assertRaisesRegex(ValueError,"review_slot_denominator"):
            s.review_unit("0000000001",i,"cohort.json",screen)

    def test_duplicate_source_pin_fails_closed(self):
        pins={"companyfacts":[{"path":c+".json.gz"} for c in s.SCOPE]+[{"path":s.SCOPE[0]+".json.gz"}],"filed_statements":[]}
        with patch.object(s,"verify_previous"):
            with tempfile.TemporaryDirectory() as t:
                with self.assertRaisesRegex(ValueError,"source_manifest_scope"):
                    s.prepare(Path(t),pins,Path(t),Path(t))
