"""Bind US pilot summary/normalized paths to their own filed periods and historical slots.

Strictly offline. A matching comparative amount does not prove the presentation basis
is identical. Differing amounts veto both aliases and all dependent history cells.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import prepare_us_fundamental_cellproof_scope93 as prior
from prepare_us_fundamental_pilotbind_scope87 import check, encode, sha

guard = prior.guard
pilot = prior.pilot
PARENT = "5793f11691d083cfa8cd789b75866a291137b971"
HISTORY = "e297b0e57f6b6df7bc1d183da89b0f302b06d68e5e3c90d61d76e006977b274b"
CONFLICT = "filed_and_comparative_amounts_differ"


def digest(item):
    return sha(encode(item))


def anchor(db,doc,view,c,f,pointers,cutoff):
    end = view["normalized"]["period_end"]
    axis = view["statement_history"]["periods"]
    check(view["summary"]["period_end"]==end and axis.count(end)==1,"period alignment")
    tables = {}
    stamps = set()
    for i in range(3):
        pointer = pointers.pop((c,f,i))
        table = guard.restricted.locate(doc,pointer["path"])
        statement = table["statement"]
        check(pointer["path"]==["views",f,"filed",i] and table["cik"]==c and
              table["period_type"]==f and table["period_end"]==end and
              table["form"]=={"annual":"10-K","quarterly":"10-Q"}[f] and
              end<=table["filed"]<=cutoff and pointer["sha256"]==digest(table) and
              all(table[k]==pointer[k] for k in
                  ("statement","accession","form","filed","source_url","period_end","cik")),
              "filed pointer")
        matches = list(db.execute("SELECT * FROM filed_statement WHERE cik=? AND period_type=? "
            "AND statement=? AND accession=?",(c,f,statement,table["accession"])))
        check(len(matches)==1 and encode(dict(matches[0]))==encode(
              {k:v for k,v in table.items() if k!="rows"}) and
              encode(json.loads(table["rows_json"]))==encode(table["rows"]),"filed SQL")
        tables[statement] = pointer
        stamps.add((table["accession"],table["filed"],table["form"]))
    check(set(tables)=={"balance_sheet","cash_flow","income_statement"} and
          len(doc["views"][f]["filed"])==3 and len(stamps)==1,"filed basis")
    accession,filed,form = stamps.pop()
    return dict(cik=c,frequency=f,end=end,slot=axis.index(end),accession=accession,
                filed=filed,form=form,tables=tables)


def bridge(db,a,r):
    check(a["frequency"]=="annual" and r["form"]=="10-Q" and not r["start_date"] and
          r["end_date"]==a["end"] and r["cik"]==a["cik"] and r["filed"]>a["filed"],
          "unsupported comparative")
    matches = list(db.execute("SELECT * FROM fact WHERE cik=? AND accession=? AND filed=? AND "
        "form=? AND metric=? AND start_date=? AND end_date=? AND unit=? AND tag=? AND taxonomy=?",
        (a["cik"],a["accession"],a["filed"],a["form"],r["metric"],r["start_date"],
         r["end_date"],r["unit"],r["tag"],r["taxonomy"])))
    check(len(matches)==1,"ambiguous or missing original")
    original = dict(matches[0])
    return dict(original=original,original_id=digest(original),comparative=r,
                same_amount=original["value"]==r["value"],anchor=digest(a))


def classify(db,a,refs,method,bridges):
    different = []
    for r in refs:
        if r["accession"]==a["accession"]:
            check(r["filed"]==a["filed"] and r["form"]==a["form"] and
                  r["end_date"]==a["end"],"filing stamp")
        else:
            different.append(r)
    if not different:
        return "same_accession"
    if a["frequency"]=="quarterly":
        check(method in ("cumulative_difference","derived: "+prior.FORMULAS["free_cash_flow"])
              and len(refs) in (2,4) and different==refs[1::2] and
              all(r["filed"]<a["filed"] and r["end_date"]<a["end"] for r in different),
              "cumulative basis")
        return "cumulative_pair"
    for r in different:
        pin = digest(r)
        if pin not in bridges:
            bridges[pin] = bridge(db,a,r)
        check(bridges[pin]["anchor"]==digest(a),"changed basis")
    return "comparative_instant"


def reconcile(db,x,a,item,h,hist,validate,validate_history,bridges):
    key,path = x["key"],x["path"]
    check(key[:3]==[a["cik"],a["frequency"],a["end"]] and h["key"]==key and
          h["path"][-1]==a["slot"] and x["restricted"]==digest(item),"period or path")
    row = dict(key=key,path=path,anchor=digest(a),history_path=h["path"],history_id=digest(h),
               control=digest(x),item_id=digest(item),disposition=x["disposition"],
               reason=x["reason"],source_ids=[],value=None,unit=None,basis=None,
               allow_fallback=False)
    if item is None:
        check(x["disposition"] in ("deny_absent","deny_held"),"missing status")
        if h["value"] is not None:
            check(path[:2]==["summary","facts"] and h["method"]=="cumulative_difference"
                  and x["disposition"]=="deny_absent","unexpected missing alias")
            row["reason"] = "difference_is_not_direct_fact"
        else:
            row["reason"] = x["reason"] or "no_observation"
        return row
    validate(key,path,item,"statement")
    refs = item.get("inputs",[item])
    pins = [digest(r) for r in refs]
    check(pins==h["source_ids"] and item["value"]==h["value"] and item["unit"]==h["unit"]
          and item.get("end_date",item.get("period_end"))==a["end"] and
          item["start_date"]==h["start"],"history mismatch")
    extra = [hist["facts.json"][h["corroboration"]]] if h["corroboration"] else []
    validate_history(key,h["path"],h,refs+extra,"statement_history")
    basis = classify(db,a,refs,h["method"],bridges)
    row.update(basis=basis,source_ids=pins,unit=item["unit"],value=item["value"])
    return row


def build(selector,manifest,projection,guards,restricted,history):
    meta,hist = guard.pinned(history,HISTORY)
    _,pack = guard.pinned(guards,prior.model.GUARD)
    _,views = guard.pinned(restricted,guard.PRIOR)
    docs,index = guard.restricted.prior.cells.projection(projection,manifest)
    pointers = {(x["cik"],x["path"][1],x["path"][-1]):x for x in views["filed_pointers.json"]}
    check(len(pointers)==len(views["filed_pointers.json"])==24,"pointers")
    cells = {tuple(h["key"]):h for c in sorted(prior.model.PINS) for h in hist[c+".json"]}
    anchors,bridges,rows = {},{},[]
    with pilot.gate.sealed(pilot.gate.load(selector),manifest,pilot.MANIFEST) as (db,generation):
        check(index["generation"]["sha256"]==generation["sha256"] and
              index["as_of"]==meta["projection_as_of"],"projection")
        _,validate = guard.bind(guards,prior.model.GUARD,generation,meta["projection"],restricted)
        validate_history = prior.bind(history,HISTORY,generation,meta["projection"])
        for c in sorted(prior.model.PINS):
            for f,v in sorted(views[c+".json"]["views"].items()):
                anchors[c,f] = anchor(db,docs[c],v,c,f,pointers,meta["cutoff"])
        check(len(anchors)==8 and not pointers,"scope")
        for x in pack["native.json"]:
            if x["path"][0]=="statement_history":
                continue
            c,f,_,_ = x["key"]
            item = guard.restricted.locate(views[c+".json"]["views"][f],x["path"])
            rows.append(reconcile(db,x,anchors[c,f],item,cells[tuple(x["key"])],hist,
                                  validate,validate_history,bridges))
        # A historical balance may have no normalized or summary counterpart.
        aliases = len(bridges)
        for h in cells.values():
            c,f,end,_ = h["key"]
            a = anchors[c,f]
            if f!="annual" or end!=a["end"]:
                continue
            for pin in h["source_ids"]:
                r = hist["facts.json"][pin]
                if r["accession"]!=a["accession"] and pin not in bridges:
                    check(digest(r)==pin,"fact digest")
                    bridges[pin] = bridge(db,a,r)
    check(len(rows)==644 and len(cells)==3360,"coverage")
    conflicts = {pin for pin,b in bridges.items() if not b["same_amount"]}
    conflicts.update(b["original_id"] for b in bridges.values() if not b["same_amount"])
    check(not conflicts.intersection(x["fact_sha256"] for group in pack["links.json"].values()
                                     for x in group),"metric operand requires review")
    veto = []
    for h in cells.values():
        hits = conflicts.intersection(h["source_ids"]+[h["corroboration"]])
        if hits:
            veto.append(dict(key=h["key"],path=h["path"],history_id=digest(h),inputs=sorted(hits),
                             reason=CONFLICT,value=None))
    denied = {r["history_id"] for r in veto}
    for r in rows:
        if r["history_id"] in denied:
            r.update(disposition="deny_vintage",value=None,reason=CONFLICT)
        check((r["value"] is None)==bool(r["reason"]),"missing reason")
    files = {name+".json":encode(obj) for name,obj in (
        ("periods",rows),("anchors",list(anchors.values())),("bridges",bridges),("history_veto",veto))}
    files["receipt.json"] = encode(dict(version="cs227-periodbind-94.1",parent=PARENT,
        generation=generation,projection=meta["projection"],cutoff=meta["cutoff"],
        projection_as_of=meta["projection_as_of"],restricted=guard.PRIOR,guard=prior.model.GUARD,
        history=HISTORY,tables=24,periods=len(anchors),paths=len(rows),
        outcomes=Counter(r["disposition"] for r in rows),
        basis=Counter(r["basis"] for r in rows if r["basis"]),
        by_view={k:Counter(r["disposition"] for r in rows if r["path"][0]==k)
                 for k in ("normalized","summary")},
        issuers={c:Counter(r["disposition"] for r in rows if r["key"][0]==c)
                 for c in sorted(prior.model.PINS)},
        bridges=len(bridges),alias_bridges=aliases,different=sum(not b["same_amount"] for b in bridges.values()),
        history_checked=len(cells),history_veto=len(veto),approved=False,admitted=0,metric_grants=0,
        files={k:sha(v) for k,v in files.items()}))
    return files


def bind(folder,pin,generation,projection,history):
    """Additional offline check after earlier guards. Never grants serving permission."""
    meta,pack = guard.pinned(folder,pin)
    check(meta["history"]==HISTORY and meta["generation"]==generation and
          meta["projection"]==projection and meta["guard"]==prior.model.GUARD and
          meta["restricted"]==guard.PRIOR and meta["approved"] is False,"release")
    validate_history = prior.bind(history,HISTORY,generation,projection)
    periods = {encode([x["key"],x["path"]]):x for x in pack["periods.json"]}
    veto = {x["history_id"] for x in pack["history_veto.json"]}
    anchors = {digest(x) for x in pack["anchors.json"]}
    check(len(periods)==644 and len(anchors)==8 and len(veto)==meta["history_veto"],"collision")

    def validate(key,path,item,h,refs,layer):
        check(digest(h) not in veto,"conflicting vintage")
        if layer=="statement_history":
            check(encode(item)==encode(h),"history substitution")
            validate_history(key,path,h,refs,layer)
            return
        r = periods.get(encode([key,path]))
        check(layer=="statement" and r and r["disposition"]=="statement_only" and
              r["item_id"]==digest(item) and r["history_id"]==digest(h) and
              r["anchor"] in anchors,"denied alias")
        validate_history(key,r["history_path"],h,refs,"statement_history")
    return validate


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    for name in ("selector","manifest","projection","guard","restricted","history"):
        parser.add_argument("--"+name,type=Path,required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out",type=Path)
    group.add_argument("--verify",type=Path)
    args = parser.parse_args()
    data = build(args.selector,args.manifest,args.projection,args.guard,args.restricted,args.history)
    if args.out:
        args.out.mkdir(mode=0o700)
        for name,b in data.items():
            with (args.out/name).open("xb") as stream:
                stream.write(b)
    guard.restricted.prior.six.verify(args.out or args.verify,data)
    sys.stdout.buffer.write(data["receipt.json"])
