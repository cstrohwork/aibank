#!/usr/bin/env python3
"""Check a retained stage receipt and probe the existing public market Worker."""
import argparse
from collections import Counter
from datetime import date
import gzip
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
from urllib.parse import urlencode, urlsplit
from subprocess import PIPE, run
from zipfile import ZipFile

MARKET = "https://capitalsignal-ownership-pilot.cstrohwork.workers.dev/ownership/v2/"
PILOTS = {"AAPL": "cusip:037833100", "KDP": "cusip:49271V100",
          "NVDA": "cusip:67066G104", "SPGI": "cusip:78409V104"}
PROOF_FILES = {"active.json", "manifest.json", "source-main.txt", "source-review.json",
               "retained-build.json", "draft-readback.json"}


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def bound_receipt(proof, proof_pin, candidate_pin, predecessor_pin, holds_path, output):
    require(sha256(proof.read_bytes()).hexdigest() == proof_pin, "stage artifact pin changed")
    with ZipFile(proof) as archive:
        files = [item for item in archive.infolist() if not item.is_dir()]
        names = [PurePosixPath(item.filename).name for item in files]
        require(len(names) == len(PROOF_FILES) and set(names) == PROOF_FILES
                and sum(item.file_size for item in files) < 250_000, "unexpected stage proof inventory")
        contents = dict(zip(names, map(archive.read, files), strict=True))
    prior = contents["active.json"]
    candidate = contents["manifest.json"]
    require(sha256(prior).hexdigest() == predecessor_pin and prior.endswith(b"\n")
            and sha256(candidate).hexdigest() == candidate_pin, "stage manifest pins changed")
    old, new = json.loads(prior), json.loads(candidate)
    delta = new["retained_role_correction"]
    receipt = json.loads(contents["draft-readback.json"])
    staged = json.loads(contents["retained-build.json"])
    authoritative = json.loads(holds_path.read_bytes())
    holds = {item["accession"]: item["source_rows"] for item in authoritative["filings"]}
    removed = staged["removed_by_accession"]
    unserved = staged["unserved_by_accession"]
    hold_pin = sha256(holds_path.read_bytes()).hexdigest()
    require(new["tag"] != old["tag"] and new["report_period"] == old["report_period"] == authoritative["report_period"]
            and delta["predecessor_tag"] == old["tag"] and delta["predecessor_manifest_sha256"] == sha256(prior[:-1]).hexdigest()
            and staged["native_predecessor_manifest_sha256"] == predecessor_pin
            and staged["candidate_manifest_sha256"] == candidate_pin and staged["candidate_tag"] == new["tag"]
            and all(staged[key] == value for key, value in delta.items()), "retained predecessor binding failed")
    require(delta["hold_manifest_sha256"] == hold_pin == json.loads(contents["source-review.json"])["hold_manifest_sha256"]
            and len(holds) == delta["filings"] and sum(holds.values()) == delta["source_rows_on_hold"]
            and (removed.keys() | unserved.keys()) == holds.keys()
            and all(count == removed.get(a, 0) + unserved.get(a, 0) for a, count in holds.items())
            and all(type(value) is int and value > 0 for value in (*removed.values(), *unserved.values()))
            and sum(removed.values()) == delta["removed_served_rows"] and delta["new_admitted_rows"] == 0,
            "current role holds failed per-accession reconciliation")
    require(new["published"]["firm"]["position_rows"] ==
            old["published"]["firm"]["position_rows"] - delta["removed_served_rows"]
            and new["published"]["fund"] == old["published"]["fund"]
            and new["assets"]["ownership-fund.parquet"] == old["assets"]["ownership-fund.parquet"],
            "candidate is outside the deletion-only lane")
    expected = {"tag": new["tag"], "manifest_sha256": candidate_pin, "verified_asset_files": 1 + len(new["assets"]),
                "verified_asset_bytes": len(candidate) + sum(item["bytes"] for item in new["assets"].values())}
    require(receipt == expected, "stage provider receipt differs from the pinned candidate")
    (output / "prior.json").write_bytes(prior)
    (output / "candidate.json").write_bytes(candidate)
    return expected


def get(url, expected_size):
    result = run(["curl", "--silent", "--show-error", "--fail", "--location",
                  "--proto", "=https", "--proto-redir", "=https", "--max-time", "15",
                  "--max-filesize", str(expected_size), url], stdout=PIPE, check=True).stdout
    require(len(result) <= expected_size, "oversized market response")
    return result


def fetch_asset(m, name):
    descriptor = m["assets"][name]
    raw = get(MARKET + "asset?" + urlencode({"tag": m["tag"], "asset": name}), descriptor["bytes"])
    require(len(raw) == descriptor["bytes"] and sha256(raw).hexdigest() == descriptor["sha256"],
            f"public market asset differs from verified release: {name}")
    return gzip.decompress(raw)


def shard(prefix, identity):
    h = sha256(identity.encode()).hexdigest()
    return f"{prefix}-{h[0]}{int(h[1], 16) // 4}.json.gz"


def probe(manifest, holds_path):
    m = json.loads(manifest.read_bytes())
    holds = {item["accession"] for item in json.loads(holds_path.read_bytes())["filings"]}
    catalog = json.loads(fetch_asset(m, "catalog.json.gz"))
    require(len(catalog) == m["assets"]["catalog.json.gz"]["rows"], "public catalog count mismatch")
    shards = {}

    def rows(name):
        if name not in shards:
            positions = [json.loads(line) for line in fetch_asset(m, name).splitlines()]
            require(len(positions) == m["assets"][name]["rows"] and all(row[7] not in holds for row in positions),
                    f"invalid public shard row count or held accession: {name}")
            shards[name] = positions
        return shards[name]

    checked = Counter()
    for ticker, sid in PILOTS.items():
        issuer = [row for row in rows(shard("s", sid)) if row[1] == sid]
        for lane, count_index in (("firm", 3), ("fund", 4)):
            lane_rows = [row for row in issuer if row[0] == lane]
            expected = [entry[count_index] for entry in catalog if entry[0] == "security" and entry[1] == sid
                        and entry[5] == ticker]
            require(expected == [len(lane_rows)] and lane_rows, f"public {ticker}/{lane} issuer count differs")
            target = lane_rows[0]
            inverse = [row for row in rows(shard("r", target[3]))
                       if row[0] == lane and row[1] == sid and row[3] == target[3]]
            require(inverse == [row for row in lane_rows if row[3] == target[3]],
                    f"public {ticker}/{lane} reciprocal rows differ")
            for row in inverse:
                source = urlsplit(row[10])
                require(source.scheme == "https" and source.hostname == "www.sec.gov"
                        and source.path.startswith("/Archives/edgar/data/")
                        and row[7].replace("-", "") in source.path.replace("-", "")
                        and row[11] == m["report_period"] and date.fromisoformat(row[9]) >= date.fromisoformat(row[11]),
                        f"public {ticker}/{lane} source or filing chronology differs")
            checked[f"{ticker}/{lane}"] = len(inverse)
    return {"tag": m["tag"], "reciprocal": checked, "shards": sorted(shards)}


def active(manifest):
    expected = json.loads(manifest.read_bytes())
    observed = json.loads(get(MARKET + "manifest", 250_000))
    require(observed == expected, "Worker is not serving the expected manifest")
    return {"active_tag": observed["tag"], "published": observed["published"]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    bind = commands.add_parser("bind-proof")
    bind.add_argument("proof", type=Path)
    bind.add_argument("proof_sha256")
    bind.add_argument("candidate_sha256")
    bind.add_argument("predecessor_sha256")
    bind.add_argument("holds", type=Path)
    bind.add_argument("output", type=Path)
    canary = commands.add_parser("probe")
    canary.add_argument("manifest", type=Path)
    canary.add_argument("holds", type=Path)
    read = commands.add_parser("active")
    read.add_argument("manifest", type=Path)
    args = cli.parse_args()
    if args.command == "bind-proof":
        result = bound_receipt(args.proof, args.proof_sha256, args.candidate_sha256,
                               args.predecessor_sha256, args.holds, args.output)
    elif args.command == "probe":
        result = probe(args.manifest, args.holds)
    else:
        result = active(args.manifest)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
