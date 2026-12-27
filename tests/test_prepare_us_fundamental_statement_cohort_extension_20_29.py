import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import prepare_us_fundamental_statement_cohort_extension_20_29 as s

class Extension(unittest.TestCase):
    def test_scope_unique_and_pinned(self):
        self.assertEqual(len(set(s.SCOPE)),40)
        self.assertEqual(len(s.PRIOR),3)
        self.assertIn("prepare_us_fundamental_statement_cohort_extension.py",s.PINS)

    def test_prior_overlap_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)
            names=list(s.PRIOR)
            for n in names:
                (p/n).write_text(json.dumps({"cohorts":[{"ciks":["0000000001"]}]}))
            with patch.object(s,"PRIOR",{n:s.w.pin(p/n)["sha256"] for n in names}):
                with self.assertRaisesRegex(ValueError,"prior_issuer_overlap"):
                    s.verify_previous(p)

    def test_prior_pin_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)
            for n in s.PRIOR:
                (p/n).write_text("{}")
            with self.assertRaisesRegex(ValueError,"prior_receipt_pin"):
                s.verify_previous(p)

    def test_source_manifest_rejects_missing(self):
        with patch.object(s,"verify_previous"):
            with tempfile.TemporaryDirectory() as t:
                with self.assertRaisesRegex(ValueError,"source_manifest_scope"):
                    s.prepare(Path(t),{"companyfacts":[],"filed_statements":[]},Path(t),Path(t))
