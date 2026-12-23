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


def probe(directory):
    """Check the raw generation, then measure a byte-exact gzip alternative.

    Count a hypothetical complete transport index too, not just bundles.
    Each raw byte sequence is hashed and checked before compression and after
    decompression. No files are written; no cache or manifest is altered.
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
    args = parser.parse_args()
    if args.self_test:
        result = unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(ProbeTests))
        if not result.wasSuccessful():
            raise SystemExit(1)
    if args.directory:
        print("FUNDAMENTALS_TRANSPORT_BUDGET_PROBE " +
              json.dumps(probe(args.directory), sort_keys=True), flush=True)
    elif not args.self_test:
        parser.error("projection directory or --self-test required")


if __name__ == "__main__":
    main()
