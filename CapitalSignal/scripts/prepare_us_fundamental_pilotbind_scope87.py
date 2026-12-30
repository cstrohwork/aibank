"""Read the existing four-issuer #84 pilot only. No SQL creation or admission.

Compare frozen #498 inputs and all decisions under #420. Emit a separate
#503 corroboration proposal for annual slots blocked by a later proxy.
"""
import argparse
from collections import Counter
from datetime import date, timedelta
import json
from pathlib import Path
import re
import sys
from types import ModuleType

import prepare_us_fundamental_gateselect_scope83 as gate
from prepare_us_fundamental_gated_scope82 import ROOT, check, encode, sha

PARENT = "a0c30a090ea2e35a5ae6c92f381b6810534381ce"
MANIFEST = "8d32574fe91a7771a5e61fc5640a7f5a32256adc497d93477426065816b212be"
DB = "d09129748c9a0c5446905a2060f80cc7a537df7b2463becdfa4012d2bca719de"
REV = "663e4a09e5136c855905bc39899a6c43604364a2"
GENERATOR = "59782997e80685b9542616ffb3058b7c8f96544bb65e8835440b38d62f663b85"
PINS = {
    "metric-source-refresh-01":"62afffe01d395e24ade57abce271d96532a9ace293bf6bda08acc425c91ce46e",
    "metric-source-refresh-01-06-receipt":"3bdb033db7f58bb59200ad98076f2b4914d10731d72aec4ff9c75735b066a71c",
    "current-statement-admission-01":"565eda303b53907a67b4866a9f0925b90ad1f67751a5602fea727f4c59828556"}
TARGETS = {"0001045810":("Revenue","Revenues"),
           "0001418135":("Net sales","RevenueFromContractWithCustomerExcludingAssessedTax")}
FIELDS = ("cik","period_type","period_end","metric","calculation","as_of","formula_version")


def load_batch(native):
    path = ROOT.parent/"scripts/prepare_fundamentals_metric_batch.py"
    b = path.read_bytes()
    check(sha(b)==GENERATOR,"generator drift")
    module = ModuleType("pilot_batch")
    module.__file__ = str(path)
    # Bind the checked selector without importing another checkout or calling prepare().
    name = "security_fundamentals_db"
    old = sys.modules.get(name)
    try:
        sys.modules[name] = native
        exec(compile(b,str(path),"exec"),module.__dict__)
    finally:
        if old is None:
            del sys.modules[name]
        else:
            sys.modules[name] = old
    check(module.sf is native,"selector binding")
    return module


def pinned(name):
    b = (ROOT/"validation"/("2026-12-27-us-"+name+".json")).read_bytes()
    check(sha(b)==PINS[name],"artifact drift")
    return json.loads(b)


def key(row):
    return tuple(row[k] for k in FIELDS)


def number(cells):
    values = [cell["text"].strip() for cell in cells if cell["text"].strip()]
    check(len(values)==1 and re.fullmatch(r"\$?\s*\d{1,3}(?:,\d{3})*",values[0]),
          "ambiguous or unsupported million cell")
    return int(values[0].replace("$","").replace(",","").strip())*1000000


def cells(rows, label, ends):
    title, span = rows[0]
    check(title["text"].endswith("USD ($) shares in Millions, $ in Millions")
          and title["rowspan"]==2 and span["text"]=="12 Months Ended","statement header")
    widths = [c["colspan"] for c in rows[1]]
    check(sum(widths)==span["colspan"] and all(w>0 for w in widths)
          and len(widths)==3 and [c["text"] for c in rows[1][:2]]==
          [date.fromisoformat(e).strftime("%b. %d, %Y") for e in ends],"columns")
    # KDP repeats Net sales inside U.S. Refreshment Beverages.
    # Limit selection to the consolidated statement above the EPS heading.
    check(rows[2][0]["text"]=="Income Statement [Abstract]","consolidated heading")
    stop, = [i for i,r in enumerate(rows) if r[0]["text"] in
             ("Earnings per common share:", "Net income per share:")]
    check(not any("[Abstract]" in r[0]["text"] for r in rows[3:stop]),"nested context")
    matches = [(i,r) for i,r in enumerate(rows[:stop]) if r[0]["text"]==label]
    check(len(matches)==1,"label")
    i,row = matches[0]
    start = title["colspan"]
    check(len(row)==start+sum(widths) and all(c["colspan"]==c["rowspan"]==1 for c in row)
          and not any(c["text"].strip() for c in row[1:start]),"layout")
    result = []
    for w in widths[:2]:
        result.append(dict(row=i,columns=list(range(start,start+w)),label=label,
                           amount=number(row[start:start+w])))
        start += w
    return result


def aligned(current, prior):
    def duration(pair):
        a,b = map(date.fromisoformat,pair)
        return (b-a).days+1
    days = [duration(p) for p in (current,prior)]
    check(date.fromisoformat(current[0])==date.fromisoformat(prior[1])+timedelta(days=1)
          and all(n in (364,365,366) for n in days) and abs(days[0]-days[1])<=1,
          "annual windows")


def annual_facts(db,cik,metric,tag,period,accession,asof,expected):
    facts = [dict(r) for r in db.execute(
        "SELECT * FROM fact WHERE cik=? AND metric=? AND taxonomy='us-gaap' AND tag=? "
        "AND unit='USD' AND start_date=? AND end_date=? AND filed<=? "
        "AND form IN ('10-K','10-K/A') ORDER BY filed,accession",
        (cik,metric,tag,*period,asof))]
    selected = [f for f in facts if f["accession"]==accession]
    check(len(selected)==1 and all(f["form"]=="10-K" and f["fiscal_period"]=="FY"
          and f["value"]==expected and period[1]<f["filed"]<=asof for f in facts),"10-K conflict")
    return selected[0],facts


def propose(db, gen, parent, statement, cik):
    anchor = parent["issuers"][cik]["coverage"]
    end = anchor["annual"]["latest"]
    periods = sorted(anchor["annual_anchor_start_by_end"].items(),reverse=True)[:2]
    ordered = [(start,stop) for stop,start in periods]
    aligned(*ordered)
    check(end==ordered[0][1],"fiscal anchor")
    controls = statement["issuers"][cik]["periods"]["annual"]["dispositions"]
    selected = {c["metric"]:c for c in controls if c["statement"]=="income_statement"
                and c["metric"] in ("net_income","revenue") and c["disposition"]=="candidate"}
    net = selected["net_income"]
    accession, = net["candidate_source_accessions"]
    check(net["preparation_method"]=="exact_10k_witness_corroborates_later_proxy"
          and selected["revenue"]["candidate_source_accessions"]==[accession],"#503 witness")
    st, = db.execute("SELECT * FROM filed_statement WHERE cik=? AND period_type='annual' "
                     "AND statement='income_statement' AND accession=?",(cik,accession))
    check(st["period_end"]==end and st["form"]=="10-K" and st["filed"]<=parent["as_of"],
          "filing identity")
    table = json.loads(st["rows_json"])
    batch = gen.Batch(parent["as_of"],fiscal_anchor=True)
    legs, sources = [{},{}], []
    for metric,(label,tag) in (("net_income",("Net income","NetIncomeLoss")),("revenue",TARGETS[cik])):
        for i,cell in enumerate(cells(table,label,[e for _,e in ordered])):
            period = ordered[i]
            point, history = annual_facts(db,cik,metric,tag,period,accession,batch.asof,cell["amount"])
            check(point["filed"]==st["filed"] and
                  (not i or history[0]["filed"]<point["filed"]),"earlier comparison")
            proxy = None
            if metric=="net_income":
                proxy, = [x for e in parent["evidence"].values() if e["kind"]=="normalized_observation"
                          for x in e["payload"]["inputs"] if x["cik"]==cik and x["metric"]==metric
                          and x["form"]=="DEF 14A" and (x["start_date"],x["end_date"])==period]
                check([proxy["accession"]]==net["source_accessions"] and proxy["filed"]>st["filed"]
                      and all(proxy[k]==point[k] for k in ("unit","tag","taxonomy","value")),
                      "proxy conflict")
            sources.append(dict(cell=cell,point=point,history=history,proxy=proxy))
            obs = dict(value=point["value"],unit="USD",start_date=period[0],end_date=period[1],
                       inputs=[point],method="reported")
            legs[i][metric] = batch.raw(metric,obs,"annual",period[1])
    for leg in legs:
        leg["net_margin"] = batch.combine(leg["net_income"],leg["revenue"],"net_margin","divide")
    for metric in ("net_income","net_margin"):
        now,old = [leg[metric] for leg in legs]
        batch.add(cik,"annual",end,metric,"actual",now)
        batch.add(cik,"annual",end,metric,"yoy",batch.comparison(now,old,metric,1))
    parents = {key(r):r for r in parent["rows"]}
    proposed = []
    for row in batch.rows:
        old = parents[key(row)]
        check(old["value"] is None and row["status"]=="available" and row["value"] is not None,
              "proposal must be separate from existing numeric decisions")
        proposed.append(dict(parent_sha256=sha(encode(old)),parent_reason=old["status"],row=row))
    return dict(proposals=proposed,inputs=batch.evidence,sources=sources,statement_url=st["source_url"],
                table_sha256=sha(st["rows_json"].encode()),accession=accession,official_filed=st["filed"])


def decisions(p, replay, holds):
    expected = {key(r):r for r in p["rows"]}
    check(len(expected)==len(replay.rows)==608,"slots")
    for oid,item in p["evidence"].items():
        check(encode(replay.evidence[oid])==encode(item),"operand drift")
    records = []
    for r in replay.rows:
        k = key(r)
        check(k in expected and encode(r)==encode(expected.pop(k)),"decision drift")
        reason = holds.get(k)
        check((r["status"]=="available")== (r["value"] is not None),"status")
        if r["value"] is None:
            status = "preserve_null"
        elif reason:
            status = "prior_vintage_hold"
        elif r["calculation"]=="historical_fiscal_pe":
            status = "retrospective_only"
        else:
            status = "pilot_sql_match_for_review"
        records.append(dict(key=k,sha256=sha(encode(r)),decision=status,
                            reason=reason or (r["status"] if r["value"] is None else None)))
    check(not expected and sum(r["decision"]=="prior_vintage_hold" for r in records)==len(holds)==4,
          "vintage coverage")
    return records


def build(selector,manifest):
    native = gate.load(selector)
    gen = load_batch(native)
    p = pinned("metric-source-refresh-01")
    review = pinned("metric-source-refresh-01-06-receipt")["cohorts"]["1"]
    statement = pinned("current-statement-admission-01")
    holds = {tuple(r["slot"]):r["status"] for lane in
             ("annual_review","annual_actual_review","interim_review") for r in review[lane]["review_holds"]}
    replay = gen.Batch(p["as_of"],fiscal_anchor=True)
    with gate.sealed(native,manifest,MANIFEST) as (db,generation):
        check(generation["sha256"]==DB and generation["source_revision"]==REV and
              db.execute("PRAGMA query_only").fetchone()[0]==1 and
              db.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and
              not db.execute("PRAGMA foreign_key_check").fetchone(),"pilot seal")
        check({r[0] for r in db.execute("SELECT cik FROM issuer")}==set(gen.PILOT),"pilot roster")
        for cik in sorted(gen.PILOT):
            replay.issuer(db,cik)
        ledger = decisions(p,replay,holds)
        proposals = {c:propose(db,gen,p,statement,c) for c in TARGETS}
        sources = [list(r) for r in db.execute("SELECT * FROM source_file ORDER BY cik,kind")]
    payload = encode(dict(ledger=ledger,alternatives=proposals,generation=generation,
                          source_pins=sources,approved=False))
    receipt = dict(version="cs227-pilotbind-87.1.0",parent=PARENT,selector=gate.SELECTOR,
                   generator=GENERATOR,generation=generation,inputs=PINS,cutoff=p["as_of"],
                   denominator=len(ledger),evidence=len(p["evidence"]),
                   counts=Counter(x["decision"] for x in ledger),
                   issuers={c:Counter(x["decision"] for x in ledger if x["key"][0]==c)
                            for c in gen.PILOT},
                   alternative_null_subset=sum(len(a["proposals"]) for a in proposals.values()),
                   proof_sha256=sha(payload),admitted=0,approved=False,
                   limits="Four-issuer sealed pilot only. Preserve all existing holds. "
                          "10-K alternatives need independent source review. No full SQL or host proof.")
    return encode(receipt),payload


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    for arg in ("selector","manifest","proof"):
        parser.add_argument("--"+arg,type=Path,required=True)
    args = parser.parse_args()
    receipt, proof = build(args.selector,args.manifest)
    with args.proof.open("xb") as f:
        f.write(proof)
    sys.stdout.buffer.write(receipt)
