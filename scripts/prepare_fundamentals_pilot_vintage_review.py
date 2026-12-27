#!/usr/bin/env python3
"""Supplemental #227 exact four-issuer pilot vintage review, no admission.

Unlike cache-only cohort verifier, the immutable pilot has original-table and
retrospective market evidence. Validate these separately, flag specialized
available rows for original/rights review, never silently drop that evidence.
Does not regenerate statements or recalculate metric values.
"""
import argparse
import collections
import datetime as dt
import gzip
import hashlib
import json
import math
from pathlib import Path
import prepare_fundamentals_cache_vintage_review as annual
import prepare_fundamentals_interim_vintage_review as interim
import prepare_fundamentals_annual_actual_vintage_review as actual
import verify_fundamentals_normalized_batch as verify

PILOT = {"0000064040", "0000320193", "0001045810", "0001418135"}

def need(cond, msg):
    if not cond:
        raise ValueError(msg)

def raw_tuple(metric, f):
    return (metric, f["taxonomy"], f["tag"], f["unit"], f.get("start") or "",
            f["end"], f["filed"], f["accn"], f["form"], f.get("fy"),
            f.get("fp") or "", f.get("frame") or "", f["val"])

def input_tuple(p):
    return (p["metric"],p["taxonomy"],p["tag"],p["unit"],p.get("start_date") or "",
            p["end_date"],p["filed"],p["accession"],p["form"],p["fiscal_year"],
            p.get("fiscal_period") or "",p.get("frame") or "",p["value"])

def cache_input(p, inputs, asof):
    cik=p["cik"]
    need(cik in inputs and p["source_url"] ==
         "https://data.sec.gov/api/xbrl/companyfacts/CIK"+cik+".json", "issuer/source URL")
    need(p.get("start_date") and dt.date.fromisoformat(p["start_date"]) <=
         dt.date.fromisoformat(p["end_date"]) <= dt.date.fromisoformat(p["filed"]) <=
         dt.date.fromisoformat(asof), "input chronology")
    need(input_tuple(p) in inputs[cik], "input not in exact retained cache")

def filed_input(p, filed, asof, inputs):
    cik=p["cik"]; need(cik in filed,"missing filed table")
    a=filed[cik]["periods"]["annual"]
    for key, observed in (("accession",a["accession"]),("filed",a["filed"]),
                          ("form",a["form"]),("end_date",a["period_end"])):
        need(p[key]==observed,"filed table vintage")
    need(p["filed"]<=asof and p["start_date"]<=p["end_date"],"filed table chronology")
    s=a["statements"]["cash_flow"]
    header=dt.datetime.strptime(s["rows"][1][0]["text"].replace(".",""),"%b %d, %Y").date().isoformat()
    need(header==p["end_date"],"filed table current fiscal column")
    basis=p["duration_basis"]
    need(basis["accession"]==p["accession"] and basis["start_date"]==p["start_date"] and
         basis["end_date"]==p["end_date"] and basis["source_url"]=="https://data.sec.gov/api/xbrl/companyfacts/CIK"+cik+".json" and
         any(t[0]=="revenue" and t[2]==basis["tag"] and t[4]==p["start_date"] and t[5]==p["end_date"] and t[7]==p["accession"] for t in inputs[cik]),"filed table duration basis")
    need(s["source_url"]==p["source_url"] and p["taxonomy"]=="filed_table" and
         p["unit"]=="USD", "filed table scope")
    rows=[r for r in s["rows"] if r and r[0]["text"]==p["tag"]]
    need(len(rows)==1 and len(rows[0])>=2 and rows[0][1]["text"]==p["reported_text"],
         "filed table exact displayed row")
    text=p["reported_text"].replace(",","").replace("$","").strip()
    val=-int(text[1:-1]) if text.startswith("(") and text.endswith(")") else int(text)
    need(val==p["reported_value"] and p["reported_scale"]==1_000_000 and
         p["sign_multiplier"]==-1 and p["value"]==val*p["reported_scale"]*-1 and
         "in Millions" in s["rows"][0][0]["text"],"filed table scale/sign")
    return {"source_url":p["source_url"],"accession":p["accession"],"tag":p["tag"],
            "displayed_text":p["reported_text"],"value":p["value"]}

def evidence_digest(e):
    return hashlib.sha256(annual.canonical(e).encode()).hexdigest()

def review(path,cache,scripts):
    doc=json.loads(path.read_bytes()); cutoff=doc["as_of"]
    need(set(doc["issuers"])==PILOT and set(doc["source_pins"])==PILOT and
         doc["catalog"]["version"]=="cs227-actual-metric-batch-1.1.0","pilot strict scope")
    need(doc["market_input_pin"]==verify.pin(cache/"market_inputs.json"),"market pin")
    for name,p in doc["normalizer_pins"].items():
        need(p==verify.pin(scripts/name),"normalizer pin")
    market=json.loads((cache/"market_inputs.json").read_bytes())["observations"]
    raw={}; filed={}; inputs={}; witnesses={}; by_cik={}
    for cik in sorted(PILOT):
        cp=cache/"companyfacts"/(cik+".json.gz"); fp=cache/"filed_statements"/(cik+".json")
        need(doc["source_pins"][cik]=={"companyfacts":verify.pin(cp),"filed_statements":verify.pin(fp)},"source pin")
        raw[cik]=json.loads(gzip.decompress(cp.read_bytes())); filed[cik]=json.loads(fp.read_bytes())
        need(raw[cik]["cik"]==filed[cik]["cik"]==cik,"issuer identity")
        inputs[cik]={raw_tuple(m,f) for m,fs in raw[cik]["fields"].items() for f in fs}
        gates={"annual_comparison":annual.annual_witnesses(raw[cik],cutoff),
               "interim":interim.interim_witnesses(raw[cik],cutoff),
               "annual_actual":actual.actual_witnesses(raw[cik],cutoff)}
        by_cik[cik]={}
        for gate, gs in gates.items():
            by_cik[cik][gate]={}
            for k,vals in gs.items():
                w={"cik":cik,"gate":gate,"context":list(k),"observations":vals}
                h=annual.identity(w); witnesses[h]=w; by_cik[cik][gate][k]=h
    evidence={}; specials={}; counters=collections.Counter(); file_witness=[]
    for eid,e in doc["evidence"].items():
        need(eid==evidence_digest(e),"evidence hash")
        k,p=e["kind"],e["payload"]; ordinary=[]; special=[]
        if k in ("normalized_observation","same_filing_comparative_ytd"):
            for x in interim.exact_inputs(e):
                if x.get("source_kind")=="original_filing_row":
                    w=filed_input(x,filed,cutoff,inputs); file_witness.append(w)
                    special.append("filed_table_original_source_scope_review"); counters["filed_table_rows"]+=1
                else:
                    cache_input(x,inputs,cutoff); ordinary.append(x); counters["companyfacts_exact_tuples"]+=1
            if p.get("method")=="scope_aligned_cumulative_difference":
                special.append("mixed_scope_cash_flow_bridge_original_review")
        elif k=="reviewed_retrospective_market_input":
            need(p["catalog_sha256"]==doc["market_input_pin"]["sha256"] and
                 sum(x==p["market"] for x in market)==1,"market catalogue observation")
            cache_input(p["eps_fact"],inputs,cutoff)
            m=p["market"]; x=p["eps_fact"]
            need(m["cik"]==x["cik"] and m["eps_accession"]==x["accession"] and
                 m["eps_filed_date"]==x["filed"] and m["reported_diluted_eps"]==x["value"] and
                 m["price_date"]<=m["fiscal_period_end"]==x["end_date"] and
                 m["price_date"]<=m["disclosed_date"]<=cutoff and m["currency"]=="USD" and
                 m["price_basis"]=="issuer_reported_unadjusted_common_stock_close" and
                 m["close_price"]>0 and x["value"]>0,"retrospective market lineage")
            ordinary.append(x); counters["market_eps_exact_tuples"]+=1
            special.append("retrospective_not_point_in_time_price_original_rights_review")
        elif k=="actual_share_date_census":
            need(p["point_in_time_eligible_count"]==0,"unexpected price-eligible shares")
            special.append("actual_share_basis_unreconciled")
            counters["share_census_evidence"]+=1
        else:
            raise ValueError("unsupported evidence kind "+k)
        evidence[eid]=ordinary; specials[eid]=special
    flags=[]; used=set(); keys=set(); counts=collections.Counter(); available=set()
    for row in doc["rows"]:
        s=tuple(actual.slot(row)); need(s not in keys,"duplicate logical slot"); keys.add(s)
        need(row["cik"] in PILOT and row["as_of"]==cutoff,"slot issuer/cutoff")
        need(all(eid in evidence for eid in row["input_ids"]),"unresolved row evidence")
        if row["status"]!="available":
            need(row["value"] is None,"explicit hold has value");continue
        need(row["input_ids"] and isinstance(row["value"],(int,float)) and not isinstance(row["value"],bool) and math.isfinite(row["value"]),"invalid available row")
        available.add(s); matches=set(); reasons=set()
        for eid in row["input_ids"]:
            reasons.update(specials[eid])
            for x in evidence[eid]:
                need(x["cik"]==row["cik"],"cross-issuer selected tuple")
                k=annual.key(x["metric"],x,normalized=True)
                context=by_cik[row["cik"]]
                for gate in ("interim","annual_actual" if row["calculation"]=="actual" else "annual_comparison"):
                    if k in context[gate]:
                        h=context[gate][k];used.add(h)
                        vals={z:x[z] for z in ("accession","filed","form","value")}
                        matches.add((gate,h,eid,annual.canonical(vals)))
        if matches or reasons:
            counts.update({gate:1 for gate in {i[0] for i in matches}})
            if reasons: counts["specialized_source_review"]+=1
            flags.append({"slot":list(s),"witness_matches":[{"gate":g,"witness_id":h,"evidence_id":eid,"selected":json.loads(z)} for g,h,eid,z in sorted(matches)],"specialized_hold_reasons":sorted(reasons)})
    need(len(available)==doc["coverage"]["available"] and len(keys)==doc["coverage"]["metric_slots"],"denominator")
    need(len({tuple(f["slot"]) for f in flags})==len(flags),"duplicate flags")
    return {"schema_version":1,"status":"pilot_supplemental_hold_ledger_no_admission","artifact":verify.pin(path),
            "source_revision":doc["source_revision"],"source_pins":doc["source_pins"],"as_of":cutoff,
            "ciks":sorted(PILOT),"slots":len(keys),"available":len(available),"generator_holds":len(keys)-len(available),
            "distinct_additional_review_holds":len(flags),"distinct_vintage_only_or_overlapping_holds":sum(bool(f["witness_matches"]) for f in flags),
            "distinct_specialized_only_holds":sum(not f["witness_matches"] for f in flags),"counts_nonadditive":dict(counts),
            "exact_evidence_counts":dict(counters),"filed_displayed_row_witnesses":file_witness,
            "review_holds":flags,"referenced_witnesses":{h:witnesses[h] for h in sorted(used)},
            "limitations":["Exact pilot source tuple/market/filed-table pin validation, not arithmetic re-generation or original SEC authentication.",
                           "Different values are review signals, not a finding of filing error. Retrospective P/E and specialized source review holds are not vintage holds unless matched; no economic changes or admissions."]}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("artifact",type=Path);p.add_argument("--cache",type=Path,required=True);p.add_argument("--scripts",type=Path,required=True);x=p.parse_args()
    print(annual.canonical(review(x.artifact,x.cache,x.scripts)))
