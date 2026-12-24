from datetime import date
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import test_recover_ownership_acceptance as fixture
from rebase_ownership_acceptance import rebase
from recover_ownership_acceptance import LEDGER, recover


class RebaseOwnershipAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.sample = fixture.RecoverAcceptanceTests()
        self.addCleanup(self.sample.doCleanups)
        self.sample.setUp()
        self.period = date(2025, 12, 31)
        self.baseline = recover(self.sample.checkout, self.sample.revision, self.period, [self.sample.shard])

    def receipt(self, value, filename="receipt.json"):
        payload = json.dumps(value, sort_keys=True).encode()
        path = self.sample.root / filename
        path.write_bytes(payload)
        return path, sha256(payload).hexdigest()

    def commit(self):
        self.sample.git("add", ".")
        self.sample.git("-c", "user.name=Ownership QA", "-c", "user.email=qa@example.invalid",
                        "commit", "-qm", "Advance archive")
        return self.sample.git("rev-parse", "HEAD").strip()

    def test_revalidates_exact_evidence_after_unrelated_ledger_growth(self):
        ledger = self.sample.checkout / LEDGER
        entries = json.loads(gzip.decompress(ledger.read_bytes()))
        entries["0000000123-26-099999"] = {"status": "pending"}
        ledger.write_bytes(gzip.compress(json.dumps(entries).encode(), mtime=0))
        new_pin = self.commit()
        source = self.receipt(self.baseline)
        plan = rebase(self.sample.checkout, new_pin, self.period, [source, source], plan=True)
        self.assertEqual(plan["normalized_paths"], 2)
        self.assertEqual(len(plan["required_blobs"]), 2)
        result = rebase(self.sample.checkout, new_pin, self.period, [source, source])
        self.assertEqual(result["source_revision"], new_pin)
        self.assertEqual(result["recovered"], self.baseline["recovered"])
        self.assertEqual(result["held"], self.baseline["held"])
        self.assertEqual(result["rebased_from"][source[1]]["source_revision"], self.sample.revision)
        self.assertNotEqual(result["ledger_sha256"], self.baseline["ledger_sha256"])

    def test_rejects_normalized_bytes_changed_between_revisions(self):
        source = self.receipt(self.baseline)
        path = self.sample.paths[1]
        doc = json.loads(gzip.decompress(path.read_bytes()))
        doc["holdings"].append({"cusip": "037833100"})
        path.write_bytes(gzip.compress(json.dumps(doc).encode(), mtime=0))
        new_pin = self.commit()
        with self.assertRaisesRegex(ValueError, "target normalized filing bytes changed"):
            rebase(self.sample.checkout, new_pin, self.period, [source])

    def test_identical_accessions_keep_both_origin_pins_without_duplicate_rows(self):
        (self.sample.checkout / "unrelated.txt").write_text("A different archive commit.\n")
        target = self.commit()
        repeated = recover(self.sample.checkout, target, self.period, [self.sample.shard])
        source = self.receipt(self.baseline)
        other = self.receipt(repeated, "repeated.json")
        result = rebase(self.sample.checkout, target, self.period, [source, other])
        self.assertEqual(result["recovered"], self.baseline["recovered"])
        self.assertEqual(result["held"], self.baseline["held"])
        self.assertEqual(set(result["rebased_from"]), {source[1], other[1]})
        self.assertEqual(result, rebase(self.sample.checkout, target, self.period, [other, source]))

    def test_rejects_target_raw_provenance_change(self):
        source = self.receipt(self.baseline)
        ledger = self.sample.checkout / LEDGER
        rows = json.loads(gzip.decompress(ledger.read_bytes()))
        rows["0000000123-26-000001"]["release_asset_sha256"] = "f" * 64
        ledger.write_bytes(gzip.compress(json.dumps(rows).encode(), mtime=0))
        new_pin = self.commit()
        with self.assertRaisesRegex(ValueError, "target raw provenance changed"):
            rebase(self.sample.checkout, new_pin, self.period, [source])

    def test_rejects_conflicting_dates_and_portfolio_mismatch(self):
        source = self.receipt(self.baseline)
        conflicting = json.loads(source[0].read_bytes())
        conflicting["recovered"]["0000000123-26-000001"]["knowledge_date"] = "2026-06-17"
        other = self.receipt(conflicting, "conflict.json")
        with self.assertRaisesRegex(ValueError, "conflicting prior receipt evidence"):
            rebase(self.sample.checkout, self.sample.revision, self.period, [source, other])
        with self.assertRaisesRegex(ValueError, "different portfolio date"):
            rebase(self.sample.checkout, self.sample.revision, date(2026, 3, 31), [source])


if __name__ == "__main__":
    unittest.main()
