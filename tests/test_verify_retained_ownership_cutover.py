from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from verify_retained_ownership_cutover import bound_receipt


class RetainedCutoverProofTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.proof = self.root / "stage.zip"
        self.hold = self.root / "hold.json"
        self.hold.write_text(json.dumps({"report_period": "2026-09-30",
                                        "filings": [{"accession": "a", "source_rows": 3}]}))
        self.prior = {
            "tag": "before", "report_period": "2026-09-30",
            "published": {"firm": {"position_rows": 3}, "fund": {"position_rows": 2}},
            "assets": {"ownership-fund.parquet": {"bytes": 25, "sha256": "a" * 64}},
        }
        prior_raw = (json.dumps(self.prior) + "\n").encode()
        self.prior_pin = sha256(prior_raw).hexdigest()
        hold_pin = sha256(self.hold.read_bytes()).hexdigest()
        self.delta = {"predecessor_tag": "before", "predecessor_manifest_sha256": sha256(prior_raw[:-1]).hexdigest(),
                      "hold_manifest_sha256": hold_pin, "filings": 1, "source_rows_on_hold": 3,
                      "removed_served_rows": 2, "new_admitted_rows": 0}
        self.candidate = {**self.prior, "tag": "after",
                          "published": {"firm": {"position_rows": 1}, "fund": {"position_rows": 2}},
                          "retained_role_correction": self.delta}
        candidate_raw = json.dumps(self.candidate).encode()
        self.candidate_pin = sha256(candidate_raw).hexdigest()
        self.build = {"candidate_tag": "after", "candidate_manifest_sha256": self.candidate_pin,
                      "native_predecessor_manifest_sha256": self.prior_pin,
                      "removed_by_accession": {"a": 2}, "unserved_by_accession": {"a": 1}, **self.delta}
        self.receipt = {"tag": "after", "manifest_sha256": self.candidate_pin,
                        "verified_asset_files": 2, "verified_asset_bytes": len(candidate_raw) + 25}
        self.files = {"active.json": prior_raw, "assets/manifest.json": candidate_raw,
                      "source-review.json": {"hold_manifest_sha256": hold_pin},
                      "source-main.txt": "a" * 40, "draft-readback.json": self.receipt,
                      "retained-build.json": self.build}

    def bind(self, pin=None):
        with ZipFile(self.proof, "w") as archive:
            for name, content in self.files.items():
                archive.writestr(name, json.dumps(content) if isinstance(content, dict) else content)
        return bound_receipt(self.proof, pin or sha256(self.proof.read_bytes()).hexdigest(),
                             self.candidate_pin, self.prior_pin, self.hold, self.root)

    def test_binds_exact_stage_archive_and_manifests(self):
        self.assertEqual(self.bind(), self.receipt)
        self.assertEqual((self.root / "prior.json").read_bytes(), self.files["active.json"])
        self.assertEqual((self.root / "candidate.json").read_bytes(), self.files["assets/manifest.json"])

    def test_wrong_zip_pin_and_extra_member_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "artifact pin"):
            self.bind("0" * 64)
        self.files["other/active.json"] = self.files["active.json"]
        with self.assertRaisesRegex(ValueError, "proof inventory"):
            self.bind()
        self.assertFalse((self.root / "candidate.json").exists())

    def test_unserved_rows_cannot_be_counted_as_withdrawals(self):
        self.build["unserved_by_accession"]["a"] = 0
        with self.assertRaisesRegex(ValueError, "per-accession"):
            self.bind()

    def test_provider_receipt_and_current_hold_must_still_match(self):
        self.receipt["verified_asset_bytes"] -= 1
        with self.assertRaisesRegex(ValueError, "provider receipt"):
            self.bind()
        self.receipt["verified_asset_bytes"] += 1
        self.hold.write_bytes(self.hold.read_bytes() + b"\n")
        with self.assertRaisesRegex(ValueError, "current role holds"):
            self.bind()


if __name__ == "__main__":
    unittest.main()
