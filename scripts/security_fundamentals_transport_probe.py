#!/usr/bin/env python3
"""Offline, read-only estimate of a lossless compressed projection transport.

Do not publish these experimental bundles or replace the current website
manifest. The v1 manifest and JSON bytes remain authoritative. A future
release would need a reviewed browser decoder, delivery configuration,
end-to-end readback, and rollback. No external requests or database writes.
"""
import argparse
import gzip
import hashlib
import json
import pathlib
import re
import shutil
import tempfile
import unittest

MAX_BUNDLE = 4 * 1024 * 1024
MAX_MANIFEST = 16 * 1024 * 1024
MAX_ISSUERS = 12000
PUBLIC_BUDGET = 600_000_000
CIK = re.compile(r"[0-9]{10}\Z")
DIGEST = re.compile(r"[a-f0-9]{64}\Z")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encoded(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"),
                       allow_nan=False) + "\n").encode("utf-8")


def read_file(path, limit):
    if not path.is_file() or path.is_symlink() or path.stat().st_size > limit:
        raise ValueError("invalid projection file: " + path.name)
    with path.open("rb") as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise ValueError("oversized projection file: " + path.name)
    return data


def _probe(directory, output=None):
    """Check the raw generation, then measure a byte-exact gzip alternative.

    Count a hypothetical complete transport index too, not just bundles.
    Each raw byte sequence is hashed and checked before compression and after
    decompression. With output, write only to an exclusive candidate directory;
    never alter the source cache or manifest.
    """
    directory = pathlib.Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("invalid projection directory")
    raw_index = read_file(directory / "manifest.json", MAX_MANIFEST)
    manifest = json.loads(raw_index)
    rows = manifest.get("issuers")
    if (manifest.get("schema_version") != 1 or not isinstance(rows, list)
            or not 1 <= len(rows) <= MAX_ISSUERS
            or manifest.get("selected_issuer_count") != len(rows)):
        raise ValueError("invalid projection index")
    generation = manifest.get("generation", {}).get("sha256")
    if not isinstance(generation, str) or not DIGEST.fullmatch(generation):
        raise ValueError("invalid generation digest")
    seen, expected_files, transport_rows = set(), {"manifest.json"}, []
    raw_total, gzip_total, largest_raw, largest_gzip = 0, 0, 0, 0
    for row in rows:
        cik, digest = row.get("cik"), row.get("sha256")
        if (not isinstance(cik, str) or not CIK.fullmatch(cik) or cik in seen
                or not isinstance(digest, str) or not DIGEST.fullmatch(digest)):
            raise ValueError("invalid or duplicate issuer")
        name = cik + "-" + digest + ".json"
        size = row.get("bytes")
        if row.get("file") != name or type(size) is not int or not 1 <= size <= MAX_BUNDLE:
            raise ValueError("invalid bundle reference")
        seen.add(cik)
        expected_files.add(name)
        raw = read_file(directory / name, MAX_BUNDLE)
        if len(raw) != size or sha(raw) != digest:
            raise ValueError("raw bundle integrity mismatch: " + cik)
        bundle = json.loads(raw)
        if (bundle.get("schema_version") != 1
                or bundle.get("issuer", {}).get("cik") != cik
                or bundle.get("generation") != manifest.get("generation")
                or bundle.get("as_of") != manifest.get("as_of")):
            raise ValueError("raw bundle identity mismatch: " + cik)
        compressed = gzip.compress(raw, compresslevel=6, mtime=0)
        restored = gzip.decompress(compressed)
        if restored != raw or sha(restored) != digest:
            raise ValueError("lossless transport roundtrip failed: " + cik)
        if len(compressed) > MAX_BUNDLE:
            raise ValueError("compressed bundle exceeds decoder bound: " + cik)
        if output is not None:
            (output / (name + ".gz")).write_bytes(compressed)
        transport_rows.append(dict(row, transport_file=name + ".gz",
                                   transport_bytes=len(compressed),
                                   transport_sha256=sha(compressed),
                                   transport_encoding="gzip"))
        raw_total += len(raw)
        gzip_total += len(compressed)
        largest_raw = max(largest_raw, len(raw))
        largest_gzip = max(largest_gzip, len(compressed))
    if {p.name for p in directory.iterdir()} != expected_files:
        raise ValueError("projection contains missing or unexpected files")
    # This index is only a size estimate, not a deployable manifest. Retain
    # every original field including the raw checksum and exact raw length.
    candidate = dict(manifest, issuers=transport_rows,
                     transport_schema_version=1, transport_status="experimental_not_published")
    candidate_index = encoded(candidate)
    raw_bytes = raw_total + len(raw_index)
    candidate_bytes = gzip_total + len(candidate_index)
    if output is not None:
        if len(candidate_index) > MAX_MANIFEST or candidate_bytes > PUBLIC_BUDGET:
            raise ValueError("candidate exceeds reviewed manifest or public budget")
        # Verify persisted bytes before making the candidate index visible.
        for row in transport_rows:
            payload = read_file(output / row["transport_file"], MAX_BUNDLE)
            if len(payload) != row["transport_bytes"] or sha(payload) != row["transport_sha256"]:
                raise ValueError("persisted compressed bundle mismatch: " + row["cik"])
        # Experimental index name prevents accidental use by the current v1 site.
        (output / "experimental-transport-index.json").write_bytes(candidate_index)
    return {
        "generation": generation,
        "raw_manifest_sha256": sha(raw_index),
        "issuer_count": len(seen),
        "verified_roundtrips": len(seen),
        "raw_bundle_bytes": raw_total,
        "raw_index_bytes": len(raw_index),
        "raw_total_bytes": raw_bytes,
        "candidate_bundle_bytes": gzip_total,
        "candidate_index_bytes": len(candidate_index),
        "candidate_total_bytes": candidate_bytes,
        "candidate_savings_bytes": raw_bytes - candidate_bytes,
        "largest_raw_bundle_bytes": largest_raw,
        "largest_candidate_bundle_bytes": largest_gzip,
        "reviewed_public_budget_bytes": PUBLIC_BUDGET,
        "candidate_within_budget": candidate_bytes <= PUBLIC_BUDGET,
        "scope": "lossless gzip size experiment for supplied generation only; not a deployed format or full-universe estimate",
    }


def probe(directory):
    """Read-only measurement; retain the existing production failure behavior."""
    return _probe(directory)


def materialize_candidate(directory, output):
    """Build an offline, non-deployable candidate without overwriting anything.

    The directory is exclusively created and removed on any validation failure.
    No candidate index is visible until every bundle is verified and the full
    candidate fits the unchanged reviewed budget. Never point at production.
    """
    source = pathlib.Path(directory).resolve(strict=True)
    output = pathlib.Path(output)
    target = output.resolve()
    if source == target or source in target.parents or target in source.parents:
        raise ValueError("candidate must be outside the source tree")
    output.mkdir(exist_ok=False)
    try:
        return _probe(pathlib.Path(directory), output)
    except BaseException:
        shutil.rmtree(output)
        raise


def materialize_review_generation(directory, output, *, expected_generation,
                                  expected_raw_manifest_sha256):
    """Construct an isolated browser-review generation, never publish it.

    Require independently supplied pins for both the snapshot and raw index.
    The original raw bundle checks, exact round trips, complete issuer coverage,
    and unchanged public budget remain mandatory. The verified_gzip marker
    describes byte verification only; hosted delivery and release approval
    remain separate gates. Existing release jobs do not call this function.
    """
    if not all(isinstance(pin, str) and DIGEST.fullmatch(pin)
               for pin in (expected_generation, expected_raw_manifest_sha256)):
        raise ValueError("explicit generation and raw index SHA-256 pins required")
    source = pathlib.Path(directory).resolve(strict=True)
    target = pathlib.Path(output).resolve()
    if source == target or source in target.parents or target in source.parents:
        raise ValueError("review generation must be outside the source tree")
    if target.exists() or pathlib.Path(output).is_symlink():
        raise FileExistsError("review generation already exists")
    with tempfile.TemporaryDirectory(prefix=".fundamentals-review-", dir=target.parent) as tmp:
        staged = pathlib.Path(tmp) / "generation"
        evidence = materialize_candidate(directory, staged)
        if (evidence["generation"] != expected_generation
                or evidence["raw_manifest_sha256"] != expected_raw_manifest_sha256):
            raise ValueError("independent source pins do not match")
        experimental = staged / "experimental-transport-index.json"
        index = json.loads(experimental.read_bytes())
        index["transport_status"] = "verified_gzip"
        final_index = encoded(index)
        if (len(final_index) > MAX_MANIFEST
                or evidence["candidate_bundle_bytes"] + len(final_index) > PUBLIC_BUDGET):
            raise ValueError("review generation exceeds unchanged budget")
        # Check persisted compressed objects and decompressed source bytes again.
        expected_files = {"manifest.json"}
        for row in index["issuers"]:
            name = row["transport_file"]
            expected_files.add(name)
            packed = read_file(staged / name, MAX_BUNDLE)
            if len(packed) != row["transport_bytes"] or sha(packed) != row["transport_sha256"]:
                raise ValueError("review transport readback mismatch")
            raw = gzip.decompress(packed)
            if len(raw) != row["bytes"] or sha(raw) != row["sha256"]:
                raise ValueError("review raw readback mismatch")
        experimental.unlink()
        (staged / "manifest.json").write_bytes(final_index)
        if {p.name for p in staged.iterdir()} != expected_files:
            raise ValueError("unexpected review generation files")
        if read_file(staged / "manifest.json", MAX_MANIFEST) != final_index:
            raise ValueError("review manifest readback mismatch")
        # Exclusive destination: never replace a preexisting generation.
        target.mkdir(exist_ok=False)
        try:
            for name in sorted(expected_files - {"manifest.json"}):
                (staged / name).rename(target / name)
            (staged / "manifest.json").rename(target / "manifest.json")
        except BaseException:
            shutil.rmtree(target)
            raise
        return dict(evidence, review_manifest_sha256=sha(final_index),
                    review_total_bytes=evidence["candidate_bundle_bytes"] + len(final_index),
                    publication_allowed=False)


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.cik = "0001045810"
        self.generation = {"sha256": "a" * 64}
        self.raw = encoded({"schema_version": 1, "issuer": {"cik": self.cik},
                            "generation": self.generation, "as_of": "2026-12-23",
                            "observations": ["source-linked data"] * 1000})
        digest = sha(self.raw)
        self.name = self.cik + "-" + digest + ".json"
        self.row = {"cik": self.cik, "sha256": digest, "file": self.name,
                    "bytes": len(self.raw)}
        self.manifest = {"schema_version": 1, "generation": self.generation,
                         "as_of": "2026-12-23", "selected_issuer_count": 1,
                         "issuers": [self.row]}
        (self.root / self.name).write_bytes(self.raw)
        self.write_index()

    def write_index(self):
        (self.root / "manifest.json").write_bytes(encoded(self.manifest))

    def test_roundtrip_budget_and_unchanged_source(self):
        original = {p.name: p.read_bytes() for p in self.root.iterdir()}
        result = probe(self.root)
        self.assertEqual(result["verified_roundtrips"], 1)
        self.assertEqual(result["raw_total_bytes"], sum(map(len, original.values())))
        self.assertEqual(result["candidate_total_bytes"],
                         result["candidate_index_bytes"] + result["candidate_bundle_bytes"])
        self.assertLess(result["candidate_total_bytes"], result["raw_total_bytes"])
        self.assertEqual(result, probe(self.root))
        self.assertEqual(original, {p.name: p.read_bytes() for p in self.root.iterdir()})

    def test_materialized_candidate_matches_exact_estimate_and_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "candidate"
            before = {p.name: p.read_bytes() for p in self.root.iterdir()}
            estimate = probe(self.root)
            self.assertEqual(materialize_candidate(self.root, target), estimate)
            index = json.loads((target / "experimental-transport-index.json").read_bytes())
            row = index["issuers"][0]
            packed = (target / row["transport_file"]).read_bytes()
            self.assertEqual(gzip.decompress(packed), self.raw)
            self.assertEqual(sha(packed), row["transport_sha256"])
            self.assertEqual(sum(p.stat().st_size for p in target.iterdir()), estimate["candidate_total_bytes"])
            self.assertFalse((target / "manifest.json").exists())
            self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.iterdir()})
            with self.assertRaises(FileExistsError):
                materialize_candidate(self.root, target)
            self.assertEqual(sha((target / row["transport_file"]).read_bytes()), row["transport_sha256"])

    def test_candidate_failure_cleans_only_exclusive_output(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "candidate"
            with patch(__name__ + ".PUBLIC_BUDGET", 1):
                with self.assertRaisesRegex(ValueError, "reviewed manifest or public budget"):
                    materialize_candidate(self.root, target)
            self.assertFalse(target.exists())
            self.assertTrue((self.root / self.name).is_file())
            (self.root / self.name).write_bytes(self.raw[:-1] + b"x")
            with self.assertRaisesRegex(ValueError, "integrity mismatch"):
                materialize_candidate(self.root, target)
            self.assertFalse(target.exists())
            with self.assertRaisesRegex(ValueError, "outside the source tree"):
                materialize_candidate(self.root, self.root / "candidate")

    def test_corrupted_source_rejected(self):
        (self.root / self.name).write_bytes(self.raw[:-1] + b"x")
        with self.assertRaisesRegex(ValueError, "integrity mismatch"):
            probe(self.root)

    def test_duplicate_rejected(self):
        self.manifest["issuers"].append(dict(self.row))
        self.manifest["selected_issuer_count"] = 2
        self.write_index()
        with self.assertRaisesRegex(ValueError, "duplicate issuer"):
            probe(self.root)

    def test_extra_file_rejected(self):
        (self.root / "unreviewed.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "unexpected files"):
            probe(self.root)

    def test_wrong_generation_rejected(self):
        self.manifest["generation"] = {"sha256": "b" * 64}
        self.write_index()
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            probe(self.root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=pathlib.Path, nargs="?")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--candidate-output", type=pathlib.Path,
                        help="exclusive offline output; never a production release")
    args = parser.parse_args()
    if args.self_test:
        result = unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(ProbeTests))
        if not result.wasSuccessful():
            raise SystemExit(1)
    if args.candidate_output and not args.directory:
        parser.error("--candidate-output requires a source directory")
    if args.directory:
        result = (materialize_candidate(args.directory, args.candidate_output)
                  if args.candidate_output else probe(args.directory))
        print("FUNDAMENTALS_TRANSPORT_BUDGET_PROBE " +
              json.dumps(result, sort_keys=True), flush=True)
    elif not args.self_test:
        parser.error("projection directory or --self-test required")


if __name__ == "__main__":
    main()
