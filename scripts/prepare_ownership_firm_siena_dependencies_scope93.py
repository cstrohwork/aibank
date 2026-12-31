"""Bounded private firm dependency evidence. Never authorize a route or write SQL."""
from collections import Counter
import csv
import gzip
import io
import json
import re
from pathlib import Path
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_ownership_firm_portable_source_scope92 as g

check, pinned, line, digest = g.check, g.pinned, g.line, g.digest
SOURCE = "752da0af9ec7dc22a7584465aea0280c5366f70a008e4b1dd705d17348005ace"
LEAD = "82740efc885d08baade93e873d15a95b831c020f47cc7269ecdd1193b65dd988"
PROPOSAL = "c48aa22b6315f5450aaaa1e36e823f4c6bd8f39bb2df72b840fec960f0c9c171"
REPORTER = "cik:0001694886"
FILING = "0001694886-26-000008"


def proposal(folder, lead):
    pinned(Path(g.__file__), SOURCE)
    with ZipFile(io.BytesIO(pinned(lead, LEAD))) as z:
        proof = json.loads(z.read("scope92-result.json"))
    meta = json.loads(pinned(folder/"receipt.json", g.RECEIPT))
    check(meta["archive"] == g.LATEST and proof["phase"] == meta["base"] == g.BASE
          and proof["inverse"] == g.INVERSE and proof["pre_change_approved_routes"] == 0,
          "lead phase")
    routes = json.loads(pinned(folder/"routes.json", meta["files"]["routes.json"]))
    candidate = {k:v["candidate"]["rows"] for k,v in routes.items() if v["candidate"]}
    check(digest(line(candidate)) == proof["proposal_sha256"] == PROPOSAL, "clock proposal")
    rows = candidate[REPORTER]
    index = {r[0]:r for r in rows}
    check(len(index) == len(rows) == proof["positions"] == 101 and len(candidate) == 35
          and all(candidate[k] == [index[k]] for k in candidate if k != REPORTER), "reciprocal")
    check(all(r[2] == REPORTER and r[6] == FILING and r[11:] ==
              [None,proof["first_public_filed_on"],None,proof["sec_accepted_at"],proof["raw_sha256"]]
              for r in rows), "disclosure")
    return candidate, index


def exclusions(base, t, ordinal, header, keys):
    """Intersect all three negative feeds by exact accession and ordinal."""
    raw = pinned(ordinal/"excluded.json.gz", header["files"]["excluded.json.gz"])
    held = {(a,n):reason for a,n,reason in json.loads(gzip.decompress(raw))}
    check(len(held) == header["excluded"], "negative count")
    matches = []
    def take(k,a,n):
        reason = held.pop((a,n))
        if k in keys:
            matches.append([k,a,n,reason])
    data = gzip.decompress(pinned(base/"input/firm-checkpoint-variance.tsv.gz",g.old.VARIANCE))
    for v in csv.DictReader(data.decode().splitlines(), delimiter="\t"):
        take(v["market_security"], v["accession"], int(v["source_row"]))
    for path, pin in ((base/"input/prior.jsonl",g.old.PRIOR),(base/"hold.jsonl",t["hold_sha256"])):
        for v in map(json.loads,pinned(path,pin).splitlines()):
            take(v[0],v[6],v[7])
    check(not held, "negative coverage")
    return sorted(matches)


def positions(root, t, keys):
    parts = {k:[[],[],[]] for k in keys}
    for i, spec in enumerate(t["parts"]):
        for chunk in spec["chunks"]:
            data = gzip.decompress(pinned(root/chunk["file"],chunk["sha256_gz"]))
            check(digest(data) == chunk["sha256_plain"], "range bytes")
            for raw in io.BytesIO(data):
                r = json.loads(raw.decode())
                if r[0] in parts:
                    parts[r[0]][i].append(r)
                if r[2] == REPORTER:
                    parts[REPORTER][i].append(r)
    return parts


def build(root, portable, lead, out):
    candidate, index = proposal(root/"scope92/rebased", lead)
    base, ordinal = root/"Scope68", root/"scope87/out"
    pinned(root/"scope92/current.gz", g.LATEST)
    m = json.loads(pinned(ordinal/"receipt.json",g.old.ORDINAL))
    f = json.loads(gzip.decompress(pinned(ordinal/"filings.json.gz",m["files"]["filings.json.gz"])))
    t = json.loads(pinned(base/"transport/receipt.json",m["transport"]))
    gates, order = g.phase(root/"scope91/out",portable,m)
    deny = exclusions(base,t,ordinal,m,index)
    excluded = {(a,n) for k,a,n,reason in deny}
    counts = Counter(k for k,a,n,reason in deny)
    blocks = positions(base/"transport",t,[REPORTER,*index])
    status, revisions, seen, ledger, links = Counter(), Counter(), set(), {}, []
    for k, parts in sorted(blocks.items()):
        reporter = k == REPORTER
        for part in parts:
            part.sort(key=lambda r:(r[0 if reporter else 2],r[6],r[7]))
        rows = sorted((r for p in parts for r in p),key=lambda r:(r[0 if reporter else 2],r[6],r[7]))
        o = order[k]
        check(g.old.seal([r[:11] for r in rows]) == o["whole"] and
              [g.old.seal([r[:11] for r in p]) for p in parts] == o["parts"], "ordered range")
        check(o["status"] in ("hold","unassessed"), "existing grant")
        shared = k not in candidate
        check(reporter or shared == (len(rows)>1), "singleton scope")
        if shared:
            check(not counts[k] or o["status"] == "hold", "missing exclusion hold")
            status[o["status"]] += 1
        else:
            check(o["status"] == "unassessed" and not counts[k], "review veto")
        touched = []
        rank = {(r[6],r[7]):j for j,r in enumerate(rows)}
        for i,part in enumerate(parts):
            for j,r in enumerate(part):
                a,n = r[6:8]
                src = f[a]
                check((a,n) not in excluded and (src["part"],src["reporter"],src["revision"],
                      src["day"],src["source"]) == (i,r[2],r[11],r[8],r[9]), "filing")
                if not reporter:
                    check((a,n) not in seen, "duplicate position")
                    seen.add((a,n))
                    revisions[r[11]] += 1
                    links.append([k,i,j,r[2],a,n,r[11],src["raw_sha256"],digest(line(r[:11]))])
                if a == FILING:
                    check(r[:11] == index[r[0]][:11] and r[12:] == [None]*4, "focus")
                    touched.append([i,j,rank[a,n],n,r[0]])
        check(len(touched) == (101 if reporter else 1), "focus count")
        ledger[k] = dict(status=o["status"],shared=shared,policy=o["policy_sha256"],
                         parts=o["parts"],whole=o["whole"],targets=touched,
                         excluded=counts[k],admitted=False)
    check(len(seen) == len(links) and sum(status.values()) == 67, "denominator")
    out.mkdir(mode=0o700)
    files = {}
    for name,content in (("routes",ledger),("positions",links),("excluded",deny),("clocks",index)):
        raw = line(content)
        (out/(name+".json")).write_bytes(raw)
        files[name+".json"] = digest(raw)
    result = dict(schema="firm-siena-93.1",domain="firm",base=g.BASE,archive=g.LATEST,
                  source=g.RECEIPT,lead=LEAD,ordinal=g.old.ORDINAL,transport=m["transport"],
                  proposal=PROPOSAL,shared=status,excluded=len(deny),positions=len(links),
                  non_target=len(links)-len(index),revisions=revisions,review=len(index),
                  routes=len(ledger),admitted=0,host_reads=0,files=files)
    (out/"receipt.json").write_bytes(line(result))
    return result


RECEIPT = "f601daddad0ba0d6f9930474213c400cf9b6eb8cb2819657429bb6cbc24964b2"


def compare(folder, expected_proposal, before, proposed, inverse):
    """Compare independent diagnostics, not live eligibility. Caller authenticates
    all assets per phase. Shared denials are invariant, even for reciprocal rows.
    Each observation is (manifest digest, identity -> (policy digest, three parts)).
    The proposed manifest is externally pinned by the reviewer, never by this tool.
    """
    prior, initial = before
    next_pin, after = proposed
    restored, rollback = inverse
    check(prior == restored == g.BASE and type(next_pin) is str and
          next_pin == expected_proposal and re.fullmatch("[a-f0-9]{64}", next_pin) and next_pin not in (prior,g.INVERSE), "phase")
    receipt = json.loads(pinned(folder/"receipt.json",RECEIPT))
    def read(name):
        return json.loads(pinned(folder/name, receipt["files"][name]))
    routes, clocks = read("routes.json"), read("clocks.json")
    check(initial.keys() == after.keys() == rollback.keys() == routes.keys(), "route scope")
    for k,v in routes.items():
        policy, parts = initial[k]
        target_policy, target = after[k]
        check(policy == v["policy"] and (not v["shared"] or target_policy == policy), "shared policy")
        check(line(initial[k]) == line(rollback[k]), "inverse")
        check(len(parts) == len(target) == 3, "ranges")
        touch = {(i,j):sid for i,j,rank,n,sid in v["targets"]}
        for i,rows in enumerate(parts):
            check(len(target[i]) == len(rows) and
                  g.old.seal([r[:11] for r in rows]) == v["parts"][i], "order")
            for j,r in enumerate(rows):
                check(len(r) == 16 and r[11] is None, "layout")
                sid = touch.get((i,j))
                if sid:
                    check(list(r[11:]) == [None]*5 and r[0] == sid and r[6] == FILING, "baseline")
                check(line(target[i][j]) == line(clocks[sid] if sid else r), "collateral drift")
    return None


if __name__ == "__main__":
    print(build(*map(Path,sys.argv[1:])))
