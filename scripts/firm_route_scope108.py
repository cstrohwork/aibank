"""Bounded firm-only comparison for #75. INPUT_DIR READ_ONLY_SUCCESSOR NEW_JSON.
No database creation, HTTP requests, production permissions or public output.
"""
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time

import firm_revision_scope107 as rev
from firm_revision_scope107 import check, encode, sha

PHYSICAL = "1c160127f8b86b5fac81db8c73e32d0749e7e49940f72bd2b5763af63763aa70"
REVISION = "7404e9ba1996cee497c3de9da559b24098cc765051b4f285f115d9111329c8c8"
DENY = "2eb16544b25c6f68520a7ca806e08e632b1cb18c961658df0b9998d34639f905"
GEN = rev.TARGET + ("firm-current-private-scope107-7404e9ba1996cee4",)
PAGE = 200
AXES = {
    0: "SELECT * FROM positions INDEXED BY by_security WHERE security_id=? ORDER BY reporter_id,accession,source_row",
    2: "SELECT * FROM positions INDEXED BY by_reporter WHERE reporter_id=? ORDER BY security_id,accession,source_row",
}


def pinned(path, digest):
    data = path.read_bytes()
    check(sha(data) == digest, "pin")
    return json.loads(data)


def exclusion_rows(root, negatives):
    source = rev.prior.prior
    env = source.methods(root)
    rows = {}
    targets = {(a, j): (sid, owner, digest) for a, j, sid, owner, _, digest in negatives}
    for a, ref in rev.read(root, "scope99.json").items():
        data = (root/"docs"/(a+".json.gz")).read_bytes()
        check(source.git_object(b"blob", data).hex() == ref["blob"], "archive blob")
        doc = json.loads(gzip.decompress(data))
        owner = env["cik_id"](doc["manager_cik"])
        check(doc["accession"] == a and doc["report_date"] == rev.PERIOD and
              doc["form"] in ("13F-HR", "13F-HR/A"), "filing")
        for _, j, sid, issuer, cls, qty, unit, option, usd in env["position_rows"](doc, "firm"):
            if (a, j) not in targets:
                continue
            row = (sid, issuer, owner, doc["manager_name"], format(qty, ".12f"), format(usd, ".12f"),
                   a, j, doc["filing_date"], doc["source"], rev.PERIOD)
            check(targets[a, j] == (sid, owner, sha(encode(row))), "excluded content")
            rows[a, j] = row
    check(len(rows) == len(negatives) == 9606, "negative denominator")
    return [rows[a, j] for a, j, *_ in negatives]


def route(key, axis, native, indices, excluded, manifest):
    # SQLite index order differs from the public shard's within-lane order.
    # Keep both, and preserve the exact displaced ordinal and page for each hold.
    ordered = hashlib.sha256()
    items = {}
    def put(row, index):
        pair = row[6:8]
        check(len(row) == 11 and row[axis] == key and row[10] == rev.PERIOD
              and type(row[7]) is int and row[7] > 0 and pair not in items, "route identity")
        data = encode(row)
        items[pair] = (data, index)
        if index is None:
            ordered.update(data)
    for row in native:
        put(row, None)
    n = len(items)
    for index in indices:
        put(excluded[index], index)
    pre, post = hashlib.sha256(), hashlib.sha256()
    moved = kept = 0
    pages, removed = [], []
    for i, pair in enumerate(sorted(items)):
        data, index = items[pair]
        if i % PAGE == 0:
            pages.append(hashlib.sha256())
        pages[-1].update(data)
        pre.update(data)
        if index is None:
            moved += i//PAGE != kept//PAGE
            kept += 1
            post.update(data)
        else:
            removed.append([i, index])
    h = sha(key.encode())
    file = ("s-" if axis == 0 else "r-")+h[0]+str(int(h[1], 16)//4)+".json.gz"
    return dict(asset=file, asset_sha256=manifest["assets"][file]["sha256"], must_deny=True,
                native_rows=n, native_order_sha256=ordered.hexdigest(), expected_market_rows=len(items),
                preview_order_sha256=pre.hexdigest(), filtered_order_sha256=post.hexdigest(),
                preview_pages=[p.hexdigest() for p in pages], removed=removed, displaced_pages_rows=moved)


def compare_preview(result, negatives, pages):
    """Veto drift in an independently bound firm-only #704 route including page boundaries.
    Pages are parsed JSON arrays of 12-column rows with lane, in display order.
    """
    pins = result["preview_pages"]
    check(len(pages) == len(pins), "page count")
    removed = dict(result["removed"])
    i = 0
    whole, filtered = hashlib.sha256(), hashlib.sha256()
    for page, pin in zip(pages, pins):
        check(len(page) == min(PAGE, result["expected_market_rows"]-i), "page length")
        part = hashlib.sha256()
        for row in page:
            check(len(row) == 12 and row[0] == "firm", "lane")
            data = encode(row[1:])
            part.update(data)
            whole.update(data)
            if i in removed:
                check(sha(data) == negatives[removed[i]][-1], "hold")
            else:
                filtered.update(data)
            i += 1
        check(part.hexdigest() == pin, "page")
    check(i == result["expected_market_rows"] and i-len(removed) == result["native_rows"]
          and whole.hexdigest() == result["preview_order_sha256"]
          and filtered.hexdigest() == result["filtered_order_sha256"], "route drift")


def reciprocal(db, routes):
    # Group by security during a reporter-index scan. For a fixed security
    # this yields exactly the same reporter/accession/ordinal sequence.
    proof = {k: hashlib.sha256() for k in routes if k.startswith("cusip:")}
    n = 0
    for row in db.execute("SELECT * FROM positions INDEXED BY by_reporter "
                          "ORDER BY reporter_id,security_id,accession,source_row"):
        if row[0] in proof:
            proof[row[0]].update(encode(row))
            n += 1
    check(n == 2548978 and all(v.hexdigest() == routes[k]["native_order_sha256"]
                               for k, v in proof.items()), "reciprocal mismatch")
    return n


def build(root, path):
    packet = pinned(root/"output107.json", REVISION)
    deny = pinned(root/"deny.json", DENY)
    negatives = rev.read(root, "negative.json")
    manifest = rev.read(root, "market.json")
    excluded = exclusion_rows(root, negatives)
    expected = defaultdict(list)
    for i, row in enumerate(excluded):
        for axis in AXES:
            expected[row[axis]].append(i)
    check(expected.keys() == deny.keys() and len(deny) == 3037, "key denominator")
    physical = rev.compare(root, packet, REVISION, path, PHYSICAL, GEN)
    clocks = sorted(tuple(x["row"][6:8]+x["row"][11:]) for x in rev.read(root, "transition.json")["review"])
    routes = {}
    with rev.open_verified(path, PHYSICAL) as db:
        check([list(r) for r in db.execute("SELECT * FROM position_exclusion ORDER BY accession,source_row")]
              == negatives, "physical exclusions")
        check(list(db.execute("SELECT * FROM position_disclosure ORDER BY accession,source_row"))
              == clocks and len(clocks) == 98, "clock mismatch")
        for key, ref in deny.items():
            axis = 0 if key.startswith("cusip:") else 2
            check(ref["must_deny"] is True and expected[key] == ref["negative_indices"], "denial")
            r = route(key, axis, db.execute(AXES[axis], (key,)), expected[key], excluded, manifest)
            check((r["native_rows"], r["expected_market_rows"]) == (ref["physical"], ref["market"]), "count")
            routes[key] = r
        matched = reciprocal(db, routes)
    counts = {}
    for prefix in ("cusip:", "cik:"):
        group = [v for k, v in routes.items() if k.startswith(prefix)]
        counts[prefix] = dict(keys=len(group), empty=sum(not v["native_rows"] for v in group),
                              expected=sum(v["expected_market_rows"] for v in group),
                              physical=sum(v["native_rows"] for v in group),
                              moved=sum(v["displaced_pages_rows"] for v in group),
                              pages=sum(len(v["preview_pages"]) for v in group))
        check(counts[prefix]["expected"]-counts[prefix]["physical"] == 9606, "axis")
    return dict(scope=108, domain="firm", generation=GEN, physical=physical, revision=REVISION,
                deny=DENY, negative_sha256=rev.PINS["negative.json"], manifest=rev.PINS["market.json"],
                approved=False, admitted=0, hosted_observed=False, page_size=PAGE, counts=counts,
                matched_reciprocal=matched, clocks=len(clocks), exclusions=len(excluded), routes=routes)


if __name__ == "__main__":
    start = time.perf_counter()
    packet = build(Path(sys.argv[1]), Path(sys.argv[2]))
    data = encode(packet)
    with Path(sys.argv[3]).open("xb") as out:
        out.write(data)
    print(sha(data), len(data), packet["counts"], round(time.perf_counter()-start, 4))
