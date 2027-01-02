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


    def test_pinned_producer_inputs_include_transport_and_exact_filed_cache(self):
        import security_fundamentals_release as release
        import subprocess
        import os
        with tempfile.TemporaryDirectory() as tmp:
            previous = pathlib.Path.cwd()
            try:
                os.chdir(tmp)
                subprocess.run(["git", "init", "-q"], check=True)
                subprocess.run(["git", "config", "user.name", "fixture"], check=True)
                subprocess.run(["git", "config", "user.email", "fixture@example.invalid"], check=True)
                caches = pathlib.Path("companyfacts")
                filed = pathlib.Path("filed_statements")
                caches.mkdir()
                filed.mkdir()
                source = caches / "0001045810.json.gz"
                statement = filed / "0001045810.json"
                probe = pathlib.Path("scripts/security_fundamentals_transport_probe.py")
                probe.parent.mkdir()
                source.write_bytes(b"source")
                statement.write_bytes(b"original")
                probe.write_bytes(b"producer")
                def commit():
                    subprocess.run(["git", "add", "-A"], check=True)
                    subprocess.run(["git", "commit", "-qm", "fixture"], check=True)
                commit()
                self.assertIn(str(probe), release.INPUTS)
                with patch.object(release, "INPUTS", [str(caches), str(filed),
                                                     str(probe), "optional.json"]):
                    original = release.fingerprint()
                    self.assertEqual(release.verify_checkout(), 3)
                    statement.unlink()
                    with self.assertRaisesRegex(RuntimeError, "inventory differs"):
                        release.verify_checkout()
                    statement.write_bytes(b"original")
                    extra = filed / "0000000001.json"
                    extra.write_bytes(b"not pinned")
                    with self.assertRaisesRegex(RuntimeError, "inventory differs"):
                        release.verify_checkout()
                    extra.unlink()
                    pathlib.Path("optional.json").write_bytes(b"not pinned")
                    with self.assertRaisesRegex(RuntimeError, "inventory differs"):
                        release.verify_checkout()
                    pathlib.Path("optional.json").unlink()
                    source.write_bytes(b"mutate")
                    with self.assertRaisesRegex(RuntimeError, "input bytes differ"):
                        release.verify_checkout()
                    source.write_bytes(b"source")
                    probe.write_bytes(b"changed!")
                    with self.assertRaisesRegex(RuntimeError, "input bytes differ"):
                        release.verify_checkout()
                    commit()
                    self.assertNotEqual(release.fingerprint(), original)
                    self.assertEqual(release.verify_checkout(), 3)
            finally:
                os.chdir(previous)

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

    def test_retention_generation_and_sql_count_metadata(self):
        # Execute the exact workflow gates against the API's generation shape.
        # Coherent edits to both manifests and snapshot must not bypass count types.
        import copy
        import textwrap
        workflow = (pathlib.Path(__file__).resolve().parents[1] /
                    "scripts/verify_fundamentals_rejected_generation.py").read_text()
        start = workflow.index("generation_fields = ")
        end = workflow.index("transport_keys = ", start)
        gate = compile(textwrap.dedent(workflow[start:end]), "<generation gate>", "exec")
        parser_start = workflow.index("def strict_json(data):")
        parser_end = workflow.index("original, candidate = ", parser_start)
        parser = {"json": json}
        exec(compile(textwrap.dedent(workflow[parser_start:parser_end]),
                     "<retention JSON parser>", "exec"), parser)
        generation = dict(self.generation, published_at="2026-12-26T00:00:00+00:00",
                          normalization_version="test", cache_issuer_denominator=4,
                          counts={"issuers": 4, "stored_facts": 120,
                                  "stored_statements": 24, "stored_market_inputs": 0,
                                  "stored_archived_facts": 0}, scope="cache")
        raw = {"generation": generation, "selected_issuer_count": 4,
               "issuers": [{"cik": cik} for cik in self.ciks]}
        snapshot = dict(generation, database="fundamentals-" + generation["sha256"] + ".sqlite",
                        bytes=100, previous_database=None)

        def require(condition, message):
            if not condition:
                raise RuntimeError(message)

        def verify(original, candidate, current):
            # Re-encode all three mutated documents, just as the workflow reads them.
            original, candidate, current = [parser["strict_json"](transport.encoded(v))
                                            for v in (original, candidate, current)]
            exec(gate, dict(original=original, candidate=candidate, snapshot=current,
                            digest=generation["sha256"], revision=generation["source_revision"],
                            require=require, same_json=parser["same_json"]))

        verify(raw, raw, snapshot)
        for key, replacement in (("cache_issuer_denominator", 4.0),
                                 ("cache_issuer_denominator", 0),
                                 ("cache_issuer_denominator", True)):
            mutated, current = copy.deepcopy(raw), copy.deepcopy(snapshot)
            mutated["generation"][key] = current[key] = replacement
            with self.assertRaisesRegex(RuntimeError, "review coverage differs"):
                verify(mutated, mutated, current)
        for key, replacement in (("issuers", 4.0), ("stored_facts", 120.0),
                                 ("stored_market_inputs", False), ("stored_statements", -1)):
            mutated, current = copy.deepcopy(raw), copy.deepcopy(snapshot)
            mutated["generation"]["counts"][key] = current["counts"][key] = replacement
            with self.assertRaisesRegex(RuntimeError, "review coverage differs"):
                verify(mutated, mutated, current)
        mutated = copy.deepcopy(raw)
        mutated["selected_issuer_count"] = 4.0
        with self.assertRaisesRegex(RuntimeError, "review coverage differs"):
            verify(mutated, mutated, snapshot)
        for key, replacement in (("scope", "other"), ("published_at", "2026-12-27"),
                                 ("normalization_version", "other")):
            current = dict(snapshot, **{key: replacement})
            with self.assertRaisesRegex(RuntimeError, "generations differ"):
                verify(raw, raw, current)
        current = copy.deepcopy(snapshot)
        current["counts"]["stored_facts"] = 121
        with self.assertRaisesRegex(RuntimeError, "generations differ"):
            verify(raw, raw, current)
        current = copy.deepcopy(snapshot)
        mutated = copy.deepcopy(raw)
        current["counts"].pop("stored_facts")
        mutated["generation"]["counts"].pop("stored_facts")
        with self.assertRaisesRegex(RuntimeError, "review coverage differs"):
            verify(mutated, mutated, current)

        start = workflow.index("require(same_json(sql_manifest['database'],")
        end = workflow.index("receipt = ", start)
        package_gate = compile(textwrap.dedent(workflow[start:end]), "<package gate>", "exec")
        identity = {k:v for k,v in snapshot.items() if k not in ("published_at", "previous_database")}
        pin = "d" * 64
        def check_package(database, fingerprint=pin):
            exec(package_gate, dict(sql_manifest={"database": database,
                                                   "source_input_fingerprint": fingerprint},
                                    snapshot=snapshot, pin=pin, require=require,
                                    same_json=parser["same_json"]))
        check_package(identity)
        for key, replacement in (("bytes", 100.0), ("scope", "other")):
            with self.assertRaisesRegex(RuntimeError, "offline SQL package differs"):
                check_package(dict(identity, **{key: replacement}))
        with self.assertRaisesRegex(RuntimeError, "offline SQL package differs"):
            check_package(identity, "e" * 64)

    def test_retention_gate_rejects_rehashed_wrong_inflated_bytes(self):
        # Exercise the exact retention verification block from the workflow;
        # no upload, network, SQL packaging, or release approval.
        import gzip
        import io
        import re
        import textwrap
        self.build()
        workflow = (pathlib.Path(__file__).resolve().parents[1] /
                    "scripts/verify_fundamentals_rejected_generation.py").read_text()
        start = workflow.index("transport_keys = ")
        end = workflow.index("review_total = ", start)
        gate = compile(textwrap.dedent(workflow[start:end]), "<retention gate>", "exec")
        raw = self.source / "manifest.json"
        review = self.target
        parser_start = workflow.index("def strict_json(data):")
        parser_end = workflow.index("original, candidate = ", parser_start)
        parser = {"json": json}
        exec(compile(textwrap.dedent(workflow[parser_start:parser_end]),
                     "<retention JSON parser>", "exec"), parser)
        original = parser["strict_json"](raw.read_bytes())
        pristine = (review / "manifest.json").read_bytes()

        def require(condition, message):
            if not condition:
                raise RuntimeError(message)

        def verify():
            candidate = parser["strict_json"]((review / "manifest.json").read_bytes())
            exec(gate, dict(gzip=gzip, io=io, re=re, same_json=parser["same_json"], original=original,
                            candidate=candidate, rows=candidate["issuers"],
                            raw=raw, review=review, require=require,
                            sha=transport.sha))

        verify()
        # Ordinary Python equality treats bool/int/float as interchangeable.
        for key, replacement in (("schema_version", True), ("selected_issuer_count", 4.0)):
            with self.subTest(key=key):
                candidate = json.loads(pristine)
                self.assertEqual(candidate[key], replacement)
                candidate[key] = replacement
                (review / "manifest.json").write_bytes(transport.encoded(candidate))
                with self.assertRaisesRegex(RuntimeError, "manifest metadata differs"):
                    verify()
        candidate = json.loads(pristine)
        candidate["issuers"][0]["bytes"] = float(candidate["issuers"][0]["bytes"])
        (review / "manifest.json").write_bytes(transport.encoded(candidate))
        with self.assertRaisesRegex(RuntimeError, "raw issuer references differ"):
            verify()
        for malformed in (pristine.replace(b'"as_of":', b'"as_of":"wrong","as_of":', 1),
                          pristine.replace(b'"bytes":', b'"bytes":0,"bytes":', 1),
                          pristine.replace(b'"schema_version":1', b'"schema_version":NaN', 1)):
            self.assertNotEqual(malformed, pristine)
            (review / "manifest.json").write_bytes(malformed)
            with self.assertRaisesRegex(ValueError, "duplicate JSON key|non-finite JSON"):
                verify()
        (review / "manifest.json").write_bytes(pristine)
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
        verifier = (pathlib.Path(__file__).resolve().parents[1] /
                    "scripts/verify_fundamentals_rejected_generation.py").read_text()
        self.assertIn("'payload_retention':'runner_local_only'", verifier)
        self.assertIn("'publication_allowed':False", verifier)
        self.assertIn("'sql_part_count':len(sql_manifest['parts'])", verifier)
        self.assertNotIn("'sql_parts':sql_manifest['parts']", verifier)
        self.assertIn("require(scratch_bytes <= budget", verifier)
        self.assertIn("steps.review.outputs.ready == 'true'", uploads[0])
        rehearsal = workflow.split("  verify-full-rejected-candidate:", 1)[1]
        self.assertIn("github.event.pull_request.number == 420", rehearsal)
        self.assertIn("github.event.pull_request.head.repo.full_name == github.repository", rehearsal)
        self.assertIn("contents: read", rehearsal)
        self.assertIn("persist-credentials: false", rehearsal)
        self.assertIn("verify_fundamentals_rejected_generation.py", rehearsal)
        self.assertNotIn("contents: write", rehearsal)
        self.assertNotIn("actions/upload-artifact", rehearsal)
        self.assertNotIn("publish_fundamentals_database.py", rehearsal)
        self.assertNotIn("git push", rehearsal)
        self.assertIn("if: github.event_name == 'workflow_dispatch' || (github.event_name == 'workflow_run'", workflow)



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



class SQLRemoteAssetTests(unittest.TestCase):
    def setUp(self):
        import publish_fundamentals_database as publisher
        self.publisher = publisher
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = pathlib.Path(self.tmp.name)
        self.files = {"fundamentals.sqlite.gz.part-000": b"part-zero",
                      "fundamentals.sqlite.gz.part-001": b"part-one",
                      "database-manifest.json": b'{"generation":"test"}',
                      "README.txt": b"read only"}
        for name, payload in self.files.items():
            (self.folder / name).write_bytes(payload)
        self.assets = [
            {"name": name, "size": len(payload), "id": str(i),
             "updatedAt": "2026-12-26T00:00:00Z",
             "digest": "sha256:" + hashlib.sha256(payload).hexdigest()}
            for i, (name, payload) in enumerate(self.files.items(), 1)]
        self.tag = "fundamentals-sql-test"
        self.downloads = []
        self.remote = dict(self.files)

    def mock_download(self, *args):
        self.assertEqual(args[:3], ("gh", "release", "download"))
        name = args[args.index("--pattern") + 1]
        self.downloads.append(name)
        pathlib.Path(args[args.index("--output") + 1]).write_bytes(self.remote[name])
        return b""

    def verify(self, assets=None):
        with patch.object(self.publisher, "run", side_effect=self.mock_download):
            return self.publisher.verify_remote_assets(
                self.tag, self.folder, {"assets": self.assets if assets is None else assets})

    def test_remote_digest_and_missing_digest_readback(self):
        self.verify()
        self.assertEqual(self.downloads, [])
        self.assets[0].pop("digest")
        self.verify()
        self.assertEqual(self.downloads, [self.assets[0]["name"]])
        self.verify()
        self.assertEqual(len(self.downloads), 2)
        self.assets[0]["updatedAt"] = "changed"
        self.verify()
        self.assertEqual(len(self.downloads), 3)
        self.assets[0].pop("id")
        self.verify()
        self.assertEqual(len(self.downloads), 4)

    def test_wrong_digest_or_same_size_download_rejected(self):
        name = self.assets[0]["name"]
        self.assets[0]["digest"] = "sha256:" + "a" * 64
        with self.assertRaisesRegex(RuntimeError, "release digest mismatch"):
            self.verify()
        self.assertEqual(self.downloads, [])
        self.assets[0]["digest"] = None
        self.remote[name] = b"x" * len(self.files[name])
        with self.assertRaisesRegex(RuntimeError, "remote release bytes mismatch"):
            self.verify()

    def test_bad_inventory_and_duplicate_rejected(self):
        for assets in (self.assets[:-1], self.assets + [self.assets[0]],
                       [dict(self.assets[0], size=0)] + self.assets[1:]):
            with self.subTest(assets=assets):
                with self.assertRaisesRegex(RuntimeError, "inventory mismatch"):
                    self.verify(assets)

    def test_publication_gate_and_post_promotion_readback(self):
        for corrupt in (True, False):
            with self.subTest(corrupt=corrupt):
                draft = True
                commands = []
                self.downloads.clear()
                self.assets[0]["digest"] = None
                name = self.assets[0]["name"]
                self.remote[name] = (b"x" * len(self.files[name])
                                     if corrupt else self.files[name])

                def command(*args):
                    nonlocal draft
                    commands.append(args)
                    if args[:3] == ("gh", "release", "view"):
                        return json.dumps({"isDraft": draft, "assets": self.assets}).encode()
                    if args[:3] == ("gh", "release", "upload"):
                        return b""
                    if args[:3] == ("gh", "release", "edit"):
                        draft = False
                        return b""
                    return self.mock_download(*args)

                with patch.object(self.publisher.subprocess, "run") as check, \
                        patch.object(self.publisher, "run", side_effect=command):
                    check.return_value.returncode = 0
                    if corrupt:
                        with self.assertRaisesRegex(RuntimeError, "remote release bytes mismatch"):
                            self.publisher.publish(self.folder, {"tag": self.tag})
                        self.assertTrue(draft)
                        self.assertFalse(any(c[:3] == ("gh", "release", "edit") for c in commands))
                    else:
                        result = self.publisher.publish(self.folder, {"tag": self.tag})
                        self.assertTrue(result.endswith(self.tag))
                        self.assertFalse(draft)
                        self.assertEqual(self.downloads.count("database-manifest.json"), 2)
                        self.assertEqual(self.downloads.count(name), 2)

    def test_post_promotion_mutation_and_ambiguous_edit_hold_without_clobber(self):
        import contextlib
        import io
        name = self.assets[0]["name"]
        self.assets[0]["digest"] = None
        for ambiguous in (False, True):
            with self.subTest(ambiguous=ambiguous):
                draft = True
                commands = []
                self.remote[name] = self.files[name]

                def command(*args):
                    nonlocal draft
                    commands.append(args)
                    if args[:3] == ("gh", "release", "view"):
                        return json.dumps({"isDraft": draft, "assets": self.assets}).encode()
                    if args[:3] == ("gh", "release", "upload"):
                        return b""
                    if args[:3] == ("gh", "release", "edit"):
                        draft = False
                        # Keep the same asset ID, timestamp and length.
                        self.remote[name] = b"x" * len(self.files[name])
                        if ambiguous:
                            raise RuntimeError("simulated response lost after edit")
                        return b""
                    return self.mock_download(*args)

                with patch.object(self.publisher.subprocess, "run") as check, \
                        patch.object(self.publisher, "run", side_effect=command):
                    check.return_value.returncode = 0
                    log = io.StringIO()
                    with contextlib.redirect_stdout(log), self.assertRaises(RuntimeError):
                        self.publisher.publish(self.folder, {"tag": self.tag})
                    receipt = json.loads(log.getvalue().split(" ", 1)[1])
                    self.assertEqual(receipt["phase"], "promotion_requested" if ambiguous
                                     else "post_promotion_verification")
                    self.assertFalse(receipt["publication_allowed"])
                    self.assertFalse(receipt["projection_pointer_advanced"])
                    self.assertFalse(draft)
                    commands.clear()
                    log = io.StringIO()
                    with contextlib.redirect_stdout(log), self.assertRaisesRegex(
                            RuntimeError, "remote release bytes mismatch"):
                        self.publisher.publish(self.folder, {"tag": self.tag})
                    self.assertIn("existing_release_verification", log.getvalue())
                    self.assertFalse(any(c[:3] in (("gh", "release", "edit"),
                                                    ("gh", "release", "upload"),
                                                    ("gh", "release", "delete"))
                                         for c in commands))


if __name__ == "__main__":
    unittest.main()
