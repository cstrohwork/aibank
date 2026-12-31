"""Offline #227 history review inputs. Never serialize raw projections as approved data."""
import argparse
from collections import Counter, defaultdict
from datetime import date, timedelta
import json
from pathlib import Path
import sys

import prepare_us_fundamental_modelsources_scope92 as model
from prepare_us_fundamental_pilotbind_scope87 import check, encode, sha

guard = model.guard
pilot = guard.pilot
PARENT = "02bf2904cae1c6d62a3d892b63e829690d15865e"
MODELS = "4a0bcf911cc8e03858f953ca10dafd6f5b5b4e911dc0e7c50551d25e97268280"
FORMULAS = {
    "current_ratio":"current_assets/current_liabilities",
    "cash_ratio":"cash_and_equivalents/current_liabilities",
    "liabilities_to_assets":"liabilities/assets",
    "gross_margin":"gross_profit/revenue",
    "net_margin":"net_income/revenue",
    "operating_margin":"operating_income/revenue",
    "free_cash_flow":"operating_cash_flow-capital_expenditure",
    "reported_long_term_debt_total":"long_term_debt+current_long_term_debt",
    "reported_long_term_debt_less_cash":"long_term_debt+current_long_term_debt-cash_and_equivalents",
}


def bind_refs(refs,index,cik,cutoff):
    result = []
    for ref in refs:
        rows = index.get((cik,tuple(ref)),[])
        check(len(rows)==1,"missing or ambiguous compact source")
        x = rows[0]
        check(x["cik"]==cik and x["taxonomy"]=="us-gaap" and x["form"] in model.FORMATS
              and x["accession"] and x["source_url"] and
              date.fromisoformat(x["end_date"])<=date.fromisoformat(x["filed"])<=date.fromisoformat(cutoff),
              "filing scope")
        result.append(x)
    return result


def base(name,freq,end,cell,rows):
    value,unit,start,method,_ = cell
    check(all(r["metric"]==name and r["unit"]==unit for r in rows),"metric or unit")
    x = rows[0]
    check(x["end_date"]==end,"end")
    if start:
        days = (date.fromisoformat(end)-date.fromisoformat(start)).days+1
        check(days in (364,365,366,371) if freq=="annual" else 89<=days<=98,"fiscal duration")
    if method=="cumulative_difference":
        x,y = rows
        check(freq=="quarterly" and x["start_date"] and unit=="USD" and
              all(x[k]==y[k] for k in ("start_date","tag","taxonomy","unit","metric","cik"))
              and y["end_date"]<end and y["filed"]<=x["filed"] and
              (x["filed"]!=y["filed"] or x["accession"]==y["accession"]) and
              (date.fromisoformat(y["end_date"])+timedelta(days=1)).isoformat()==start,
              "incompatible cumulative inputs")
        check(x["value"]-y["value"]==value,"difference")
    else:
        check(len(rows)==1 and method in ("reported","reported_discrete") and
              x["start_date"]==start and x["value"]==value,"direct")


def derive(name,cell,operands):
    formula = FORMULAS[name]
    value,unit,start,method,refs = cell
    names = formula.replace("/","+").replace("-","+").split("+")
    parts = [operands[n] for n in names]
    check(method=="derived: "+formula and all(p[1]=="USD" and p[2]==start for p in parts)
          and refs==[i for p in parts for i in p[4]],"component mismatch")
    a,b,*tail = [p[0] for p in parts]
    if "/" in formula:
        check(unit=="ratio" and b>0 and value==a/b,"ratio")
    else:
        expected = a-b if name=="free_cash_flow" else a+b-(tail[0] if tail else 0)
        check(unit=="USD" and value==expected,"calculation")


def corroborate(db,rows):
    """A later comparative numerator may differ from the denominator filing."""
    a,b = rows
    check(a["metric"]=="net_income" and b["metric"]=="revenue" and
          a["filed"]>b["filed"] and all(a[k]==b[k] for k in ("cik","start_date","end_date","unit")),
          "comparative basis")
    results = list(db.execute("SELECT * FROM fact WHERE cik=? AND accession=? AND filed=? "
        "AND form=? AND metric=? AND taxonomy=? AND tag=? AND start_date=? AND end_date=? AND unit=?",
        (a["cik"],b["accession"],b["filed"],b["form"],a["metric"],a["taxonomy"],a["tag"],
         a["start_date"],a["end_date"],a["unit"])))
    check(len(results)==1 and results[0]["value"]==a["value"],"unconfirmed prior vintage")
    return dict(results[0])


def panel(db,c,freq,h,controls,index,facts,validate,cutoff):
    sources = bind_refs(h["sources"],index,c,cutoff)
    ids = []
    for r in sources:
        pin = sha(encode(r))
        facts[pin] = r
        ids.append(pin)
    axes = h["periods"]
    check(len(axes)==len(set(axes))==8 and axes==sorted(axes,reverse=True),"axis")
    seen = set()
    for i,end in enumerate(axes):
        operands = {}
        for prefix,series in guard.restricted.history_slots(h):
            name = prefix[-1]
            key = [c,freq,end,name]
            path = ["statement_history",*prefix,i]
            control = controls.pop(encode([key,path]))
            check(len(series)==len(axes) and sha(encode(series[i]))==control["restricted"],"slot")
            cell = series[i]
            out = dict(key=key,path=path,disposition=control["disposition"],control=sha(encode(control)),
                       value=None,unit=None,start=None,method=None,source_ids=[],corroboration=None,
                       last_filed=None,reason=control["reason"],allow_metric_fallback=False)
            if cell is None:
                check(control["disposition"] in ("deny_absent","deny_held"),"silent null")
                out["reason"] = control["reason"] or "no_observation"
                yield out
                continue
            validate(key,path,cell,"statement")
            check(len(cell)==5 and cell[4] and all(type(j) is int and 0<=j<len(ids) for j in cell[4]),
                  "local source index")
            seen.update(cell[4])
            rows = [sources[j] for j in cell[4]]
            if prefix[0]=="derived":
                derive(name,cell,operands)
                if len({r["accession"] for r in rows})>1:
                    if name=="free_cash_flow":
                        check(len(rows)==4 and [r["accession"] for r in rows[:2]]==
                              [r["accession"] for r in rows[2:]],"FCF filing pairs")
                    else:
                        check(name=="net_margin","unsupported mixed vintage")
                        proof = corroborate(db,rows)
                        pin = sha(encode(proof))
                        facts[pin] = proof
                        out["corroboration"] = pin
            else:
                base(name,freq,end,cell,rows)
                check(name not in operands,"alias")
                operands[name] = cell
            out.update(value=cell[0],unit=cell[1],start=cell[2],method=cell[3],
                       source_ids=[ids[j] for j in cell[4]],last_filed=max(r["filed"] for r in rows))
            yield out
    check(seen==set(range(len(sources))),"orphan sources")


def build(selector,manifest,restricted,guards,models):
    meta,pack = guard.pinned(guards,model.GUARD)
    prior,views = guard.pinned(restricted,guard.PRIOR)
    denial,veto = guard.pinned(models,MODELS)
    check(denial["guard"]==model.GUARD and denial["restricted"]==guard.PRIOR and
          denial["generation"]==meta["generation"]==prior["generation"] and
          denial["cutoff"]==meta["cutoff"]==prior["cutoff"] and
          denial["projection"]==meta["projection"] and
          veto["forward_holds.json"]==pack["forward_holds.json"] and
          all(not r["allow_raw_export"] for r in veto["legacy_denials.json"]),"denials")
    controls = {encode([x["key"],x["path"]]):x for x in pack["native.json"]
                if x["path"][0]=="statement_history"}
    index = defaultdict(list)
    facts,files,counts,methods,issuers = {},{},Counter(),Counter(),{}
    references,collateral = 0,0
    with pilot.gate.sealed(pilot.gate.load(selector),manifest,pilot.MANIFEST) as (db,generation):
        _,validate = guard.bind(guards,model.GUARD,generation,meta["projection"],restricted)
        for r in db.execute("SELECT * FROM fact"):
            index[r["cik"],tuple(guard.restricted.prior.cells.compact(r))].append(dict(r))
        for cik in sorted(model.PINS):
            doc = views[cik+".json"]
            rows = [x for freq in ("annual","quarterly") for x in panel(db,cik,freq,
                    doc["views"][freq]["statement_history"],controls,index,facts,validate,meta["cutoff"])]
            check(len({tuple(x["key"]) for x in rows})==len(rows)==840,"history denominator")
            issuers[cik] = Counter(x["disposition"] for x in rows)
            counts.update(issuers[cik])
            methods.update(x["method"] for x in rows if x["method"])
            references += sum(len(x["source_ids"]) for x in rows)
            collateral += sum(bool(x["corroboration"]) for x in rows)
            files[cik+".json"] = encode(rows)
    check(not controls,"missing paths")
    files["facts.json"] = encode(facts)
    files["receipt.json"] = encode(dict(version="cs227-cellproof-93.1",parent=PARENT,
        generation=generation,projection=meta["projection"],cutoff=meta["cutoff"],
        projection_as_of=meta["projection_as_of"],restricted=guard.PRIOR,guard=model.GUARD,
        models=MODELS,history=counts,issuers=issuers,methods=methods,references=references,
        corroborations=collateral,unique_facts=len(facts),accessions=len({x["accession"] for x in facts.values()}),
        approved=False,admitted=0,metric_grants=0,files={k:sha(v) for k,v in files.items()}))
    return files


def bind(folder,pin,generation,projection):
    """Offline input check. Trust an independent pin, never one supplied by a candidate."""
    meta,pack = guard.pinned(folder,pin)
    check(meta["generation"]==generation and generation["sha256"]==pilot.DB and
          meta["projection"]==projection==guard.restricted.prior.cells.PROJECTION and
          meta["guard"]==model.GUARD and meta["restricted"]==guard.PRIOR and
          meta["models"]==MODELS and meta["approved"] is False,"generation or policy")
    cells = {encode([r["key"],r["path"]]):r for c in model.PINS for r in pack[c+".json"]}
    check(len(cells)==3360,"cell collision")
    facts = pack["facts.json"]

    def validate(key,path,row,inputs,layer):
        expected = cells.get(encode([key,path]))
        check(layer=="statement_history" and expected and expected["disposition"]=="statement_only"
              and encode(row)==encode(expected),"denied history")
        pins = expected["source_ids"]+([expected["corroboration"]] if expected["corroboration"] else [])
        check(type(inputs) is list and len(inputs)==len(pins) and
              all(sha(encode(x))==k and encode(x)==encode(facts[k]) for k,x in zip(pins,inputs)),
              "source sequence")
    return validate


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    for name in ("selector","manifest","restricted","guard","models"):
        parser.add_argument("--"+name,type=Path,required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out",type=Path)
    group.add_argument("--verify",type=Path)
    args = parser.parse_args()
    data = build(args.selector,args.manifest,args.restricted,args.guard,args.models)
    if args.out:
        args.out.mkdir(mode=0o700)
        for name,b in data.items():
            with (args.out/name).open("xb") as stream:
                stream.write(b)
    guard.restricted.prior.six.verify(args.out or args.verify,data)
    sys.stdout.buffer.write(data["receipt.json"])
