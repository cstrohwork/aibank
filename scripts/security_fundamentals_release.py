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

import security_fundamentals_db as db
from security_fundamentals_projection import export_projection, MAX_ISSUERS

SOURCE = pathlib.Path("CapitalSignal/data/fundamentals")
INPUTS = [
    str(SOURCE / name) for name in ("companyfacts", "filed_statements", "universe.json",
                                    "large_megacap_outside_proxies.json", "market_inputs.json", "sec_listed_universe.json")
] + ["scripts/security_fundamentals_db.py", "scripts/security_fundamentals_api.py",
     "scripts/security_fundamentals_projection.py", "scripts/security_fundamentals_release.py",
     "scripts/ingest_sp1500_fundamentals.py", "scripts/ingest_sec_listed_fundamentals.py"]
PILOT_PRICES = {"0001045810": "2026-01-23", "0000320193": "2025-09-26",
                "0001418135": "2025-12-31", "0000064040": "2025-12-31"}
MAX_PROJECTION_BYTES = 600_000_000
MIN_CACHED_ISSUERS = 2781


def git(*args):
    return subprocess.check_output(["git", *args])


def fingerprint():
    return hashlib.sha256(git("ls-tree", "HEAD", "--", *INPUTS)).hexdigest()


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fingerprint", action="store_true")
    parser.add_argument("--database-dir", type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path)
    args = parser.parse_args()
    pin = fingerprint()
    if args.fingerprint:
        print(pin)
        return
    if args.database_dir is None or args.output is None:
        parser.error("production generation requires --database-dir and --output")
    expected = inventory()
    revision = git("rev-parse", "HEAD").decode().strip()
    # Raw SEC cache inventory is pinned; no live downloads or replay/rehearsal.
    snapshot = db.publish_snapshot(SOURCE, args.database_dir, revision)
    if snapshot["cache_issuer_denominator"] != len(expected) or snapshot["counts"]["issuers"] != len(expected):
        raise RuntimeError("SQL database coverage differs from pinned cache inventory")
    cutoff = dt.datetime.now(dt.timezone.utc).date().isoformat()
    projection = export_projection(args.database_dir, args.output, expected, cutoff,
                                   price_dates=PILOT_PRICES)
    if projection["selected_issuer_count"] != len(expected) or {
            r["cik"] for r in projection["issuers"]} != set(expected):
        raise RuntimeError("projection omits cached issuers")
    if projection["generation"]["sha256"] != snapshot["sha256"]:
        raise RuntimeError("projection and SQL snapshot differ")
    projection["source_input_fingerprint"] = pin
    projection["production_scope"] = "all cached issuer read views; unavailable financial metrics are explicitly null"
    index = args.output / "manifest.json"
    index.write_text(json.dumps(projection, sort_keys=True, separators=(",", ":"), allow_nan=False)+"\n")
    total = sum(p.stat().st_size for p in args.output.iterdir())
    if total > MAX_PROJECTION_BYTES:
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
