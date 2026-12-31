"""Materialize detached, filtered #84 review inputs. No transport or admission."""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys

import prepare_us_fundamental_periodbind_scope94 as periods
from prepare_us_fundamental_pilotbind_scope87 import check, encode, sha

guard = periods.guard
restricted = guard.restricted
digest = periods.digest
PARENT = "43741fbcc2a4bf879b129d3931acac595f4ff61c"
PERIODS = "427db6a92286521cf15c8ee99b3e9d615daec0b64a669a7dabba1efc8fb94f13"
VERSION = "cs227-vetoview-95.1"


def source_ids(cell,history,facts,pins):
    check(cell[4] and all(type(j) is int and 0<=j<len(history["sources"]) for j in cell[4]),
          "invalid compact reference")
    observed = [history["sources"][j] for j in cell[4]]
    expected = [restricted.prior.cells.compact(facts[pin]) for pin in pins]
    check(encode(observed)==encode(expected),"remapped source mismatch")


def apply(v,c,f,native,aliases,history,veto,facts,validate,denied):
    check(set(v)=={"summary","normalized","multiples","statement_history"} and
          all(x is None for k in ("summary","multiples") for x in v[k]["multiples"].values()),
          "unexpected view or market fallback")
    h = v["statement_history"]
    proof = []
    before = restricted.coverage(v)
    for end,name,path in guard.paths(v):
        key = [c,f,end,name]
        control = native.pop(encode([key,path]))
        parent = restricted.locate(v,path[:-1])
        item = parent[path[-1]]
        hist = path[0]=="statement_history"
        record = history[tuple(key)]
        check(digest(item)==control["restricted"],"input path")
        if hist:
            check(record["path"]==path and record["control"]==digest(control),"history identity")
            reason = record["reason"]
            status = record["disposition"]
            conflict = veto.pop(digest(record),None)
            if conflict:
                check(conflict["key"]==key and conflict["path"]==path and
                      conflict["reason"]==periods.CONFLICT,"veto key")
                reason,status = periods.CONFLICT,"deny_vintage"
        else:
            alias = aliases.pop(encode([key,path]))
            check(alias["history_id"]==digest(record) and alias["control"]==digest(control)
                  and alias["item_id"]==digest(item),"alias identity")
            reason,status = alias["reason"],alias["disposition"]
        pins = []
        if status=="statement_only":
            check(item is not None and not reason,"silent absence")
            pins = record["source_ids"]
            refs = pins+([record["corroboration"]] if record["corroboration"] else [])
            check(not denied.intersection(refs),"blocked dependency")
            validate(key,path,record if hist else item,record,[facts[i] for i in refs],
                     "statement_history" if hist else "statement")
            if hist:
                source_ids(item,h,facts,pins)
        else:
            check(reason and status in ("deny_vintage","deny_absent","deny_held") and
                  (item is not None)==(status=="deny_vintage"),"denial mismatch")
            parent[path[-1]] = None
            if path[0]=="normalized":
                parent["status"] = "unavailable"
        proof.append(dict(key=key,path=path,status=status,reason=reason,source_ids=pins,
                          corroboration=record["corroboration"] if pins else None,
                          prior_id=digest(control),fallback=False))
    counts = restricted.remap(h)
    used = set()
    for x in proof:
        item = restricted.locate(v,x["path"])
        check((item is not None)==(x["status"]=="statement_only"),"value survived veto")
        if item is not None and x["path"][0]=="statement_history":
            source_ids(item,h,facts,x["source_ids"])
            used.update(item[4])
        x["output_id"] = digest(item)
    check(used==set(range(len(h["sources"]))),"orphan compact source")
    after = restricted.coverage(v)
    v["normalized"]["coverage"]["available"] = after
    v["summary"]["statement_coverage"] = dict(v["normalized"]["coverage"])
    counts.update(before=before,available=after,paths=len(proof),cik=c,frequency=f,
                  end=v["normalized"]["period_end"],history_end=h["periods"][0])
    return proof,counts


def build(restricted_dir,guards,models,history_dir,period_dir):
    meta,p = guard.pinned(period_dir,PERIODS)
    _,hist = guard.pinned(history_dir,periods.HISTORY)
    _,g = guard.pinned(guards,periods.prior.model.GUARD)
    _,raw = guard.pinned(restricted_dir,guard.PRIOR)
    _,m = guard.pinned(models,periods.prior.MODELS)
    validate = periods.bind(period_dir,PERIODS,meta["generation"],meta["projection"],history_dir)
    metric,_ = guard.bind(guards,periods.prior.model.GUARD,meta["generation"],meta["projection"],restricted_dir)
    facts = hist["facts.json"]
    blocked = {pin for pin,b in p["bridges.json"].items() if not b["same_amount"]}
    blocked.update(b["original_id"] for b in p["bridges.json"].values() if not b["same_amount"])
    veto = {x["history_id"]:x for x in p["history_veto.json"]}
    native = {encode([x["key"],x["path"]]):x for x in g["native.json"]}
    aliases = {encode([x["key"],x["path"]]):x for x in p["periods.json"]}
    files,proof,views = {},[],[]
    for c in sorted(periods.prior.model.PINS):
        history = {tuple(x["key"]):x for x in hist[c+".json"]}
        doc = deepcopy(raw[c+".json"])
        doc["version"] = VERSION
        for f,v in sorted(doc["views"].items()):
            rows,counts = apply(v,c,f,native,aliases,history,veto,facts,validate,blocked)
            proof.extend(rows)
            views.append(counts)
        files[c+".json"] = encode(doc)
    check(not native and not aliases and not veto and len(proof)==4004,"path coverage")
    # Keep controls in Scope91 ordinal order, so native_paths cannot silently retarget.
    keyed = {x["prior_id"]:x for x in proof}
    ordered = [keyed.pop(digest(x)) for x in g["native.json"]]
    check(not keyed,"unknown path")
    files["paths.json"] = encode(ordered)
    # No history source table for a vetoed cell. Keep only surviving evidence.
    kept = {pin for x in proof for pin in x["source_ids"]}
    kept.update(x["corroboration"] for x in proof if x["corroboration"])
    check(all(digest(facts[pin])==pin for pin in kept),"source hash")
    check(not kept.intersection(blocked),"source conflict")
    files["sources.json"] = encode({pin:facts[pin] for pin in sorted(kept)})
    controls = guard.metric_controls(raw,g["native.json"],g["links.json"])
    check(encode(controls)==encode(g["controls.json"]),"metric policy")
    for x in controls:
        if x["disposition"]=="metric_only":
            metric(x["key"],raw["metrics.json"][x["slot"]],"metrics")
        else:
            check(raw["exclusions.json"][x["slot"]]["value"] is None,"metric fallback")
    check(not blocked.intersection(y["fact_sha256"] for rows in g["links.json"].values() for y in rows)
          and g["forward_holds.json"]==m["forward_holds.json"],"other layer conflict")
    for pack,names in ((raw,("metrics","operands","exclusions")),
                       (g,("controls","links","market_holds","forward_holds")),
                       (m,("legacy_denials",))):
        for k in names:
            files[k+".json"] = encode(pack[k+".json"])
    summary = {k:Counter(x["status"] for x in proof if x["path"][0]==k)
               for k in ("statement_history","normalized","summary")}
    files["receipt.json"] = encode(dict(version=VERSION,parent=PARENT,periods=PERIODS,
        guard=periods.prior.model.GUARD,history=periods.HISTORY,restricted=guard.PRIOR,
        models=periods.prior.MODELS,generation=meta["generation"],projection=meta["projection"],
        cutoff=meta["cutoff"],projection_as_of=meta["projection_as_of"],views=views,
        statements=summary,sources=len(kept),metrics=Counter(x["disposition"] for x in controls),
        forward_denied=len(g["forward_holds.json"]),
        market_denied=sum(len(x["denied_keys"]) for x in g["market_holds.json"]),
        approved=False,admitted=0,files={k:sha(b) for k,b in files.items()}))
    return files


def bind(folder,pin,generation,projection):
    """Check exact detached review objects under a separately authenticated pin."""
    meta,pack = guard.pinned(folder,pin)
    check(meta["version"]==VERSION and meta["periods"]==PERIODS and meta["approved"] is False
          and meta["generation"]==generation and generation["sha256"]==periods.pilot.DB
          and meta["projection"]==projection==restricted.prior.cells.PROJECTION,"generation")
    paths = {encode([x["key"],x["path"]]):x for x in pack["paths.json"]}
    controls = {encode(x["key"]):x for x in pack["controls.json"]}
    check(len(paths)==4004 and len(controls)==608,"denominator")

    def statement(c,f,view):
        check(c in periods.prior.model.PINS and f in ("annual","quarterly") and
              encode(view)==encode(pack[c+".json"]["views"][f]),"unfiltered or altered view")
        def validate(key,path,item):
            x = paths.get(encode([key,path]))
            check(key[:2]==[c,f] and x and x["status"]=="statement_only" and
                  digest(item)==x["output_id"],"denied statement")
        return validate

    def metric(key,row):
        guard.verify_input(controls.get(encode(key)),key,row,"metrics")
    return statement,metric


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    for name in ("restricted","guard","models","history","periods"):
        parser.add_argument("--"+name,type=Path,required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out",type=Path)
    group.add_argument("--verify",type=Path)
    args = parser.parse_args()
    files = build(args.restricted,args.guard,args.models,args.history,args.periods)
    if args.out:
        args.out.mkdir(mode=0o700)
        for name,b in files.items():
            with (args.out/name).open("xb") as stream:
                stream.write(b)
    restricted.prior.six.verify(args.out or args.verify,files)
    sys.stdout.buffer.write(files["receipt.json"])
