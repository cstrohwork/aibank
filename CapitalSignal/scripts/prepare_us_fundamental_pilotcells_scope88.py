"""Reconcile two retained pilot artifacts without publishing or filling native cells."""
import argparse
from collections import Counter
from datetime import date, timedelta
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

import prepare_us_fundamental_pilotbind_scope87 as pilot
from prepare_us_fundamental_pilotbind_scope87 import check, encode, sha

PARENT = "5c5004ba738dad136357136a201de582f338ca23"
PROJECTION = "b9284e23dc3b9fa234ae281fcf427959a508fbbb6618cf24f99712a3679965a5"
PRIOR = "c9980650c98a0b8790f5b7a1976841c3a30b2e3ad8759121d6ea19f38c4b46fd"
APPLE, NVIDIA, KDP, SPGI = "0000320193", "0001045810", "0001418135", "0000064040"
NAMES = ("revenue", "gross_profit", "operating_income", "net_income")
ASOF = "2026-12-30"


def projection(path, manifest):
    raw = path.read_bytes()
    check(sha(raw)==PROJECTION, "projection artifact")
    sql = json.loads(manifest.read_bytes())
    docs = {}
    with ZipFile(BytesIO(raw)) as z:
        index = json.loads(z.read("manifest.json"))
        check(index["generation"]=={k:v for k,v in sql.items()
              if k not in ("database","previous_database","bytes")} and index["as_of"]==ASOF,
              "different generation")
        check(sorted(z.namelist())==sorted(["manifest.json"]+[r["file"] for r in index["issuers"]])
              and index["selected_issuer_count"]==len(index["issuers"])==4,"inventory")
        for item in index["issuers"]:
            cik = item["cik"]
            b = z.read(item["file"])
            doc = json.loads(b)
            check(len(b)==item["bytes"] and sha(b)==item["sha256"] and cik==doc["issuer"]["cik"]
                  and doc["generation"]==index["generation"] and doc["as_of"]==ASOF
                  and set(doc["views"])=={"annual","quarterly"},"issuer pin")
            docs[cik] = doc
    check(set(docs)=={APPLE,NVIDIA,KDP,SPGI},"roster")
    return docs, index


def compact(f):
    return [f[k] for k in ("accession","filed","form","taxonomy","tag","start_date",
                            "end_date","value","unit")] + [
        f["source_url"] if f["taxonomy"]=="filed_table" else None]


def match(h, cell, obs):
    if not obs:
        check(cell is None,"null mismatch")
        return []
    check(cell and cell[:3]==[obs["value"],obs["unit"],obs["start_date"]],"cell basis")
    check(all(type(i) is int and 0<=i<len(h["sources"]) for i in cell[4]),"source index")
    refs = [h["sources"][i] for i in cell[4]]
    check(refs==[compact(f) for f in obs["inputs"]],"cell references")
    return refs


def inspect(native, db, cik, freq, v):
    normal = native.normalized_statements(db,cik,freq,ASOF)
    end = normal["period_end"]
    summary = native.metrics(db,cik,freq,ASOF,end,normalized_view=normal)
    check(normal==v["normalized"] and summary==v["summary"] and
          native.statements(db,cik,freq,ASOF)==v["filed"] and len(v["filed"])==3,"native view")
    check(v["multiples"]=={k:summary[k] for k in v["multiples"]}
          and set(summary["multiples"].values())=={None},"current price veto")
    h = v["statement_history"]
    latest = h["periods"][0]
    check(len(set(h["periods"]))==8 and h["periods"]==sorted(h["periods"],reverse=True),
          "history order")
    if latest!=end:
        # Apple's latest 10-Q table and latest quarter-end history differ.
        normal = native.normalized_statements(db,cik,freq,ASOF,latest)
        summary = native.metrics(db,cik,freq,ASOF,latest,normalized_view=normal)
    check(latest==normal["period_end"]==summary["period_end"],"history end")
    result = {}
    for table,rows in normal["statements"].items():
        for row in rows:
            name = row["metric"]
            cell = h["statements"][table][name][0]
            refs = match(h,cell,row["observation"])
            result[name] = dict(path=["statements",table,name,0],cell=cell,refs=refs)
    for name,obs in summary["derived"].items():
        cell = h["derived"][name][0]
        refs = match(h,cell,obs)
        result[name] = dict(path=["derived",name,0],cell=cell,refs=refs)
    return dict(summary_end=end,history_end=latest,cells=result)


def crosswalk(parent, proof, docs, views):
    rows = {pilot.key(r):r for r in parent["rows"]}
    ledger = []
    for decision in proof["ledger"]:
        r = rows.pop(tuple(decision["key"]))
        check(sha(encode(r))==decision["sha256"],"decision digest")
        c,f,end,name,calc = decision["key"][:5]
        key = "ttm_"+name if f=="ttm" else name
        frequency = "quarterly" if f=="ttm" else f
        view = views[c][frequency]
        relation = "no_equivalent_output"
        locator = None
        if calc=="historical_fiscal_pe":
            pe = docs[c]["historical_fiscal_multiples"]
            ref, = r["input_ids"]
            check(pe["inputs"]==parent["evidence"][ref]["payload"]
                  and pe["basis"]=="retrospective_fiscal_year_end_not_point_in_time_or_current"
                  and pe["multiples"]["pe"]==r["value"] and decision["decision"]=="retrospective_only",
                  "retrospective only")
            relation = "retrospective_only"
        elif calc=="point_in_time_valuation" and name in ("pe","ev_ebitda"):
            # Annual/quarterly null barriers do not establish a TTM price observation.
            check(r["value"] is None and all(v["multiples"]["multiples"][name] is None
                  for v in docs[c]["views"].values()),"unexpected current multiple")
            relation = "current_price_guard_only"
        elif calc=="actual" and key in view["cells"]:
            check(end==view["history_end"],"incorrect join period")
            locator = [c,frequency,key]
            cell = view["cells"][key]["cell"]
            if cell is None:
                relation = "both_null" if r["value"] is None else "numeric_review_native_null"
            elif r["value"] is None:
                relation = "native_numeric_preserve_hold"
            else:
                check(cell[:3]==[r["value"],r["unit"],r["start_date"]],"metric mismatch")
                relation = "value_unit_window_match"
        ledger.append(dict(**decision,relation=relation,locator=locator))
    check(not rows,"incomplete decisions")
    return ledger


def locate(st, metric, column, end):
    """Only the top consolidated block. Indices refer to unexpanded cached rows."""
    rows = st["rows"]
    c = st["cik"]
    annual = st["period_type"]=="annual"
    label = {"revenue":"Revenue" if c==NVIDIA else "Net sales",
             "gross_profit":"Gross margin" if c==APPLE else "Gross profit",
             "operating_income":"Income from operations" if c==KDP else "Operating income",
             "net_income":"Net income attributable to KDP" if c==KDP and not annual else "Net income"}[metric]
    title,*spans = rows[0]
    scale = 1 if c==KDP and not annual else 1000000
    suffix = "USD ($)" if scale==1 else "$ in Millions"
    check(title["text"].endswith(suffix) and "USD ($)" in title["text"]
          and title["rowspan"]==2 and [s["text"] for s in spans]==
          (["12 Months Ended"] if annual else ["3 Months Ended","9 Months Ended"]),"header")
    widths = [x["colspan"] for x in rows[1]]
    check((annual and len(widths)==3 and column==0 and sum(widths)==spans[0]["colspan"]) or
          (not annual and widths==[1]*4 and [s["colspan"] for s in spans]==[2,2] and column in (2,3)),
          "duration columns")
    check(rows[1][column]["text"]==date.fromisoformat(end).strftime("%b. %d, %Y"),"date")
    stop, = [i for i,r in enumerate(rows) if r[0]["text"] in
             ("Earnings per share:","Net income per share:","Earnings per common share:")]
    check(not any("[Abstract]" in r[0]["text"] for r in rows[3:stop]),"segment")
    found = [(i,r) for i,r in enumerate(rows[:stop]) if r[0]["text"]==label]
    check(len(found)==1,"ambiguous consolidated label")
    i,row = found[0]
    j = title["colspan"]+sum(widths[:column])
    check(len(row)==title["colspan"]+sum(widths) and widths[column]==1 and
          all(t["colspan"]==t["rowspan"]==1 for t in row),"layout")
    text = row[j]["text"].strip()
    check(re.fullmatch(r"\$?\s*\d{1,3}(?:,\d{3})*",text),"unsupported number")
    return dict(row=i,column=j,label=label,scale=scale,accession=st["accession"],filed=st["filed"],
                url=st["source_url"],table_sha256=sha(st["rows_json"].encode()),
                amount=int(text.replace("$","").replace(",","").strip())*scale)


def witness(db, st, metric, tag, column, start, end, cutoff):
    cell = locate(st,metric,column,end)
    facts = [dict(x) for x in db.execute(
        "SELECT * FROM fact WHERE cik=? AND metric=? AND taxonomy='us-gaap' AND tag=? "
        "AND unit='USD' AND start_date=? AND end_date=? AND filed<=? AND form IN "
        "('10-K','10-Q','10-K/A','10-Q/A') ORDER BY filed,accession,frame",
        (st["cik"],metric,tag,start,end,cutoff))]
    selected, = [x for x in facts if x["accession"]==st["accession"]]
    check(selected["filed"]==st["filed"] and selected["form"]==st["form"] and
          all(f["value"]==cell["amount"] and end<f["filed"] for f in facts),"context conflict")
    if column==3:
        check(facts[0]["filed"]<selected["filed"],"no earlier YTD vintage")
    return dict(cell=cell,point=selected,history=facts)


def following(iso):
    return (date.fromisoformat(iso)+timedelta(days=1)).isoformat()


def bridge(db, gen, c, doc, parent, proof):
    cutoff = parent["as_of"]
    a,q = [doc["views"][f] for f in ("annual","quarterly")]
    fy, interim = [next(s for s in x["filed"] if s["statement"]=="income_statement") for x in (a,q)]
    check(fy["form"]=="10-K" and interim["form"]=="10-Q","source forms")
    hist = q["statement_history"]
    end = hist["periods"][0]
    full = c==APPLE
    annual = fy["period_end"]
    check((annual==end)==full and hist["periods"][0 if full else 3]==annual,"FY anchor")
    batch = gen.Batch(cutoff,fiscal_anchor=True)
    legs, data = {},{}
    for name in NAMES:
        tag = {"revenue":"Revenues" if c==NVIDIA else "RevenueFromContractWithCustomerExcludingAssessedTax",
               "gross_profit":"GrossProfit","operating_income":"OperatingIncomeLoss","net_income":"NetIncomeLoss"}[name]
        start = parent["issuers"][c]["coverage"]["annual_anchor_start_by_end"][annual]
        base = witness(db,fy,name,tag,0,start,annual,cutoff)
        if name=="net_income" and not full:
            check(any(x["point"]==base["point"] and x["proxy"] for x in proof["alternatives"][c]["sources"]),
                  "missing proxy corroboration")
        obs = dict(inputs=[base["point"]],start_date=start,end_date=annual,unit="USD",
                   method="reported",value=base["point"]["value"])
        raw = batch.raw(name,obs,"annual",annual)
        result = batch.annual_ytd_bridge(db,c,name,end,{annual:{name:raw}})
        check(result["value"] is not None,"bridge status")
        legs[name] = result
        ystart = start if full else following(annual)
        now = witness(db,interim,name,tag,2,ystart,interim["period_end"],cutoff)
        prev = None
        if not full:
            prev = witness(db,interim,name,tag,3,start,hist["periods"][4],cutoff)
            ref = batch.evidence[result["input_ids"][-1]]["payload"]
            check(ref["current"]==now["point"] and ref["prior"]==prev["point"],"bridge sources")
        values = hist["statements"]["income_statement"][name]
        check(values[0 if full else 3] is None,"unexpected Q4 observation")
        quarters = []
        next_start = ystart
        for i in ([3,2,1] if full else [2,1,0]):
            value,unit,begin,method,indices = values[i]
            idx, = indices
            src = hist["sources"][idx]
            stop = hist["periods"][i]
            check(0<=idx<len(hist["sources"]) and unit=="USD" and begin==next_start and method=="reported"
                  and src[2:9]==["10-Q","us-gaap",tag,begin,stop,value,"USD"]
                  and stop<src[1]<=cutoff and 80<=(date.fromisoformat(stop)-date.fromisoformat(begin)).days+1<=100,
                  "quarter context")
            found = [dict(x) for x in db.execute(
                "SELECT * FROM fact WHERE cik=? AND metric=? AND accession=? AND tag=? "
                "AND start_date=? AND end_date=? AND unit='USD'",(c,name,src[0],tag,begin,stop))]
            check(len(found)==1 and compact(found[0])==src,"quarter evidence")
            quarters.append(found[0])
            next_start = following(stop)
        check(next_start==following(interim["period_end"]),"quarter coverage")
        delta = sum(x["value"] for x in quarters)-now["cell"]["amount"]
        data[name] = dict(fy=base,ytd=now,prior=prev,quarters=quarters,quarter_sum_minus_ytd=delta)
    margins = {"gross_margin":"gross_profit","net_margin":"net_income","operating_margin":"operating_income"}
    for name,component in margins.items():
        legs[name] = batch.combine(legs[component],legs["revenue"],name,"divide")
    slots = {r["metric"]:r for r in parent["rows"] if r["cik"]==c and r["period_type"]=="ttm"
             and r["calculation"]=="actual" and r["period_end"]==end}
    bindings = []
    for name,x in legs.items():
        batch.add(c,"ttm",end,name,"actual",x)
        row = batch.rows[-1]
        prior = slots[name]
        check(pilot.key(row)==pilot.key(prior) and row["value"] is not None,"key")
        if prior["value"] is not None:
            check(encode(row)==encode(prior),"prior numeric drift")
        else:
            check(name in ("net_income","net_margin") and not full,"unexpected alternative")
        deps = [name] if name in NAMES else [margins[name],"revenue"]
        blocked = [k for k in deps if data[k]["quarter_sum_minus_ytd"]]
        state = ("hold_quarter_sum_difference" if blocked else
                 "separate_10k_alternative" if prior["value"] is None else "corroborated_for_review")
        bindings.append(dict(candidate=row if not blocked else None,
                             review_only_evidence=row if blocked else None,parent_sha256=sha(encode(prior)),parent_status=prior["status"],
                             disposition=state,blocked_components=blocked,admitted=False))
    return dict(bindings=bindings,witnesses=data,evidence=batch.evidence)


def propagate(parent,ledger,bridges):
    # Restrict the extra veto to exact comparative YTD operands. The annual
    # value on its own has no dependency on the three-quarter reconciliation.
    blocked = set()
    for bridge_data in bridges.values():
        for ref,item in bridge_data["evidence"].items():
            if item["kind"]!="same_filing_comparative_ytd":
                continue
            name = item["payload"]["metric"]
            if bridge_data["witnesses"][name]["quarter_sum_minus_ytd"]:
                blocked.add(ref)
    rows = {pilot.key(r):r for r in parent["rows"]}
    for entry in ledger:
        r = rows[tuple(entry["key"])]
        hits = sorted(blocked.intersection(r["input_ids"]))
        entry["additional_hold_ids"] = hits
        entry["review_value"] = (r["value"] if not hits and
                                 entry["decision"]=="pilot_sql_match_for_review" else None)
        entry["review_status"] = ("hold_quarter_sum_difference" if hits and
                                  entry["decision"]=="pilot_sql_match_for_review" else entry["decision"])
        if hits:
            check(r["period_type"]=="ttm","veto scope")
    return Counter(e["review_status"] for e in ledger)


def build(selector,manifest,path):
    docs,index = projection(path,manifest)
    _,payload = pilot.build(selector,manifest)
    check(sha(payload)==PRIOR,"Scope87 proof")
    proof = json.loads(payload)
    parent = pilot.pinned("metric-source-refresh-01")
    native = pilot.gate.load(selector)
    gen = pilot.load_batch(native)
    views,bridges = {},{}
    with pilot.gate.sealed(native,manifest,pilot.MANIFEST) as (db,generation):
        check(generation==proof["generation"],"SQL generation")
        for c,doc in docs.items():
            views[c] = {f:inspect(native,db,c,f,v) for f,v in doc["views"].items()}
            if c!=SPGI:
                bridges[c] = bridge(db,gen,c,doc,parent,proof)
    ledger = crosswalk(parent,proof,docs,views)
    effective = propagate(parent,ledger,bridges)
    output = encode(dict(views=views,bridges=bridges,ledger=ledger,approved=False,
                         generation=generation,projection=index))
    receipt = dict(version="cs227-pilotcells-88.1.0",parent=PARENT,prior_proof=PRIOR,
        projection=PROJECTION,generation=generation,selector=pilot.gate.SELECTOR,
        input_cutoff=parent["as_of"],projection_cutoff=ASOF,denominator=len(ledger),
        overlapping_vetoes=sum(bool(e["additional_hold_ids"]) for e in ledger),
        after_veto=effective,decisions=Counter(r["decision"] for r in ledger),relations=Counter(r["relation"] for r in ledger),
        held_numeric=[r["key"][:4] for r in ledger if r["relation"]=="native_numeric_preserve_hold"],
        period_mismatches=[[c,f,v["summary_end"],v["history_end"]] for c,w in views.items()
                           for f,v in w.items() if v["summary_end"]!=v["history_end"]],
        ttm={c:Counter(x["disposition"] for x in v["bindings"]) for c,v in bridges.items()},
        proof_sha256=sha(output),admitted=0,approved=False,
        limits="Pilot only. No SPGI TTM bridge. Keep all original holds. No native substitution, "
               "current market valuation, hosting or full-market admission.")
    return encode(receipt),output


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    for arg in ("selector","manifest","projection","proof"):
        parser.add_argument("--"+arg,type=Path,required=True)
    args = parser.parse_args()
    receipt, proof = build(args.selector,args.manifest,args.projection)
    with args.proof.open("xb") as f:
        f.write(proof)
    sys.stdout.buffer.write(receipt)
