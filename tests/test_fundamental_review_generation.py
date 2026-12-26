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

    def test_retention_gate_rejects_rehashed_wrong_inflated_bytes(self):
        # Exercise the exact retention verification block from the workflow;
        # no upload, network, SQL packaging, or release approval.
        import gzip
        import io
        import re
        import textwrap
        self.build()
        workflow = (pathlib.Path(__file__).resolve().parents[1] /
                    ".github/workflows/publish-fundamentals-read-model.yml").read_text()
        start = workflow.index("          transport_keys = ")
        end = workflow.index("          review_total = ", start)
        gate = compile(textwrap.dedent(workflow[start:end]), "<retention gate>", "exec")
        raw = self.source / "manifest.json"
        review = self.target
        original = json.loads(raw.read_bytes())
        pristine = (review / "manifest.json").read_bytes()

        def require(condition, message):
            if not condition:
                raise RuntimeError(message)

        def verify():
            candidate = json.loads((review / "manifest.json").read_bytes())
            exec(gate, dict(gzip=gzip, io=io, re=re, original=original,
                            candidate=candidate, rows=candidate["issuers"],
                            raw=raw, review=review, require=require,
                            sha=transport.sha))

        verify()
        candidate = json.loads(pristine)
        row = candidate["issuers"][0]
        path = review / row["transport_file"]
        packed = path.read_bytes()
        wrong = gzip.compress(b"x" * row["bytes"], mtime=0)
        path.write_bytes(wrong)
        row.update(transport_bytes=len(wrong), transport_sha256=transport.sha(wrong))
        (review / "manifest.json").write_bytes(transport.encoded(candidate))
        with self.assertRaisesRegex(RuntimeError, "inflated transport differs"):
            verify()
        # The output bound also fails closed for a rehashed oversized expansion.
        wrong = gzip.compress(b"x" * (row["bytes"] + 1), mtime=0)
        path.write_bytes(wrong)
        row.update(transport_bytes=len(wrong), transport_sha256=transport.sha(wrong))
        (review / "manifest.json").write_bytes(transport.encoded(candidate))
        with self.assertRaisesRegex(RuntimeError, "inflated transport differs"):
            verify()
        path.write_bytes(packed)
        candidate = json.loads(pristine)
        candidate["as_of"] = "2026-12-25"
        (review / "manifest.json").write_bytes(transport.encoded(candidate))
        with self.assertRaisesRegex(RuntimeError, "manifest metadata differs"):
            verify()
        candidate = json.loads(pristine)
        candidate["issuers"][0]["transport_encoding"] = "identity"
        (review / "manifest.json").write_bytes(transport.encoded(candidate))
        with self.assertRaisesRegex(RuntimeError, "invalid or duplicate transport"):
            verify()
        (review / "manifest.json").write_bytes(pristine)
        source = self.source / candidate["issuers"][0]["file"]
        source.write_bytes(b"x" * source.stat().st_size)
        with self.assertRaisesRegex(RuntimeError, "inflated transport differs"):
            verify()


    def test_public_actions_upload_contains_only_scalar_receipt(self):
        # Public Actions artifacts are not an authorization mechanism.
        # Inspect the exact workflow, not a separate mock publisher.
        workflow = (pathlib.Path(__file__).resolve().parents[1] /
                    ".github/workflows/publish-fundamentals-read-model.yml").read_text()
        steps = workflow.split("      - name: ")
        uploads = [s for s in steps if "uses: actions/upload-artifact@" in s]
        self.assertEqual(len(uploads), 1)
        paths = [s.strip() for s in uploads[0].splitlines()
                 if s.strip().startswith("path:")]
        self.assertEqual(paths, [
            "path: ${{ runner.temp }}/fundamentals-rejected-retention/receipt.json"])
        self.assertNotIn("path: |", uploads[0])
        self.assertIn("'payload_retention':'runner_local_only'", workflow)
        self.assertIn("'publication_allowed':False", workflow)
        self.assertIn("'sql_part_count':len(sql_manifest['parts'])", workflow)
        self.assertNotIn("'sql_parts':sql_manifest['parts']", workflow)
        self.assertIn("require(scratch_bytes <= budget", workflow)
        self.assertIn("steps.review.outputs.ready == 'true'", uploads[0])


class SQLPackageRestorationTests(unittest.TestCase):
    def test_actual_sql_package_and_multichunk_restoration(self):
        import gzip
        import sqlite3
        from publish_fundamentals_database import package, verify_package
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            db_dir, output, split_dir = (root / n for n in ("db", "output", "split"))
            for path in (db_dir, output, split_dir):
                path.mkdir()
            sqlite = db_dir / "fixture.sqlite"
            with sqlite3.connect(sqlite) as connection:
                connection.execute("CREATE TABLE facts(value BLOB)")
                connection.execute("INSERT INTO facts VALUES (?)", (b"x" * 4_000_000,))
            connection.close()
            raw = sqlite.read_bytes()
            snapshot = {"bytes": len(raw), "sha256": transport.sha(raw),
                        "source_revision": "b" * 40}
            snapshot["database"] = "fundamentals-" + snapshot["sha256"] + ".sqlite"
            sqlite.rename(db_dir / snapshot["database"])
            (db_dir / "current.json").write_text(json.dumps(snapshot))
            manifest = package(db_dir, output, "d" * 64)
            actual = [output / row["name"] for row in manifest["parts"]]
            expected = {k: snapshot[k] for k in ("bytes", "sha256")}
            self.assertEqual(verify_package(actual, snapshot), expected)
            packed = gzip.compress(raw, mtime=0)
            paths = [split_dir / f"fundamentals.sqlite.gz.part-{i:03d}" for i in range(3)]

            def split(blob):
                for path, data in zip(paths, (blob[:3], blob[3:-4], blob[-4:])):
                    path.write_bytes(data)

            split(packed)
            self.assertEqual(verify_package(paths, snapshot), expected)
            adverse = [
                ("wrong bytes", gzip.compress(b"y" * len(raw)), snapshot, paths),
                ("truncated", packed[:-2], snapshot, paths),
                ("trailing", packed + b"x", snapshot, paths),
                ("second member", packed + gzip.compress(b""), snapshot, paths),
                ("too large", packed, dict(snapshot, bytes=len(raw)-1), paths),
                ("reordered", packed, snapshot, paths[::-1]),
                ("missing", packed, snapshot, paths[:2]),
            ]
            for label, blob, pin, order in adverse:
                with self.subTest(label=label):
                    split(blob)
                    with self.assertRaises(ValueError):
                        verify_package(order, pin)
            split(packed)
            self.assertEqual(verify_package(paths, snapshot), expected)

    def test_package_cannot_emit_manifest_after_restoration_failure(self):
        import sqlite3
        from publish_fundamentals_database import package
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            db_dir, output = root / "db", root / "output"
            db_dir.mkdir()
            output.mkdir()
            sqlite = db_dir / "fixture.sqlite"
            with sqlite3.connect(sqlite) as connection:
                connection.execute("CREATE TABLE facts(value INTEGER)")
            connection.close()
            raw = sqlite.read_bytes()
            snapshot = {"bytes": len(raw), "sha256": transport.sha(raw),
                        "source_revision": "b" * 40}
            snapshot["database"] = "fundamentals-" + snapshot["sha256"] + ".sqlite"
            sqlite.rename(db_dir / snapshot["database"])
            (db_dir / "current.json").write_text(json.dumps(snapshot))
            with patch("publish_fundamentals_database.verify_package",
                       side_effect=ValueError("restored SQL differs")):
                with self.assertRaisesRegex(ValueError, "restored SQL differs"):
                    package(db_dir, output, "d" * 64)
            self.assertFalse((output / "database-manifest.json").exists())


if __name__ == "__main__":
    unittest.main()
