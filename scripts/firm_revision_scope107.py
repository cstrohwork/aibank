"""Read-only firm #593 revision and position comparison. Never builds a database.
Usage: python3 -B scripts/firm_revision_scope107.py INPUT_DIR OLD_REVIEW NEW_JSON
"""
from collections import Counter, defaultdict
from contextlib import closing
import gzip
import hashlib
from itertools import groupby
import json
from pathlib import Path
import sqlite3
import sys
import time

import firm_denial_scope106 as prior
from firm_denial_scope106 import check, encode, sha, TAG, PARQUET, PERIOD

MAIN = "31c0e3ee1d43a2e28b031448c1ff04a48aee821e"
PINS = {"market.json": prior.PINS["market.json"],
        "filings.json.gz": prior.PINS["filings.json.gz"],
        "negative.json": prior.PINS["negative.json"],
        "scope99.json": prior.PINS["scope99.json"],
        "output106.json": "93284e5afb3e69e8a0df0392637510304a11d1956ee03ba426eb8ee123fd81d3",
        "transition.json": "8a5e0f38280c76cb46bce7d3ba78a577a4026c305f1e18dceeec6d67b1657f27"}
SOURCE = "SELECT * FROM positions INDEXED BY source_key ORDER BY accession,source_row"
REV = "SELECT accession,revision,disposition FROM filing_revision ORDER BY accession"
TARGET = ("firm", TAG, PERIOD, PARQUET)
EXTRA = {"attribution_review", "additive_chain_review_hold", "partial_add_portfolio"}


def read(root, name):
    data = (root/name).read_bytes()
    check(sha(data) == PINS[name], name)
    return json.loads(gzip.decompress(data) if name.endswith(".gz") else data)


def open_verified(path, pin):
    path = path.resolve(strict=True)
    check(not any(Path(str(path)+s).exists() for s in ("-wal", "-journal")), "nonfinal database")
    with path.open("rb") as stream:
        check(hashlib.file_digest(stream, "sha256").hexdigest() == pin, "physical pin")
    return closing(sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1", uri=True))


def position_leaf(a, rows, record, clocks):
    # Compact UTF-8 arrays, one LF per row. Scope87 binds the same 11 fields
    # followed by revision and the four independently sourced disclosure cells.
    leaf = hashlib.sha256(b"firm/13F/scope59/v1\n")
    body = hashlib.sha256()
    ordinals = hashlib.sha256()
    tail = encode([record["revision"], None, None, None, None])[1:]
    n = last = clocked = 0
    for row in rows:
        check(len(row) == 11 and row[6] == a and row[10] == PERIOD and
              (row[2], row[8], row[9]) == (record["reporter"], record["day"], record["source"]),
              "source identity")
        j = row[7]
        check(type(j) is int and j > last, "source ordinal")
        last = j
        n += 1
        raw = (json.dumps(row, ensure_ascii=False, separators=(",", ":"), allow_nan=False)+"\n").encode()
        body.update(raw)
        ordinals.update(j.to_bytes(8, "big"))
        if (a, j) in clocks:
            x = clocks[a, j]
            check(list(row) == x[:11] and x[11] == record["revision"] and x[12] == row[8]
                  and x[13] is None and x[14] and x[15] == record["raw_sha256"], "clock")
            leaf.update(encode(x))
            clocked += 1
        else:
            leaf.update(raw[:-2]+b","+tail)
    check((n, clocked, last, ordinals.hexdigest(), leaf.hexdigest()) ==
          (record["rows"], record["clocks"], record["last"], record["ordinal_sha256"], record["leaf"]),
          "revision or position mismatch")
    return body.hexdigest()


def negative_map(negatives, denied, ticket):
    check(sha(encode(ticket)) == PINS["output106.json"], "denial receipt")
    groups = defaultdict(dict)
    for a, j, sid, owner, policy, pin in negatives:
        check(a in denied and type(j) is int and j > 0 and j not in groups[a], "negative key")
        row = ticket["blocked"][a][j-1]
        check(row[:3] == [sid, j, owner] and row[8] == policy and row[-1] == pin, "denial drift")
        groups[a][j] = (policy, pin)
    check(set(groups) == set(denied) and len(negatives) == 9606, "negative coverage")
    return groups


def revisions(old, review, denied, added, groups, ticket):
    check(len(old) == 8773 and set(old).isdisjoint(added) and
          set(old) | set(added) == set(review) | set(denied), "revision population")
    check(not set(review).intersection(ticket["blocked"]), "denied accession")
    ledger = {}
    for a in sorted(set(old) | set(added)):
        kind, state = old[a] if a in old else ("original", "effective")
        source = review.get(a) or denied[a]
        expected = review[a]["revision"] if a in review else ticket["receipts"][a]["revision"]
        check(kind == expected, "revision kind")
        reason, rows = None, 0
        if a in groups:
            reasons = {p for p, _ in groups[a].values()}
            check(len(reasons) == 1, "mixed denial")
            reason = reasons.pop()
            rows = len(groups[a])
        check(state == ("effective" if not reason or reason in EXTRA else reason), "disposition")
        # Never label the extra 19 effective-by-resolver filings releasable.
        ledger[a] = dict(revision=kind, resolver_disposition=state, exclusion=reason,
                         market_rows=rows if reason else source["rows"], review_rows=0 if reason else source["rows"],
                         policy=reason or "review_only", reporter=source["reporter"], filed=source["day"],
                         source=source["source"], raw_sha256=source["raw_sha256"], approved=False)
    return ledger


def build(root, control):
    check(sha(Path(prior.__file__).read_bytes()) ==
          "f56f574360d870f1ac1da614e652ed61542b7b243576d1b8d301bfbcbf1e97d7", "Scope106")
    review, denied, ticket = (read(root, n) for n in ("filings.json.gz", "scope99.json", "output106.json"))
    tx, manifest = read(root, "transition.json"), read(root, "market.json")
    check(tuple(tx["current"]["tuple"]) == tuple(ticket["target"]) == TARGET and manifest["tag"] == TAG,
          "target")
    groups = negative_map(read(root, "negative.json"), denied, ticket)
    clocks = {(x["row"][6], x["row"][7]): x["row"] for x in tx["review"]}
    additions = defaultdict(list)
    for key, row in sorted(clocks.items()):
        additions[key[0]].append(row[:11])
    check(len(clocks) == len(tx["review"]) == 98 and len(additions) == 2, "clock coverage")
    leaves, removed = {}, {}
    with open_verified(control, prior.prior.SQL) as db:
        check(db.execute("SELECT * FROM generation").fetchall() == [prior.OLD], "control")
        old = {a: (rev, state) for a, rev, state in db.execute(REV)}
        ledger = revisions(old, review, denied, additions, groups, ticket)
        for a, stream in groupby(db.execute(SOURCE), key=lambda r: r[6]):
            check(a in old and a not in leaves and a not in removed, "prior keys")
            if a in groups:
                seen = {}
                for row in stream:
                    reason, digest = groups[a][row[7]]
                    check(reason in EXTRA and sha(encode(row)) == digest and row[7] not in seen,
                          "turnover tuple")
                    seen[row[7]] = digest
                removed[a] = len(seen)
            else:
                leaves[a] = position_leaf(a, stream, review[a], {})
    check(removed == {a: v["market_rows"] for a, v in ledger.items() if v["exclusion"] in EXTRA},
          "turnover coverage")
    for a, rows in additions.items():
        leaves[a] = position_leaf(a, rows, review[a], clocks)
    check(leaves.keys() == review.keys() and len(leaves) == 8731, "review set")
    for a, v in ledger.items():
        v["position_sha256"] = leaves.get(a)
    counts = Counter(v["policy"] for v in ledger.values())
    check(sum(v["market_rows"] for v in ledger.values()) == manifest["published"]["firm"]["position_rows"]
          == 3436018 and sum(v["review_rows"] for v in ledger.values()) == 3426412, "totals")
    return dict(version=107, main=MAIN, target=list(TARGET), inputs=PINS, predecessor=prior.prior.SQL,
                counts=counts, ledger=ledger, removed=removed, added={a: len(v) for a, v in additions.items()},
                approved=False, admitted=0, observed_successor=None, position_root=sha(encode(leaves)))


def compare(root, packet, trusted_packet, path, trusted_physical, generation):
    """Only for an independently authenticated immutable #593-format review candidate.
    Compare pre-exclusion resolver states separately from post-veto position membership.
    No approval, clock completeness, host, or rollback assertion.
    """
    check(sha(encode(packet)) == trusted_packet and packet["target"] == list(TARGET)
          and packet["approved"] is False and not packet["admitted"], "packet")
    ticket, review, tx = (read(root, n) for n in ("output106.json", "filings.json.gz", "transition.json"))
    clocks = {(x["row"][6], x["row"][7]): x["row"] for x in tx["review"]}
    with open_verified(path, trusted_physical) as db:
        guard = prior.check_review(db, ticket, PINS["output106.json"], generation)
        check(list(db.execute(REV)) == [(a, v["revision"], v["resolver_disposition"])
                                       for a, v in sorted(packet["ledger"].items())], "revision drift")
        actual = {}
        for a, rows in groupby(db.execute(SOURCE), key=lambda r: r[6]):
            check(a in review and a not in actual, "source membership")
            actual[a] = position_leaf(a, rows, review[a], clocks)
            check(actual[a] == packet["ledger"][a]["position_sha256"], "position")
        check(actual.keys() == review.keys() and sha(encode(actual)) == packet["position_root"], "root")
        return dict(physical=trusted_physical, denial=guard, matched=len(actual), approved=False)


if __name__ == "__main__":
    start = time.perf_counter()
    packet = build(Path(sys.argv[1]), Path(sys.argv[2]))
    raw = encode(packet)
    with Path(sys.argv[3]).open("xb") as out:
        out.write(raw)
    print(sha(raw), len(raw), packet["counts"], packet["position_root"], round(time.perf_counter()-start, 4))
