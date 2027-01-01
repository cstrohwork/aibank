"""Private firm replacement lineage comparison. Never creates or mutates a database.
python3 -B scripts/firm_lineage_scope109.py firm109 current.sqlite NEW_JSON
"""
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time
from zoneinfo import ZoneInfo

import firm_route_scope108 as prior
from firm_revision_scope107 import encode, sha, check, PERIOD, open_verified

PIN = "176e16a0fcd932690793a35e5eaabbb70cdb5e34c0cd0ff87f5829a7a0bb86dd"
EASTERN = ZoneInfo("America/New_York")
COLUMNS = ["accession", "source_row", "revision", "first_public_filed_on",
           "latest_public_update_on", "sec_accepted_at", "raw_sha256"]


def streams(root, name):
    with (gzip.open if name.endswith(".gz") else open)(root/name, "rb") as f:
        yield from map(json.loads, f)


def accepted(report):
    stamp = report["sec_acceptance_header"]
    t = datetime.strptime(stamp, "%Y%m%d%H%M%S")
    check(t.strftime("%Y%m%d%H%M%S") == stamp and
          t.replace(tzinfo=EASTERN, fold=0).utcoffset() == t.replace(tzinfo=EASTERN, fold=1).utcoffset(),
          "ambiguous acceptance")
    return t.replace(tzinfo=EASTERN).isoformat()


def endpoints(e):
    a, o = e["observed"], e["original"]
    if "members" in e:
        return e["members"][o], e["members"][a]
    return e["prior"], e["current"]


def validate_event(e, reports, lines):
    a, o = e["observed"], e["original"]
    first, latest = e["first_public_filed_on"], e["latest_public_update_on"]
    check(e["trade_date"] is None and e["position_effective_date"] is None, "unsourced date")
    p, c = endpoints(e)
    if e["reasons"]:
        check(first is None and latest is None and e.get("status", "unresolved") == "unresolved",
              "held clock")
        return "unresolved"
    check(max(len(p), len(c)) == 1 and len(e.get("chain", e.get("members", [o, a]))) == 2,
          "nonunique chain")
    left, right = reports[o], reports[a]
    check(left["form"] == "13F-HR" and right["form"] == "13F-HR/A" and
          left["filed_as_of"] < right["filed_as_of"] and accepted(left) < accepted(right)
          and not any(x.get("date_conflict") for x in (left, right)), "ordering")
    for key, ordinals in ((o, p), (a, c)):
        for j in ordinals:
            line = lines[key, j]
            check(line["reporter_id"] == e["reporter_id"] and line["security_id"] == e["security_id"]
                  and line["kind"] == "share", "line")
    if p and c:
        old, new = lines[o, p[0]], lines[a, c[0]]
        check(all(old.get(k) == new.get(k) for k in
                  ("title", "figi", "discretion", "manager", "unit", "option")), "identity drift")
        changed = any(Decimal(old[k]) != Decimal(new[k]) for k in ("shares", "value"))
        status = "amended" if changed else "unchanged"
    else:
        status = "new" if c else "removed"
    check(e["status"] == status and first == (left if p else right)["filed_as_of"] and
          latest == (right["filed_as_of"] if status in ("amended", "removed") else None), "temporal drift")
    return status


def bind(db, root, sources, revision):
    check(list(db.execute("SELECT * FROM generation")) == [prior.GEN], "generation")
    check([r[1] for r in db.execute("PRAGMA table_info(position_disclosure)")] == COLUMNS, "clock schema")
    clocks = sorted(x["row"][6:8]+x["row"][11:] for x in json.loads((root/"transition.json").read_bytes())["review"])
    check([list(r) for r in db.execute("SELECT * FROM position_disclosure ORDER BY accession,source_row")]
          == clocks and len(clocks) == 98, "baseline")
    physical = {}
    for a, ref in sources.items():
        check(db.execute("SELECT revision,disposition FROM filing_revision WHERE accession=?", (a,)).fetchone()
              == ("replace", "effective"), "revision")
        digest = hashlib.sha256()
        for row in db.execute("SELECT * FROM positions INDEXED BY source_key WHERE accession=? ORDER BY source_row", (a,)):
            check(row[2] == ref["reporter"] and row[8:] == (ref["filing_day"], ref["source"], PERIOD),
                  "source identity")
            physical[a, row[7]] = row
            digest.update(encode(row))
        check(digest.hexdigest() == revision[a]["position_sha256"], "native leaf")
    review = list(streams(root, "review.jsonl.gz"))
    check(len(physical) == len(review) == 110223 and
          [physical[k] for k in sorted(physical)] == sorted(map(tuple, review), key=lambda r: r[6:8]),
          "review mismatch")
    negatives = json.loads((root/"negative.json").read_bytes())
    check([list(r) for r in db.execute("SELECT * FROM position_exclusion ORDER BY accession,source_row")]
          == negatives, "physical exclusion drift")
    return physical, negatives, clocks


def build(root, path):
    pins = prior.pinned(root/"pins.json", PIN)
    for name, pin in pins.items():
        check(sha((root/name).read_bytes()) == pin, name)
    revision = prior.pinned(root/"output107.json", prior.REVISION)["ledger"]
    sources = json.loads((root/"sources.json").read_bytes())
    check(len(sources) == 80 and set(sources) == {a for a, v in revision.items()
          if v["revision"] == "replace" and not v["exclusion"]}, "scope")
    with open_verified(path, prior.PHYSICAL) as db:
        native, negatives, baseline = bind(db, root, sources, revision)
    veto = {r[2] for r in negatives}
    rejected = {(a, j): reason for a, j, reason, _ in streams(root, "rejected.jsonl")}
    check(len(rejected) == 1343 and not rejected.keys() & native.keys(), "rejection ledger")
    population = native.keys() | rejected.keys()
    observed, covered, review, removals, groups = set(), set(), [], [], []
    counts, holds, outside, collisions = Counter(), Counter(), Counter(), Counter()
    for scope in (82, 83, 84, 86):
        reports = json.loads((root/f"{scope}-reports.json").read_bytes())
        prefix = str(scope)+"-"
        lines = {(r["accession"], r["ordinal"]): r for r in
                 streams(root, prefix+("ledger.jsonl" if scope == 82 else "lines.jsonl.gz"))}
        for a in sources.keys() & reports.keys():
            r, ref = reports[a], sources[a]
            check(r["raw_sha256"] == ref["raw_sha256"] == revision[a]["raw_sha256"] and
                  r["sec_acceptance_header"] == ref["acceptance_header"] and
                  r["filed_as_of"] == ref["filing_day"] and r["archive_sha256"] == ref["asset_sha256"]
                  and r["source"] == ref["source"] and r["portfolio_date"] == PERIOD, "source chain")
            keys = {(a, j) for j in range(1, r["table_rows"]+1)}
            check(keys <= lines.keys() and keys <= population, "source row gap")
        for index, e in enumerate(streams(root, prefix+"events.jsonl"+("" if scope == 82 else ".gz"))):
            a, o, sid = e["observed"], e["original"], e["security_id"]
            p, c = endpoints(e)
            check(a in sources and reports[o]["portfolio_date"] == PERIOD and
                  sources[a]["reporter"] == e["reporter_id"], "event source")
            observed.add(a)
            status = validate_event(e, reports, lines)
            collision = sid in veto
            if status == "removed":
                removals.append([o, p[0], a, sid, e["reporter_id"], e["first_public_filed_on"],
                                 e["latest_public_update_on"], accepted(reports[a]), collision])
            surviving = []
            for j in c:
                key = a, j
                if key in rejected:
                    check(status == "unresolved", "excluded clock")
                    outside[rejected[key]] += 1
                    continue
                check(key in native and key not in covered, "membership")
                row, line = native[key], lines[key]
                check(row[0] == sid == line["security_id"] and row[2] == line["reporter_id"]
                      and Decimal(row[4]) == Decimal(line["shares"]) and Decimal(row[5]) == Decimal(line["value"]),
                      "amount or identity")
                covered.add(key)
                surviving.append(j)
                counts[status] += 1
                holds.update(e["reasons"])
                if collision:
                    collisions[status] += 1
                if status != "unresolved" and not collision:
                    review.append([a, j, "replace", e["first_public_filed_on"], e["latest_public_update_on"],
                                   accepted(reports[a]), reports[a]["raw_sha256"]])
            groups.append([scope, index, o, p, a, surviving, sid, e["reporter_id"], status, collision,
                           e["reasons"]])
    check(observed == sources.keys() and covered == native.keys(), "coverage")
    review.sort()
    return dict(scope=109, domain="firm", generation=prior.GEN, physical=prior.PHYSICAL, portfolio=PERIOD,
                approved=False, admitted=0, must_deny=True, effective_date=None, trade_date=None,
                input_sha256=PIN, review_columns=COLUMNS, review=review, inverse_keys=[r[:2] for r in review],
                original_baseline_sha256=sha(encode(baseline)), groups=groups, removed_events=removals,
                counts=counts, overlapping_reasons=holds, negative_security_overlap=collisions,
                excluded=Counter(rejected.values()), excluded_in_events=outside)


if __name__ == "__main__":
    t = time.perf_counter()
    result = build(Path(sys.argv[1]), Path(sys.argv[2]))
    raw = encode(result)
    with open(sys.argv[3], "xb") as f:
        f.write(raw)
    print(sha(raw), len(raw), len(result["review"]), len(result["removed_events"]), result["counts"],
          result["negative_security_overlap"], round(time.perf_counter()-t, 4))
