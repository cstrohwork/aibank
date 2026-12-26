"""Run with R59_INPUT_DIR pointing to the exact retained inputs."""
import copy
import hashlib
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
import verify as v

ROOT = Path(os.environ["R59_INPUT_DIR"])

class ExceptionTests(unittest.TestCase):
    def setUp(self):
        self.receipt = v.verify(ROOT)

    def test_original_hold_and_nonadmission(self):
        e = self.receipt["typed_exception_metadata_not_released"]
        self.assertFalse(e["canonical_eligible"])
        self.assertFalse(e["source_position_verified"])
        self.assertEqual(e["disposition"], v.legacy_hold(v.SOURCE, v.RECORD, v.SOURCE_HASH))
        self.assertEqual(v.legacy_hold(v.SOURCE, v.RECORD, "otherhash"), e["disposition"])
        self.assertEqual(v.legacy_hold(v.SOURCE, "different", v.SOURCE_HASH), e["disposition"])
        self.assertEqual(v.legacy_hold(v.SOURCE, "different", "otherhash"), "not_evaluated")
        self.assertEqual(v.legacy_hold("different", v.RECORD, v.SOURCE_HASH), "not_evaluated")

    def test_date_semantics(self):
        e = self.receipt["typed_exception_metadata_not_released"]
        self.assertEqual((e["threshold_crossing_date"], e["issuer_notified_date"], e["public_document_date"]),
                         ("2026-12-04", "2026-12-07", "2026-12-08"))
        for name in ("portfolio_as_of_date", "original_public_filing_date",
                     "latest_position_specific_amendment_date", "trade_date", "retrieved_at",
                     "native_currency", "shares", "market_value", "canonical_security_id",
                     "canonical_holder_id", "parent_id", "beneficial_ownership"):
            self.assertIsNone(e[name], name)

    def test_scope_not_additive(self):
        c = self.receipt["coverage_reconciliation"]
        self.assertEqual(c["retained_stage_verified"] + c["retained_unresolved_selected"]
                         + c["legacy_explicit_hold_not_stage_verified"], c["historical_inventory_selected"])
        self.assertEqual(c["retained_stage_verified"], c["retained_stage_quarantined"])
        self.assertEqual(c["new_positions"], 0)
        self.assertIsNone(c["marketwide_denominator"])
        self.assertEqual(c["canonical_eligible"], 0)

    def test_exact_replay(self):
        self.assertEqual(self.receipt, v.verify(ROOT))

    def check_tamper(self, file, error):
        with tempfile.TemporaryDirectory() as td:
            copyroot = Path(td)
            for name in [*v.PINS, "health.zip"]:
                shutil.copyfile(ROOT / name, copyroot / name)
            original = (ROOT / file).read_bytes()
            altered = bytearray(original)
            altered[len(altered)//2] ^= 1
            (copyroot / file).write_bytes(altered)
            with self.assertRaisesRegex(ValueError, error):
                v.verify(copyroot)
            self.assertEqual((ROOT/file).read_bytes(), original)

    def test_status_tamper_rejected(self):
        self.check_tamper("status.json", "Git object mismatch")

    def test_r58_pin_tamper_rejected(self):
        self.check_tamper("r58-pins.json", "Git object mismatch")

    def test_health_zip_tamper_rejected(self):
        self.check_tamper("health.zip", "health archive digest mismatch")

if __name__ == "__main__":
    unittest.main(verbosity=2)
