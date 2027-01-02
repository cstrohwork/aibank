"""The full release size diagnostic must never authorize publication."""
import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import security_fundamentals_release as release
import security_fundamentals_transport_probe as transport


class FullReleaseBudgetTests(unittest.TestCase):
    def test_listed_status_changes_release_fingerprint(self):
        # This file determines pending vs unavailable issuer counts in the
        # public manifest, so an independent update must invalidate the pin.
        status = str(release.SOURCE / "sec_listed_status.json")
        self.assertIn(status, release.INPUTS)

        def tree(*args):
            self.assertEqual(args[:3], ("ls-tree", "HEAD", "--"))
            return b"base tree\n" + (status_blob[0] if status in args[3:] else b"")

        status_blob = [b"first directory status"]
        with patch.object(release, "git", side_effect=tree):
            first = release.fingerprint()
            self.assertEqual(first, release.fingerprint())
            status_blob[0] = b"second directory status"
            self.assertNotEqual(first, release.fingerprint())

    def test_exact_diagnostic_and_failed_probe_both_hold_publication(self):
        for corrupt in (False, True):
            with self.subTest(corrupt=corrupt), tempfile.TemporaryDirectory() as tmp:
                root = pathlib.Path(tmp)
                output = root / "candidate"
                output.mkdir()
                cik = "0001045810"
                generation = {"sha256": "a" * 64}
                body = transport.encoded({"schema_version": 1, "issuer": {"cik": cik},
                                          "generation": generation, "as_of": "2026-12-23"})
                digest = transport.sha(body)
                name = cik + "-" + digest + ".json"
                (output / name).write_bytes(body if not corrupt else body[:-1] + b"x")
                manifest = {"schema_version": 1, "generation": generation,
                            "as_of": "2026-12-23", "selected_issuer_count": 1,
                            "issuers": [{"cik": cik, "sha256": digest,
                                         "file": name, "bytes": len(body)}]}
                snap = {"sha256": generation["sha256"], "cache_issuer_denominator": 1,
                        "counts": {"issuers": 1}}
                stdout = io.StringIO()
                with (patch.object(release, "SOURCE", root),
                      patch.object(release, "MAX_PROJECTION_BYTES", 1),
                      patch.object(transport, "PUBLIC_BUDGET", 1),
                      patch.object(release, "inventory", return_value=[cik]),
                      patch.object(release, "fingerprint", return_value="b" * 64),
                      patch.object(release, "git", return_value=b"test-revision"),
                      # Checkout integrity is exercised against a real Git tree in
                      # test_fundamental_review_generation; isolate this budget fixture.
                      patch.object(release, "verify_checkout", return_value=1) as verify_checkout,
                      patch.object(release.db, "publish_snapshot", return_value=snap),
                      patch.object(release, "export_projection", return_value=manifest),
                      patch.object(sys, "argv", ["release", "--database-dir", str(root / "db"),
                                                  "--output", str(output)]),
                      contextlib.redirect_stdout(stdout)):
                    with self.assertRaisesRegex(RuntimeError, "exceeds reviewed public budget"):
                        release.main()
                verify_checkout.assert_called_once_with()
                log = stdout.getvalue()
                self.assertNotIn("FUNDAMENTALS_PRODUCTION_RELEASE ", log)
                lines = log.splitlines()
                pin_prefix = "FUNDAMENTALS_PINNED_INPUTS "
                pins = [line for line in lines if line.startswith(pin_prefix)]
                self.assertEqual(len(pins), 1, log)
                self.assertEqual(json.loads(pins[0][len(pin_prefix):]),
                                 {"verified_git_blobs": 1, "source_input_fingerprint": "b" * 64})
                prefix = "FUNDAMENTALS_REJECTED_GENERATION_TRANSPORT "
                reports = [line for line in lines if line.startswith(prefix)]
                failures = [line for line in lines if line.startswith(
                    "FUNDAMENTALS_REJECTED_GENERATION_TRANSPORT_FAILED ")]
                if corrupt:
                    self.assertEqual(len(failures), 1, log)
                    self.assertFalse(reports, log)
                else:
                    self.assertEqual(len(reports), 1, log)
                    self.assertFalse(failures, log)
                    report = json.loads(reports[0][len(prefix):])
                    self.assertFalse(report["publication_allowed"])
                    self.assertEqual(report["verified_roundtrips"], 1)
                    self.assertEqual(report["raw_total_bytes"],
                                     sum(p.stat().st_size for p in output.iterdir()))
                    self.assertEqual(report["generation"], generation["sha256"])
                    self.assertEqual((output / name).read_bytes(), body)


if __name__ == "__main__":
    unittest.main()
