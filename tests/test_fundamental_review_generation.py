"""Regression gates for offline transport producer; no external data or release."""
import hashlib
import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import security_fundamentals_transport_probe as transport


class ReviewGenerationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source = pathlib.Path(self.tmp.name) / "raw"
        self.source.mkdir()
        self.target = self.source.parent / "review"
        self.generation = {"sha256": "a" * 64, "source_revision": "b" * 40}
        self.ciks = ["0001045810", "0000320193", "0001418135", "0000064040"]
        rows = []
        for cik in self.ciks:
            raw = transport.encoded({"schema_version": 1, "issuer": {"cik": cik},
                "generation": self.generation, "as_of": "2026-12-26",
                "observations": ["source-linked observation"] * 500})
            digest = transport.sha(raw)
            name = cik + "-" + digest + ".json"
            (self.source / name).write_bytes(raw)
            rows.append({"cik": cik, "sha256": digest, "file": name, "bytes": len(raw)})
        raw_index = transport.encoded({"schema_version": 1, "generation": self.generation,
            "as_of": "2026-12-26", "selected_issuer_count": 4, "issuers": rows})
        (self.source / "manifest.json").write_bytes(raw_index)
        self.pins = dict(expected_generation=self.generation["sha256"],
                         expected_raw_manifest_sha256=transport.sha(raw_index))
        self.before = {p.name: p.read_bytes() for p in self.source.iterdir()}

    def build(self, **overrides):
        return transport.materialize_review_generation(self.source, self.target,
                                                        **dict(self.pins, **overrides))

    def test_complete_review_exact_bytes_and_no_publication(self):
        evidence = self.build()
        raw_index = (self.target / "manifest.json").read_bytes()
        index = json.loads(raw_index)
        self.assertEqual(index["transport_status"], "verified_gzip")
        self.assertEqual(index["generation"], self.generation)
        self.assertEqual({r["cik"] for r in index["issuers"]}, set(self.ciks))
        self.assertEqual(evidence["verified_roundtrips"], 4)
        self.assertFalse(evidence["publication_allowed"])
        self.assertEqual(evidence["review_manifest_sha256"], hashlib.sha256(raw_index).hexdigest())
        self.assertEqual(evidence["review_total_bytes"], sum(p.stat().st_size for p in self.target.iterdir()))
        for row in index["issuers"]:
            packed = (self.target / row["transport_file"]).read_bytes()
            self.assertEqual(transport.sha(packed), row["transport_sha256"])
            self.assertEqual(transport.gzip.decompress(packed), self.before[row["file"]])
        self.assertEqual(self.before, {p.name: p.read_bytes() for p in self.source.iterdir()})
        with self.assertRaises(FileExistsError):
            self.build()
        self.assertEqual((self.target / "manifest.json").read_bytes(), raw_index)

    def test_wrong_pins_leave_no_candidate(self):
        for key in self.pins:
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError, "source pins"):
                    self.build(**{key: "c" * 64})
                self.assertFalse(self.target.exists())

    def test_budget_corruption_and_missing_issuer_fail_closed(self):
        with patch.object(transport, "PUBLIC_BUDGET", 1):
            with self.assertRaises(ValueError):
                self.build()
        self.assertFalse(self.target.exists())
        path = next(p for p in self.source.iterdir() if p.name != "manifest.json")
        path.write_bytes(b"corrupt")
        with self.assertRaises(ValueError):
            self.build()
        self.assertFalse(self.target.exists())
        path.unlink()
        with self.assertRaises(ValueError):
            self.build()
        self.assertFalse(self.target.exists())

    def test_rejected_release_retains_review_without_authorizing_publication(self):
        import security_fundamentals_release as release
        total = sum(map(len, self.before.values()))
        evidence = release.rejected_transport(
            self.source, total, self.ciks, self.generation,
            "b" * 40, "d" * 64, self.target)
        self.assertFalse(evidence["publication_allowed"])
        self.assertEqual(evidence["raw_total_bytes"], total)
        self.assertEqual(evidence["verified_roundtrips"], 4)
        self.assertEqual(evidence["source_input_fingerprint"], "d" * 64)
        self.assertEqual(evidence["review_manifest_sha256"],
                         transport.sha((self.target / "manifest.json").read_bytes()))
        self.assertEqual(self.before, {p.name: p.read_bytes() for p in self.source.iterdir()})
        default = release.rejected_transport(
            self.source, total, self.ciks, self.generation, "b" * 40, "d" * 64)
        self.assertFalse(default["publication_allowed"])
        self.assertNotIn("review_manifest_sha256", default)

    def test_rejected_release_rejects_mismatched_diagnostic(self):
        import security_fundamentals_release as release
        total = sum(map(len, self.before.values()))
        for size, ciks in ((1, self.ciks), (total, self.ciks[:3]),
                           (total, self.ciks[:3] + ["0000000001"])):
            with self.assertRaisesRegex(ValueError, "does not match"):
                release.rejected_transport(
                    self.source, size, ciks, self.generation,
                    "b" * 40, "d" * 64, self.target)
            self.assertFalse(self.target.exists())


if __name__ == "__main__":
    unittest.main()
