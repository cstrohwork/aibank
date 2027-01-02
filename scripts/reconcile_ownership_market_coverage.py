#!/usr/bin/env python3
"""Reconcile a published ownership manifest against its pinned normalized archive."""

import argparse
from collections import Counter
from datetime import date
from hashlib import sha1, sha256
import json
from pathlib import Path
import re


LANE_DIRECTORIES = {"firm": "13f", "fund": "funds"}
OBJECT_ID = re.compile(r"[0-9a-f]{40}")
ACCESSION_FILE = re.compile(r"[0-9]{10}-[0-9]{2}-[0-9]{6}\.json\.gz")


def tree_entries(payload, expected_sha, *, directories=False):
    """Verify nonrecursive Git tree JSON by reconstructing the original Git object."""
    if not OBJECT_ID.fullmatch(expected_sha) or payload["sha"] != expected_sha or payload["truncated"] is not False:
        raise ValueError("missing, truncated or unpinned Git tree")
    mode, kind = ("040000", "tree") if directories else ("100644", "blob")
    entries = {}
    for item in payload["tree"]:
        name, object_id = item["path"], item["sha"]
        valid_name = name in LANE_DIRECTORIES.values() if directories else ACCESSION_FILE.fullmatch(name)
        if (not valid_name or name in entries or item["mode"] != mode
                or item["type"] != kind or not OBJECT_ID.fullmatch(object_id)):
            raise ValueError(f"invalid or duplicate Git tree entry: {name}")
        entries[name] = object_id
    if directories and set(entries) != set(LANE_DIRECTORIES.values()):
        raise ValueError("normalized source tree must contain both lane directories")

    git_mode = mode.lstrip("0")
    body = b"".join(f"{git_mode} {name}\0".encode("ascii") + bytes.fromhex(entries[name])
                    for name in sorted(entries))
    git_object = f"tree {len(body)}\0".encode("ascii") + body
    if sha1(git_object, usedforsecurity=False).hexdigest() != expected_sha:
        raise ValueError("Git tree entries do not reproduce the pinned object")
    return entries


def iso_date(value):
    result = date.fromisoformat(value)
    if result.isoformat() != value:
        raise ValueError(f"expected YYYY-MM-DD: {value}")
    return result


def count(value):
    if type(value) is not int or value < 0:
        raise ValueError(f"invalid count: {value!r}")
    return value


def reconcile(manifest, archive_tree, lane_trees, periods):
    if type(manifest["schema_version"]) is not int or manifest["schema_version"] != 1:
        raise ValueError("unsupported market manifest version")
    if not OBJECT_ID.fullmatch(manifest["source_revision"]):
        raise ValueError("market manifest is missing a pinned source revision")
    active_period = iso_date(manifest["report_period"])
    cutoff = iso_date(manifest["as_of"])
    if active_period > cutoff:
        raise ValueError("published portfolio date follows the filing cutoff")

    roots = tree_entries(archive_tree, manifest["source_tree"], directories=True)
    lane_files = {
        lane: tree_entries(lane_trees[lane], roots[directory])
        for lane, directory in LANE_DIRECTORIES.items()
    }
    if lane_files["firm"].keys() & lane_files["fund"].keys():
        raise ValueError("normalized accession occurs in both firm and fund lanes")
    if count(manifest["archive_files"]) != sum(map(len, lane_files.values())):
        raise ValueError("normalized Git tree count differs from the release archive count")

    outside = Counter()
    for key, total in manifest["outside_period"].items():
        lane, period = key.split(":", 1)
        if lane not in LANE_DIRECTORIES:
            raise ValueError(f"unknown lane in outside-period count: {key}")
        outside[lane, iso_date(period)] = count(total)

    if any(set(manifest[key]) != set(LANE_DIRECTORIES) for key in ("period_selected", "source_rows", "published")):
        raise ValueError("release counts must use distinct firm and fund lanes")
    selected = manifest["period_selected"]
    loaded = count(manifest["loaded_filings"])
    quarantined = count(manifest["quarantined_files"])
    if manifest["archive_files"] != sum(outside.values()) + loaded + quarantined:
        raise ValueError("outside-period, loaded and quarantined counts do not reconcile")
    if not loaded <= sum(map(count, selected.values())) <= loaded + quarantined:
        raise ValueError("selected and loaded filings do not reconcile")
    reported_periods = sorted(set(periods) | {active_period})

    archive_counts, coverage = {}, []
    for lane, files in lane_files.items():
        classified = selected[lane] + sum(total for (family, _), total in outside.items() if family == lane)
        if classified > len(files):
            raise ValueError(f"{lane} classified filings exceed the pinned archive")
        archive_counts[lane] = {"normalized_files": len(files), "without_classified_date": len(files) - classified}

        published = manifest["published"][lane]
        if count(published["filing_count"]) > selected[lane]:
            raise ValueError(f"{lane} published filings exceed the selected filings")
        outcomes = manifest[f"outcomes_{lane}"]
        if (sum(map(count, outcomes.values())) != count(manifest["source_rows"][lane])
                or count(published["position_rows"]) != outcomes["published"]):
            raise ValueError(f"{lane} source rows do not reconcile to published and excluded rows")

        for period in reported_periods:
            active = period == active_period
            selected_here = selected[lane] if active else 0
            outside_here = outside[lane, period]
            coverage.append({
                "lane": lane,
                "portfolio_date": period.isoformat(),
                "normalized_filings_classified": selected_here + outside_here,
                "selected_for_release": selected_here if active else None,
                "after_release_cutoff": outside_here if active else None,
                "published_filings": published["filing_count"] if active else None,
                "published_position_rows": published["position_rows"] if active else None,
            })
    if sum(lane["filing_count"] for lane in manifest["published"].values()) > loaded:
        raise ValueError("published filings exceed successfully loaded filings")

    return {
        "scope": "Classified normalized archive at the release source pin. External catalogue completeness and historical position eligibility are separate checks.",
        "release": manifest["tag"],
        "source_revision": manifest["source_revision"],
        "source_tree": manifest["source_tree"],
        "release_filing_cutoff": cutoff.isoformat(),
        "release_quarantined_files": quarantined,
        "archive_counts": archive_counts,
        "coverage": coverage,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--archive-tree", required=True, type=Path)
    parser.add_argument("--firm-tree", required=True, type=Path)
    parser.add_argument("--fund-tree", required=True, type=Path)
    parser.add_argument("--portfolio-date", action="append", required=True, type=iso_date)
    args = parser.parse_args()

    raw_manifest = args.manifest.read_bytes()
    if sha256(raw_manifest).hexdigest() != args.manifest_sha256:
        raise ValueError("market manifest digest differs from the expected pin")
    result = reconcile(
        json.loads(raw_manifest),
        json.loads(args.archive_tree.read_bytes()),
        {lane: json.loads(path.read_bytes()) for lane, path in (("firm", args.firm_tree), ("fund", args.fund_tree))},
        args.portfolio_date,
    )
    result["manifest_sha256"] = args.manifest_sha256
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
