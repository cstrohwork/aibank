"""Firm-only #75 preflight. ROOT, pinned #593 SQLite, new packet, optional normalized directory.
A denial list is never a grant. No network, DB creation, SQL mutation or serving.
"""
from collections import Counter, defaultdict
from contextlib import closing
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import time

import firm_omissions_scope105 as prior
from firm_omissions_scope105 import check, sha, encode, PERIOD

MAIN = "d50f86304363a9fe304bbdb661ce9cdf7d70c9fe"
TAG = "ownership-market-20260930-715e49b01273e0f3"
PARQUET = "62c2ca2b4d48ff81fef176790933c56368db4db2dcb8619f1909de70f077409c"
PINS = {
    "current-firm-full.json": "a0e7a21ac882e3ec808d21eaa2dccee2ed3d2f3b9118d9e86bcf99b4a151c98d",
    "filings.json.gz": "22b9dbd0aa438d36879dfda3cb1779c01b812ca5a9ab301dc427cce336f9438e",
    "market.json": "69abeb4fad837fbf214fbd28db84eb92ceb90022281ce764884b7a5d8e70c51c",
    "negative.json": "50706942273142efa68603a0babeebdc31c4a75996b4abb01383223c9b3f1621",
    "projection.jsonl": "07d6d19650d88fe9fbb9f58980710629151c939b9375e3ba60cfaa4eb8713f98",
    "scope95.json": "a8e8b42fec537b57811c2a8c232ff19517f58b41dfafc0d66dc0ae9daf351b8a",
    "scope99.json": "f91eca9c6dda1370e275335c6d16e0039adadbe5e5e450aa007871fb28f2c18c"
}
OLD = ("firm", "ownership-market-20260930-08d015f5ab479d2a", PERIOD,
       "065f32b3bd0aced51b11addd890cd7b08afd7789a814f6b605270a7098ee6714",
       "firm-review-ownership-market-20260930-08d015f5ab479d2a")


def pinned(root, name):
    data = (root/name).read_bytes()
    check(sha(data) == PINS[name], name)
    return data


def verify_split(review, excluded, missing):
    check((len(review), len(excluded), len(missing)) == (8731, 44, 149), "filing counts")
    check(not (review & excluded or review & missing or excluded & missing), "filing collision")


def physical(db, keys, expected, generation):
    """Check complete blocked accessions, including unexpected ordinals.
    Probe both ordered indexes, independently of source membership.
    """
    check(db.execute("SELECT * FROM generation").fetchall() == [generation], "generation")
    observed = []
    for a in sorted(keys):
        observed.extend(db.execute("SELECT * FROM positions INDEXED BY source_key "
                                   "WHERE accession=? ORDER BY source_row", (a,)))
    check(observed == expected, "source membership")
    # Do not rely on equality by ordinal alone. Cover extra/misrouted rows as well.
    counts = {}
    for axis, index in [("security_id", "by_security"), ("reporter_id", "by_reporter")]:
        query = f"SELECT * FROM positions INDEXED BY {index} WHERE {axis}=? AND accession=? ORDER BY source_row"
        field = 0 if axis == "security_id" else 2
        groups = defaultdict(list)
        for row in expected:
            groups[row[field], row[6]].append(row)
        probes = {(k[field], a) for a, rows in keys.items() for k in rows if k[field]}
        check(groups.keys() <= probes, "route mismatch")
        for pair in sorted(probes):
            check(db.execute(query, pair).fetchall() == groups.get(pair, []), "reciprocal")
        counts[axis] = len(probes)
    return dict(probes=counts, rows=len(observed), digest=sha(encode(observed)))


def check_review(db, packet, trusted_packet_sha, trusted_generation):
    """Caller must authenticate/pin the complete read-only, single-generation #593 successor first."""
    check(sha(encode(packet)) == trusted_packet_sha and packet["approved"] is False, "untrusted")
    check(len(trusted_generation) == 5 and trusted_generation[:4] == ("firm", TAG, PERIOD, PARQUET)
          and bool(trusted_generation[4]), "successor")
    check(db.execute("SELECT count(*) FROM positions").fetchone() == (3426412,), "review size")
    check(db.execute("SELECT count(*) FROM filing_revision").fetchone() == (8775,), "revision size")
    return physical(db, packet["blocked"], [], trusted_generation)


def build(root, control, directory=None):
    check(sha(Path(prior.__file__).read_bytes()) ==
          "4b757cdd27c9984a4e7a05a4032efc00fef28346f66c8db1253fe42675f2d37d", "Scope105")
    env = prior.methods(root)
    def obj(name):
        return json.loads(pinned(root, name))

    manifest = obj("market.json")
    lead = obj("current-firm-full.json")
    check(manifest["tag"] == TAG and manifest["assets"]["ownership-firm.parquet"]["sha256"] == PARQUET
          and manifest["published"]["firm"]["position_rows"] == 3436018
          and lead["tree"] == prior.NEW_TREE and lead["exact_prior_residual_match"], "market")
    review = json.loads(gzip.decompress(pinned(root, "filings.json.gz")))
    excluded, missing = obj("scope99.json"), lead["ledger"]
    verify_split(set(review), set(excluded), set(missing))
    check(sum(v["rows"] for v in review.values()) == 3426412, "review rows")
    neg = {(v[0], v[1]): v for v in obj("negative.json")}
    check(len(neg) == 9606 and {a for a, _ in neg} == set(excluded), "negative keys")
    pairs = {(v["accession"], v["source_row"]): v for v in
             map(json.loads, pinned(root, "projection.jsonl").splitlines())}
    sources = obj("scope95.json")
    check(len(pairs) == 15953, "overlap rows")
    receipts, blocked, counts, before, lookup = {}, {}, Counter(), [], {}
    for a, record in sorted({**missing, **excluded}.items()):
        data = ((directory or root/"docs")/(a+".json.gz")).read_bytes()
        check(prior.git_object(b"blob", data).hex() == record["blob"], "normalized blob")
        doc = json.loads(gzip.decompress(data))
        check(doc["accession"] == a and doc["report_date"] == PERIOD
              and doc["form"] in ("13F-HR", "13F-HR/A"), "firm identity")
        manager = env["cik_id"](doc["manager_cik"])
        revision = env["revision_kind"](doc)
        if a in excluded:
            check([manager, doc["form"], doc["source"], doc["filing_date"]] ==
                  [record[k] for k in ("reporter", "form", "source", "day")], "archive identity")
        if a in sources:
            check(sha(data) == sources[a]["normalized_sha256"], "overlap identity")
        rows = []
        blocked[a] = rows
        reasons = Counter()
        for row in env["position_rows"](doc, "firm"):
            key = row[:2]
            _, ordinal, sid, issuer, cls, qty, unit, option, usd = row
            screen = prior.classify(row, doc)
            reasons[screen] += 1
            pair = pairs.get(key)
            why, peer = screen, None
            if a in sources:
                check(pair and not pair["review_expected"] and pair["reporter"] == manager
                      and pair["revision"] == revision and pair["security_id"] == sid, "pair")
                peer = pair["peer"]
                why = pair["disposition"]
            market_pin = None
            if key in neg:
                _, _, security, reporter, policy, market_pin = neg.pop(key)
                x = (sid, issuer, manager, doc["manager_name"], format(qty, ".12f"), format(usd, ".12f"),
                     a, ordinal, doc["filing_date"], doc["source"], PERIOD)
                check(screen == "eligible_before_revision_and_overlap" and (sid, manager) == (security, reporter)
                      and sha(encode(x)) == market_pin, "market tuple")
                if pair:
                    check(pair["market_row"] == list(x) and why == policy, "overlap disposition")
                why = policy
                if why in ("additive_chain_review_hold", "partial_add_portfolio", "attribution_review"):
                    before.append(x)
            else:
                check(why in ("ambiguous_additive_overlap", "ineligible_instrument",
                              "ineligible_quantity_or_value", "unresolved_security_identifier")
                      and (not pair or pair["market_row"] is None), "unaccounted ordinal")
            counts[why] += 1
            detail = [sid, ordinal, manager, cls, str(qty) if qty is not None else None,
                      str(usd) if usd is not None else None, unit, option, why, peer, market_pin]
            rows.append(detail)
            lookup[key] = detail
        if a in missing:
            check(record["state"] == "effective" and record["revision"] == revision
                  and record["source_rows"] == len(rows) and reasons == record["reasons"], "omission")
        receipts[a] = dict(blob=record["blob"], normalized=sha(data), source=doc["source"],
                           filed=doc["filing_date"], portfolio=PERIOD, revision=revision, reporter=manager,
                           acceptance=doc.get("accepted_at"), first_public=None, latest_update=None,
                           effective_date=None, trade_date=None, rows=len(rows), digest=sha(encode(rows)),
                           status=record.get("classification", "published_denial"), approved=False)
    check(not neg, "missing ordinal")
    for (a, i), row in lookup.items():
        if row[8] == "ambiguous_additive_overlap":
            b, j, _ = row[9]
            other = lookup[b, j]
            check(b != a and other[8] == row[8] and row[0] == other[0] and row[2] == other[2]
                  and row[3].strip().upper() == other[3].strip().upper() and row[4:6] == other[4:6]
                  and "add" in (receipts[a]["revision"], receipts[b]["revision"]), "overlap peer")
    with control.open("rb") as stream:
        check(hashlib.file_digest(stream, "sha256").hexdigest() == prior.SQL, "control")
    with closing(sqlite3.connect(control.resolve().as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
        old = physical(db, blocked, before, OLD)
    return dict(domain="firm", version=106, main=MAIN, inputs=PINS, tree=prior.NEW_TREE,
                target=["firm", TAG, PERIOD, PARQUET], control=prior.SQL, control_readback=old,
                counts=counts, receipts=receipts, blocked=blocked, approved=False, admitted=0,
                columns=["security_id", "source_row", "reporter_id", "class", "shares", "usd",
                         "unit", "option", "reason", "overlap_peer", "published_tuple_sha256"],
                target_readback=None)


if __name__ == "__main__":
    start = time.perf_counter()
    data = build(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[4]) if len(sys.argv) == 5 else None)
    raw = encode(data)
    with Path(sys.argv[3]).open("xb") as stream:
        stream.write(raw)
    print(sha(raw), len(raw), data["control_readback"], sum(data["counts"].values()),
          round(time.perf_counter()-start, 4))
