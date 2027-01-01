"""Firm-only #593 accession accounting. No SQL writes or approval path.
python3 scripts/firm_omissions_scope105.py ROOT NEW_OUTPUT [FULL_593_13F_DIR]
Optional directory must match the complete 37,201-blob #593 tree.
"""
import ast
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date, datetime
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
import time

MAIN = "68516514a169bf14d3e2a64c4d6a2b7b9a6c7efe"
AUDIT = "1152e6f243a8a48f1573c14925879c390ede4fd0"
OLD_TREE = "87b2585949bf70c389b8fb13afea452d94d5144c"
NEW_TREE = "f9a78986066945b1d4385fac015fba9f47a6feeb"
PERIOD = "2026-09-30"
SQL = "960d5724d9bf79aff631fd828613221109f0b73ba1c17af46a9d1e69a2619545"
PINS = {
    "pins.json": "5583684a95d2f45d9540fa78767c643438a96767cf73bd411e23230df823391d",
    "audit.json": "7e1cfff5aac6accb5d97d4a993d3882c076524a3c9d75c4e578b973e30ae6174",
    "identity593.py": "6e0320ab13f11ca0d649f10887f2ce18b3a2b7eb734e6d7ca1cab19afeb9be7f",
    "store593.py": "2c2dc94eb7a70e757519a4b55419e07976a8d6f6b206ef0a0871e9e616a6cfa5",
    "reconcile.py": "ae5f5751407b0015238d5148446497db935f4aab7402d7dee5a5c828d0b9544c",
    "current.json": "69abeb4fad837fbf214fbd28db84eb92ceb90022281ce764884b7a5d8e70c51c",
    "diff.json": "9faced0489a2880ff847016e483e0c169b7f9eefa1d6695d6ccc89e254dd8a38",
    "out/filings.json.gz": "22b9dbd0aa438d36879dfda3cb1779c01b812ca5a9ab301dc427cce336f9438e",
    "scope99.json": "f91eca9c6dda1370e275335c6d16e0039adadbe5e5e450aa007871fb28f2c18c",
    "scope95.json": "a8e8b42fec537b57811c2a8c232ff19517f58b41dfafc0d66dc0ae9daf351b8a",
    "projection.jsonl": "07d6d19650d88fe9fbb9f58980710629151c939b9375e3ba60cfaa4eb8713f98",
    "transition.json": "8a5e0f38280c76cb46bce7d3ba78a577a4026c305f1e18dceeec6d67b1657f27",
}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)+"\n").encode()


def read(root, name):
    raw = (root/name).read_bytes()
    check(sha(raw) == PINS[name], name)
    return raw


def methods(root):
    # Run only pinned pure functions. Do not import a database builder or audit.
    env = dict(re=re, Decimal=Decimal, defaultdict=defaultdict)
    for path, names in [("identity593.py", {"cik_id", "cusip_valid"}),
                        ("store593.py", {"position_rows", "revision_kind", "decimal_value"}),
                        ("reconcile.py", {"resolve"})]:
        body = [n for n in ast.parse(read(root, path)).body
                if isinstance(n, ast.FunctionDef) and n.name in names]
        check(len(body) == len(names), "function drift")
        exec(compile(ast.Module(body=body, type_ignores=[]), path, "exec"), env)
    return env


def published(path, audit):
    with path.open("rb") as stream:
        check(hashlib.file_digest(stream, "sha256").hexdigest() == audit["review_sha256"] == SQL, "SQL")
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
        gen, = db.execute("SELECT * FROM generation")
        check(gen[:3] == ("firm", audit["tag"], PERIOD), "generation")
        # filing_revision was populated from market keys BEFORE stage exclusions.
        old = {a: (kind, state) for a, kind, state in db.execute(
            "SELECT accession,revision,disposition FROM filing_revision ORDER BY accession")}
        check(len(old) == 8773, "market denominator")
        return old


def denominators(audit, old, market, added):
    check(set(market) - set(old) == set(added) and set(old) <= set(market), "market transition")
    states = audit["revision_status"]
    amendments = audit["amendment_filings"]
    expected = Counter(add=amendments["add_effective"], replace=amendments["replace_effective"])
    expected["original"] = states["effective"] - sum(expected.values())
    # Manager-role suppression overwrites status. Only count these when the
    # entire residual is forced effective by independent audit arithmetic.
    known = Counter(k for k, d in old.values() if d == "effective")
    masked = Counter(k for k, d in old.values() if d == "manager_role")
    omitted = audit["effective_accessions_without_published_positions"]
    check(sum(known.values()) + sum(masked.values()) + omitted == states["effective"], "role gap")
    missing = {k: expected[k] - known[k] - masked[k] for k in expected}
    check(missing == {"original": 148, "add": 1, "replace": 2}, "revision gap")
    return dict(status=states, market_effective=known+masked, manager_role=masked,
                old_absent=missing, old_published=len(old), current_published=len(market),
                current_absent_if_same_states={**missing, "original": missing["original"]-len(added)})


def add_doc(doc, chains, env):
    check(doc["form"] in ("13F-HR", "13F-HR/A"), "not firm")
    if doc["report_date"] != PERIOD:
        return
    reporter = env["cik_id"](doc["manager_cik"])
    check(reporter, "manager")
    stamp = datetime.fromisoformat(doc["accepted_at"]) if doc.get("accepted_at") else None
    chains[reporter].append((doc["accession"], date.fromisoformat(doc["filing_date"]).isoformat(),
                             stamp.timestamp() if stamp and stamp.tzinfo else None, env["revision_kind"](doc)))


def resolve(chains, env):
    return {a: state for events in chains.values() for a, state in env["resolve"](events).items()}


def git_object(kind, raw):
    return hashlib.sha1(kind+b" "+str(len(raw)).encode()+b"\0"+raw).digest()


def tree_id(entries):
    raw = b"".join(b"100644 "+name.encode()+b"\0"+entries[name] for name in sorted(entries))
    return git_object(b"tree", raw).hex()


def complete(directory, env, audit, old, added, pins, changes):
    # Optional zero-network closure against the existing checkout. Never
    # infer effective status from a partial catalogue, zero rows, or ZIP alone.
    entries = {}
    chains = defaultdict(list)
    files = sorted(directory.iterdir())
    check(len(files) == audit["archive_files"], "incomplete archive")
    for path in files:
        check(not path.is_symlink() and path.is_file() and path.name.endswith(".json.gz"), "path")
        raw = path.read_bytes()
        entries[path.name] = git_object(b"blob", raw)
        if path.name in pins:
            check(sha(raw) == pins[path.name], "sample conflict")
        doc = json.loads(gzip.decompress(raw))
        check(doc["accession"]+".json.gz" == path.name, "accession")
        add_doc(doc, chains, env)
    check(tree_id(entries) == OLD_TREE and pins.keys() <= entries.keys(), "archive tree")
    check(not entries.keys() & changes.keys(), "changed rather than added")
    entries.update({k: bytes.fromhex(v) for k, v in changes.items()})
    check(tree_id(entries) == NEW_TREE, "successor tree")
    states = resolve(chains, env)
    check(old.keys() <= states.keys() and Counter(states.values()) == audit["revision_status"], "states")
    omitted = {}
    for reporter, events in chains.items():
        for a, day, stamp, kind in events:
            if a in old:
                check(old[a][0] == kind and states[a] == (
                    "effective" if old[a][1] == "manager_role" else old[a][1]), "published state")
            elif states[a] == "effective":
                omitted[a] = dict(reporter=reporter, filed=day, revision=kind,
                                  published_later=a in added, approved=False)
    check(len(omitted) == 151 and set(added) <= omitted.keys(), "full gap")
    return omitted


def classify(row, doc):
    _, _, sid, _, _, qty, unit, option, usd = row
    if not sid:
        return "unresolved_security_identifier"
    if unit != "SH" or option is not None:
        return "ineligible_instrument"
    if qty is None or qty <= 0 or usd is None or usd < 0:
        return "ineligible_quantity_or_value"
    if not (doc.get("manager_name") or "").strip() or not re.fullmatch(
            r"https://www\.sec\.gov/Archives/edgar/data/[0-9]+/[A-Za-z0-9._/-]+", doc["source"]):
        return "unverified_provenance"
    return "eligible_before_revision_and_overlap"


def check_original(rows, clocks, reporter, doc):
    by_id = {x["row"][7]: x for x in clocks}
    check(len(rows) == len(by_id) == len(clocks) and
          set(by_id) == {r[1] for r in rows}, "source ordinals")
    for r in rows:
        x = by_id[r[1]]
        v = x["row"]
        check((r[2], r[3], reporter, r[4], r[5], r[8], r[0], doc["filing_date"], doc["source"], PERIOD) ==
              (v[0], v[1], v[2], x["share_class"], Decimal(v[4]), Decimal(v[5]), v[6], v[8], v[9], v[10])
              and v[11] == "original" and v[12] == v[8] and v[13] is None
              and datetime.fromisoformat(v[14]).tzinfo and re.fullmatch("[a-f0-9]{64}", v[15])
              and x["effective_date"] is None and x["trade_date"] is None, "clock identity")


def build(root, directory=None):
    env = methods(root)
    def obj(name):
        return json.loads(read(root, name))

    audit, manifest = obj("audit.json"), obj("current.json")
    old = published(root/"review.sqlite", audit)
    review = json.loads(gzip.decompress(read(root, "out/filings.json.gz")))
    denied = obj("scope99.json")
    check(not review.keys() & denied.keys(), "overlap")
    market = {**review, **denied}
    tx = obj("transition.json")
    check(tx["current"]["tuple"][3] == manifest["assets"]["ownership-firm.parquet"]["sha256"],
          "parquet")
    additions = defaultdict(list)
    for x in tx["review"]:
        additions[x["row"][6]].append(x)
    check(len(additions) == 2 and len(market) == manifest["published"]["firm"]["filing_count"], "keys")
    counts = denominators(audit, old, market, additions)
    diff = obj("diff.json")
    changes = {name: blob for name, status, blob in diff if status == "added"}
    check(len(changes) == len(diff) == 133 and sum(counts["status"].values()) ==
          manifest["period_selected"]["firm"] == 9059 and manifest["quarantined_files"] == 0, "tree delta")
    source = obj("scope95.json")
    overlap = {(r["accession"], r["source_row"]): r for r in
               map(json.loads, read(root, "projection.jsonl").splitlines())}
    check(len(overlap) == 15953, "overlap denominator")
    pins = obj("pins.json")
    docs, chains, digests = {}, defaultdict(list), {}
    for f, pin in pins.items():
        path = Path(f)
        raw = (root/path).read_bytes()
        check(sha(raw) == pin and path.name not in changes, "normalized digest")
        digests[path.name] = pin
        doc = json.loads(gzip.decompress(raw))
        a = doc["accession"]
        check(a+".json.gz" == path.name and a not in docs, "duplicate")
        if a in source:
            check(pin == source[a]["normalized_sha256"], "Scope95 source")
        docs[a] = doc
        add_doc(doc, chains, env)
    check(source.keys() <= docs.keys() and len(docs) == 277, "source coverage")
    states = resolve(chains, env)
    full = complete(directory, env, audit, old, additions, digests, changes) if directory else None
    ledger, statuses, totals, held = {}, Counter(), Counter(), {}
    for a, doc in docs.items():
        reporter = env["cik_id"](doc["manager_cik"])
        kind = env["revision_kind"](doc)
        rows = list(env["position_rows"](doc, "firm"))
        reasons, detail = Counter(), []
        for r in rows:
            why = classify(r, doc)
            if a in source:
                rec = overlap[a, r[1]]
                check(rec["reporter"] == reporter and rec["revision"] == kind, "pair")
                why = rec["disposition"]
            reasons[why] += 1
            if a in states and a not in market:
                detail.append([r[1], r[2], r[4], why])
        if a not in states:
            status = "outside_period"
        elif a in old:
            status = "previously_published"
        elif a in additions:
            status = "new_market_original"
            clocks = additions[a]
            check(len(rows) == len(clocks) == review[a]["rows"] and kind == "original", "count")
            check_original(rows, clocks, reporter, doc)
        elif states[a] != "effective":
            status = "scoped_"+states[a]
        elif a in source:
            status = "overlap_chain_hold"
            check(not source[a]["old_sql_rows"] and not source[a]["review_rows"], "pair leak")
        elif not reasons["eligible_before_revision_and_overlap"]:
            status = "no_eligible_line"
        else:
            status = "unresolved_chain"
        statuses[status] += 1
        totals[status] += len(rows)
        if a in states and a not in market:
            held[a] = detail
        ledger[a] = dict(reporter=reporter, form=doc["form"], revision=kind, portfolio=doc["report_date"],
                         filed=doc["filing_date"], source=doc["source"], normalized=digests[a+".json.gz"],
                         scoped_state=states.get(a), old=old.get(a), current_market=a in market,
                         status=status, rows=len(rows), reasons=reasons, approved=False,
                         in_full_gap=None if full is None else a in full,
                         sec_accepted_at=doc.get("accepted_at"), effective_date=None, trade_date=None)
    return dict(version=105, domain="firm", main=MAIN, audit_ref=AUDIT, old_tree=OLD_TREE,
                current_tree=NEW_TREE, inputs=PINS, sql=SQL, generation=tx["current"]["tuple"],
                counts=counts, statuses=statuses, rows=totals, ledger=ledger, full_gap=full,
                held_columns=["source_row", "security_id", "reported_class", "line_screen"],
                held=held, clocked=additions, approved=False, admitted=0,
                scope="scoped states only until full tree replay" if full is None else "full audit replay")


if __name__ == "__main__":
    start = time.perf_counter()
    result = build(Path(sys.argv[1]), Path(sys.argv[3]) if len(sys.argv) == 4 else None)
    data = encode(result)
    with Path(sys.argv[2]).open("xb") as out:
        out.write(data)
    print(result["statuses"], result["rows"], sha(data), len(data), round(time.perf_counter()-start, 4))
