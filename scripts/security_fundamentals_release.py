#!/usr/bin/env python3
"""Production cache-only release: normalize every committed SEC issuer once.

Build a pinned isolated SQL generation and publish only reviewed normalized
browser views. No SEC calls, raw archive writes, holdings or credentials.
"""
import argparse
import datetime as dt
import hashlib
import json
import pathlib
import re
import subprocess
import time

import security_fundamentals_db as db
from security_fundamentals_projection import export_projection, MAX_ISSUERS

SOURCE = pathlib.Path("CapitalSignal/data/fundamentals")
INPUTS = [
    str(SOURCE / name) for name in ("companyfacts", "filed_statements", "universe.json",
                                    "large_megacap_outside_proxies.json", "market_inputs.json", "sec_listed_universe.json",
                                    "sec_listed_status.json")
] + ["scripts/security_fundamentals_db.py", "scripts/security_fundamentals_api.py",
     "scripts/security_fundamentals_projection.py", "scripts/security_fundamentals_release.py",
     "scripts/ingest_sp1500_fundamentals.py", "scripts/ingest_sec_listed_fundamentals.py",
     "scripts/publish_fundamentals_database.py", "scripts/security_fundamentals_transport_probe.py"]
PILOT_PRICES = {"0001045810": "2026-01-23", "0000320193": "2025-09-26",
                "0001418135": "2025-12-31", "0000064040": "2025-12-31"}
MAX_PROJECTION_BYTES = 600_000_000
MIN_CACHED_ISSUERS = 2781


def git(*args):
    return subprocess.check_output(["git", *args])


def fingerprint():
    return hashlib.sha256(git("ls-tree", "HEAD", "--", *INPUTS)).hexdigest()



def verify_checkout():
    """Bind the actual producer inputs to the pinned Git tree, not just filenames.

    A sparse or altered checkout may otherwise silently omit filed statements,
    include an untracked optional input, or generate a different reviewed gzip
    candidate under the same source fingerprint. Read-only, bounded by the
    existing tracked source inventory; never fetch or mutate cache inputs.
    """
    tracked = {}
    for record in git("ls-tree", "-r", "-z", "HEAD", "--", *INPUTS).split(b"\0"):
        if not record:
            continue
        metadata, name = record.split(b"\t", 1)
        mode, kind, digest = metadata.decode("ascii").split()
        path = pathlib.Path(name.decode("utf-8"))
        if (mode not in ("100644", "100755") or kind != "blob"
                or not re.fullmatch(r"[0-9a-f]{40}", digest)
                or path in tracked):
            raise RuntimeError("invalid pinned producer input: " + str(path))
        tracked[path] = digest
    for name in INPUTS:
        path = pathlib.Path(name)
        expected = {p for p in tracked if p == path or path in p.parents}
        if path.is_symlink():
            raise RuntimeError("symlink producer input: " + name)
        if path.is_dir():
            actual = {p for p in path.rglob("*") if p.is_file() or p.is_symlink()}
        else:
            actual = {path} if path.exists() else set()
        if actual != expected:
            raise RuntimeError("producer input inventory differs: " + name)
    for path, digest in tracked.items():
        if path.is_symlink() or not path.is_file():
            raise RuntimeError("missing or unsafe pinned producer input: " + str(path))
        size = path.stat().st_size
        h = hashlib.sha1()
        h.update(b"blob " + str(size).encode("ascii") + b"\0")
        read = 0
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                read += len(chunk)
                h.update(chunk)
        if read != size or h.hexdigest() != digest:
            raise RuntimeError("producer input bytes differ: " + str(path))
    return len(tracked)


def inventory():
    tracked = set(git("ls-tree", "-r", "--name-only", "HEAD", "--", str(SOURCE / "companyfacts"))
                  .decode().splitlines())
    exact = {str(SOURCE / "companyfacts" / p.name) for p in (SOURCE / "companyfacts").glob("*.json.gz")}
    if exact != tracked:
        raise RuntimeError("checked-out SEC companyfacts do not exactly match the pinned source tree")
    ciks = sorted(pathlib.Path(p).name.split(".")[0] for p in tracked)
    if not MIN_CACHED_ISSUERS <= len(ciks) <= MAX_ISSUERS or any(not re.fullmatch(r"[0-9]{10}", c) for c in ciks):
        raise RuntimeError("full cache coverage outside the reviewed release bounds")
    if not set(PILOT_PRICES) <= set(ciks):
        raise RuntimeError("existing production issuers missing from the cache")
    return ciks


def rejected_transport(output, total, expected, snapshot, revision, pin, review_output=None):
    """Inspect exact rejected bytes, optionally retaining an offline review copy.

    This never grants publication permission. The caller still rejects the
    raw release. A review output must be outside the production output tree.
    """
    from security_fundamentals_transport_probe import (
        materialize_review_generation, probe, sha, read_file, MAX_MANIFEST)
    raw_index = read_file(output / "manifest.json", MAX_MANIFEST)
    index = json.loads(raw_index)
    rows = index["issuers"]
    if (len(rows) != len(expected)
            or {row["cik"] for row in rows} != set(expected)
            or index["generation"]["sha256"] != snapshot["sha256"]
            or sum(row["bytes"] for row in rows) + len(raw_index) != total):
        raise ValueError("transport diagnostic does not match rejected generation")
    if review_output is None:
        candidate = probe(output)
    else:
        candidate = materialize_review_generation(
            output, review_output, expected_generation=snapshot["sha256"],
            expected_raw_manifest_sha256=sha(raw_index))
    if (candidate["raw_total_bytes"] != total
            or candidate["issuer_count"] != len(expected)
            or candidate["verified_roundtrips"] != len(expected)
            or candidate["generation"] != snapshot["sha256"]
            or candidate["raw_manifest_sha256"] != sha(raw_index)
            or candidate["reviewed_public_budget_bytes"] != MAX_PROJECTION_BYTES):
        raise ValueError("transport diagnostic does not match rejected generation")
    return dict(candidate, source_revision=revision,
                source_input_fingerprint=pin, publication_allowed=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fingerprint", action="store_true")
    parser.add_argument("--database-dir", type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path)
    parser.add_argument("--review-output", type=pathlib.Path,
                        help="exclusive offline gzip review directory for rejected raw generation; never published")
    args = parser.parse_args()
    pin = fingerprint()
    if args.fingerprint:
        if args.review_output is not None:
            parser.error("--review-output requires a generation build")
        print(pin)
        return
    if args.database_dir is None or args.output is None:
        parser.error("production generation requires --database-dir and --output")
    started = time.monotonic()
    def phase(name):
        print("FUNDAMENTALS_BUILD_PHASE " + json.dumps({"phase": name,
              "elapsed_seconds": round(time.monotonic() - started, 3)},
              sort_keys=True), flush=True)
    verified_inputs = verify_checkout()
    expected = inventory()
    print("FUNDAMENTALS_PINNED_INPUTS " + json.dumps({"verified_git_blobs": verified_inputs,
          "source_input_fingerprint": pin}, sort_keys=True), flush=True)
    revision = git("rev-parse", "HEAD").decode().strip()
    # Raw SEC cache inventory is pinned; no live downloads or replay/rehearsal.
    phase("sql_snapshot_start")
    snapshot = db.publish_snapshot(SOURCE, args.database_dir, revision)
    phase("sql_snapshot_complete")
    if snapshot["cache_issuer_denominator"] != len(expected) or snapshot["counts"]["issuers"] != len(expected):
        raise RuntimeError("SQL database coverage differs from pinned cache inventory")
    cutoff = dt.datetime.now(dt.timezone.utc).date().isoformat()
    phase("raw_projection_start")
    projection = export_projection(args.database_dir, args.output, expected, cutoff,
                                   price_dates=PILOT_PRICES)
    phase("raw_projection_complete")
    if projection["selected_issuer_count"] != len(expected) or {
            r["cik"] for r in projection["issuers"]} != set(expected):
        raise RuntimeError("projection omits cached issuers")
    if projection["generation"]["sha256"] != snapshot["sha256"]:
        raise RuntimeError("projection and SQL snapshot differ")
    projection["source_input_fingerprint"] = pin
    projection["production_scope"] = "all cached issuer read views; unavailable financial metrics are explicitly null"
    directory_path = SOURCE / "sec_listed_universe.json"
    if directory_path.is_file():
        directory = json.loads(directory_path.read_text())
        listed = {r["cik"] for r in directory["securities"]}
        if len(listed) != directory["unique_listed_issuers"]:
            raise RuntimeError("SEC listed denominator mismatch")
        selected = listed.intersection(expected)
        coverage_rows = [r for r in projection["issuers"] if r["cik"] in selected]
        supported = sum(any(r["coverage"][freq]["available"] > 0 for freq in ("annual","quarterly")) for r in coverage_rows)
        status_path = SOURCE / "sec_listed_status.json"
        source_status = json.loads(status_path.read_text()) if status_path.is_file() else {}
        missing = listed - selected
        deferred = set(source_status.get("companyfacts_not_found_deferred", [])) & missing if source_status.get("directory_source_sha256") == directory.get("source_sha256") else set()
        projection["listed_coverage"] = {
            "unique_listed_issuers":len(listed),"cached_listed_issuers":len(selected),
            "normalized_listed_issuers":supported,"pending_issuers":len(missing-deferred),
            "unavailable_listed_issuers":len(deferred),"missing_cache_issuers":len(missing),
            "listed_association_count":directory["listed_association_count"],
            "directory_retrieved_at":directory["retrieved_at"],
            "directory_source_url":directory["source_url"],"scope":directory["scope"]}
    index = args.output / "manifest.json"
    index.write_text(json.dumps(projection, sort_keys=True, separators=(",", ":"), allow_nan=False)+"\n")
    total = sum(p.stat().st_size for p in args.output.iterdir())
    if total > MAX_PROJECTION_BYTES:
        # Measure the exact rejected generation while it still exists on the
        # runner, rather than rebuilding it or extrapolating four pilot files.
        # This diagnostic cannot authorize publication: the raw cap below is
        # unchanged, and even a passing compressed estimate must fail this run.
        try:
            phase("rejected_transport_start")
            candidate = rejected_transport(args.output, total, expected, snapshot,
                                           revision, pin, args.review_output)
            phase("rejected_transport_complete")
            print("FUNDAMENTALS_REJECTED_GENERATION_TRANSPORT " + json.dumps(
                candidate, sort_keys=True), flush=True)
        except Exception as exc:
            print("FUNDAMENTALS_REJECTED_GENERATION_TRANSPORT_FAILED " +
                  type(exc).__name__ + ": " + str(exc), flush=True)
        raise RuntimeError(f"full projection exceeds reviewed public budget: {total} bytes")
    coverage = {}
    for freq in ("annual", "quarterly"):
        coverage[freq] = sum(int(row["coverage"][freq]["available"] > 0) for row in projection["issuers"])
    print("FUNDAMENTALS_PRODUCTION_RELEASE " + json.dumps(
        {"source_revision": revision, "source_input_fingerprint": pin,
         "snapshot_digest": snapshot["sha256"], "snapshot_count": snapshot["counts"],
         "snapshot_bytes": snapshot["bytes"], "published_issuer_count": len(expected),
         "normalized_issuer_coverage": coverage, "public_projection_bytes": total},
        sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
