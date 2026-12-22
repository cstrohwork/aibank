"""Verify the active market ownership release and sampled live issuer/reporter shards."""

import argparse
from collections import Counter
from decimal import Decimal
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen


API = "https://capitalsignal-ownership-pilot.cstrohwork.workers.dev/ownership/v2/"
USER_AGENT = "CapitalSignal-Ownership-Verification/1.0"
HEX_DIGEST = re.compile(r"[0-9a-f]{64}")
ASSET = re.compile(r"(?:catalog\.json\.gz|[sr]-[0-9a-f][0-3]\.json\.gz|ownership-(?:firm|fund)\.parquet)")
RELEASE = re.compile(r"ownership-market-[0-9]{8}-[0-9a-f]{16}")
COLUMNS = ("lane", "security_id", "issuer_name", "reporter_id", "reporter_name",
           "shares", "value_usd", "accession", "source_row", "filing_date", "source_url", "report_period")
LANES = ("firm", "fund")
SEC_SOURCE = "https://www.sec.gov/Archives/edgar/data/"


def fetch(route, params, limit):
    query = "?" + urlencode(params) if params else ""
    url = API + route + query
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})
    with urlopen(req, timeout=30) as response:
        expected_cache = "no-store" if route == "manifest" else "public,max-age=31536000,immutable"
        if response.url != url or response.headers["Cache-Control"] != expected_cache:
            raise ValueError(f"unexpected URL or cache contract for {route}")
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError(f"{route} exceeds the reviewed response limit")
        return data


def digest(data):
    return hashlib.sha256(data).hexdigest()


def shard(prefix, key):
    key_hash = digest(key.encode())
    return f"{prefix}-{key_hash[0]}{int(key_hash[1], 16) // 4}.json.gz"


def read_asset(get, manifest, name):
    expected = manifest["assets"][name]
    data = get("asset", {"tag": manifest["tag"], "asset": name}, expected["bytes"])
    if len(data) != expected["bytes"] or digest(data) != expected["sha256"]:
        raise ValueError(f"asset digest or length differs: {name}")
    return data


def counts_by_lane(rows):
    return dict.fromkeys(LANES, 0) | dict(Counter(row[0] for row in rows))


def validate_manifest(manifest):
    if (manifest["schema_version"] != 1 or not RELEASE.fullmatch(manifest["tag"])
            or tuple(manifest["columns"]) != COLUMNS or set(manifest["published"]) != set(LANES)):
        raise ValueError("unsupported market release manifest")
    assets = manifest["assets"]
    for name, item in assets.items():
        if (not ASSET.fullmatch(name) or not HEX_DIGEST.fullmatch(item["sha256"])
                or type(item["bytes"]) is not int or not 0 < item["bytes"] < 100_000_000
                or type(item["rows"]) is not int or item["rows"] < 1):
            raise ValueError(f"invalid descriptor: {name}")
    counts = {lane: manifest["published"][lane]["position_rows"] for lane in LANES}
    if any(type(count) is not int or count < 1 for count in counts.values()):
        raise ValueError("invalid manifest position totals")
    for prefix in ("s-", "r-"):
        if sum(item["rows"] for name, item in assets.items() if name.startswith(prefix)) != sum(counts.values()):
            raise ValueError(f"manifest row total differs for {prefix} orientation")
    for lane, count in counts.items():
        if assets[f"ownership-{lane}.parquet"]["rows"] != count:
            raise ValueError(f"manifest Parquet count differs for {lane}")
    return counts


def catalog_entries(get, manifest, totals):
    name = "catalog.json.gz"
    rows = json.loads(gzip.decompress(read_asset(get, manifest, name)))
    if len(rows) != manifest["assets"][name]["rows"]:
        raise ValueError("catalog row count differs")
    entries = {}
    for kind, key, _, firm, fund, _ in rows:
        if (kind not in {"security", "reporter"} or (kind, key) in entries
                or any(type(n) is not int or n < 0 for n in (firm, fund)) or firm + fund < 1):
            raise ValueError("invalid catalog identity or count")
        entries[kind, key] = {"firm": firm, "fund": fund}
    for kind in ("security", "reporter"):
        counts = [row for (orientation, _), row in entries.items() if orientation == kind]
        if any(sum(row[lane] for row in counts) != totals[lane] for lane in LANES):
            raise ValueError(f"catalog counts differ for {kind} orientation")
        denominator = "security_count" if kind == "security" else "reporter_count"
        for lane in LANES:
            if sum(row[lane] > 0 for row in counts) != manifest["published"][lane][denominator]:
                raise ValueError(f"catalog {kind} count differs for {lane}")
        if kind == "security" and len(counts) != manifest["distinct_securities"]:
            raise ValueError("catalog security denominator differs")
    return entries


def selected_rows(get, manifest, entries, selectors, kind):
    prefix, field = ("s", 1) if kind == "security" else ("r", 3)
    batches = {}
    output = {}
    for selector in selectors:
        if (kind, selector) not in entries:
            raise ValueError(f"{kind} is absent from catalog: {selector}")
        name = shard(prefix, selector)
        batches.setdefault(name, {})[selector] = []
    for name, group in batches.items():
        data = read_asset(get, manifest, name)
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as source:
            count = 0
            for line in source:
                count += 1
                row = json.loads(line)
                if len(row) != len(COLUMNS) or not isinstance(row[field], str) or shard(prefix, row[field]) != name:
                    raise ValueError(f"invalid row orientation in {name}")
                if row[field] in group:
                    group[row[field]].append(tuple(row))
        if count != manifest["assets"][name]["rows"]:
            raise ValueError(f"shard row count differs: {name}")
        for selector, rows in group.items():
            keys = set()
            for row in rows:
                lane, _, _, _, _, shares, value, accession, ordinal, _, url, period = row
                source_key = (lane, accession, ordinal)
                if (lane not in LANES or period != manifest["report_period"]
                        or type(ordinal) is not int or ordinal < 1 or source_key in keys
                        or not isinstance(shares, str) or not isinstance(value, str)
                        or not Decimal(shares).is_finite() or not Decimal(value).is_finite()
                        or not isinstance(url, str) or not url.startswith(SEC_SOURCE)
                        or not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accession)
                        or (accession not in url and accession.replace("-", "") not in url)):
                    raise ValueError(f"invalid provenance or amount for {selector}")
                keys.add(source_key)
            if counts_by_lane(rows) != entries[kind, selector]:
                raise ValueError(f"catalog count differs for {selector}")
            output[selector] = rows
    return output


def probe(get, manifest, securities, reporters):
    if not securities or not reporters:
        raise ValueError("select at least one security and reporter")
    if json.loads(get("manifest", {}, 1_000_000)) != manifest:
        raise ValueError("live manifest differs from the independently pinned manifest")
    totals = validate_manifest(manifest)
    entries = catalog_entries(get, manifest, totals)
    issuer_rows = selected_rows(get, manifest, entries, securities, "security")
    reporter_rows = selected_rows(get, manifest, entries, reporters, "reporter")
    intersections = []
    for security, positions in issuer_rows.items():
        for reporter, portfolio in reporter_rows.items():
            from_issuer = Counter(row for row in positions if row[3] == reporter)
            from_reporter = Counter(row for row in portfolio if row[1] == security)
            if from_issuer != from_reporter:
                raise ValueError(f"issuer and reporter positions differ: {security} {reporter}")
            intersections.append({"security_id": security, "reporter_id": reporter,
                                  "rows": sum(from_issuer.values())})
    if json.loads(get("manifest", {}, 1_000_000)) != manifest:
        raise ValueError("live manifest changed during verification")
    return {
        "tag": manifest["tag"], "report_period": manifest["report_period"],
        "catalog_entries": len(entries), "manifest_position_counts": totals,
        "verified_assets": sorted({"catalog.json.gz", *(shard("s", s) for s in securities),
                                   *(shard("r", r) for r in reporters)}),
        "issuer_counts": {key: counts_by_lane(rows) for key, rows in issuer_rows.items()},
        "reporter_counts": {key: counts_by_lane(rows) for key, rows in reporter_rows.items()},
        "intersections": intersections,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("manifest_sha256")
    parser.add_argument("--security", action="append", required=True)
    parser.add_argument("--reporter", action="append", required=True)
    args = parser.parse_args()
    try:
        data = args.manifest.read_bytes()
        if digest(data) != args.manifest_sha256:
            raise ValueError("reviewed manifest checksum differs")
        receipt = probe(fetch, json.loads(data), args.security, args.reporter)
    except (OSError, ArithmeticError, KeyError, TypeError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    main()
