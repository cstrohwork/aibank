#!/usr/bin/env python3
"""Cache-only #227 TTM bridge candidates, exact #533 annual and interim anchors.

No original filing acquisition or admission; only additive dollar measures.
FY + current YTD - prior YTD from the same interim filing, with a matching
earlier original/prior-filing witness. No EPS addition or implied shares.
"""
import argparse, collections, datetime as dt, gzip, json, re
from pathlib import Path
import prepare_us_fundamental_same_filing_yoy as core

VERSION="cs227-ttm-same-filing-ytd-bridge-1.0.0"
ASOF="2026-12-28"
PARENT="a2d8a1cd348bfaddb15cfc530f525a91d3b65e50"
SOURCE="272476120154c183048b381810b2f01acd28a367"
RECEIPT="2026-12-28-us-current-statement-outside-prior-290-368-receipt.json"
RECEIPT_SHA="79998e383dfa9b6c698528942d2b336dedeca649b9d69c5f40b401df9a7873eb"
ROSTER_SHA="c6f97be4d10abe836d91d38e0661d12913dba4e8d89d2856e8863da55a812131"
LEASE=[8153421919,8153422307,8153422868]
ADDITIVE=("revenue","gross_profit","operating_income","net_income","operating_cash_flow",
          "capital_expenditure","depreciation_amortization")
METRICS=ADDITIVE+("free_cash_flow","eps_diluted")
DAY=dt.timedelta(days=1)

def disposition(v,metric):
    d=[x for x in v["dispositions"] if x["metric"]==metric]
    o=[x["observation"] for z in v["view"]["statements"].values() for x in z if x["metric"]==metric]
    core.need(len(d)==len(o)==1,"exact statement slot")
    return d[0],o[0]

def valid_fact(f,cutoff):
    try:
        return (f["taxonomy"]=="us-gaap" and f["unit"]=="USD" and core.finite(f["val"])
          and re.fullmatch(r"\d{10}-\d{2}-\d{6}",f["accn"]) is not None
          and core.day(f["start"])<=core.day(f["end"])<=core.day(f["filed"])<=core.day(cutoff)
          and type(f["fy"]) is int)
    except (KeyError,TypeError,ValueError):return False

def direct(v,metric,facts,cik):
    d,o=disposition(v,metric)
    if d["disposition"]!="candidate" or not o:return None,"statement_"+str(d.get("reason") or "held")
    if o["method"] not in ("reported","reported_discrete") or len(o["inputs"])!=1:return None,"not_direct_reported"
    i=o["inputs"][0]
    core.need(i["cik"]==cik and i["metric"]==metric and i["source_url"]==f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json","source identity")
    core.need(o["value"]==i["value"] and o["unit"]==i["unit"]=="USD" and i["taxonomy"]=="us-gaap","source economics")
    core.need(i["start_date"]==o["start_date"]==v["fiscal_anchor_start"] and i["end_date"]==o["end_date"]==v["view"]["period_end"],"source period")
    matches=[f for f in facts if core.key(f)==core.ikey(i) and valid_fact(f,ASOF)]
    core.need(bool(matches),"missing direct source witness")
    return matches[0],None

def same_concept(a,b):
    return all(a.get(k)==b.get(k) for k in ("taxonomy","tag","unit"))

def same_filing(a,b):
    return all(a.get(k)==b.get(k) for k in ("accn","filed","form","fy","fp"))

def choose(facts):
    # Equal literal measurements at different frames do not conflict. Keep a
    # deterministic exact source record; distinct economic values are ambiguous.
    if not facts:return None,"missing"
    if len({(x["start"],x["end"],x["val"]) for x in facts})!=1:return None,"ambiguous"
    return min(facts,key=lambda x:(x["filed"],x["accn"],str(x.get("frame") or ""))),None

def anchors(a,q):
    if a is None or q is None:return None,"fiscal_revenue_anchor_unavailable"
    if a["form"] not in ("10-K","10-K/A") or a["fp"]!="FY" or q["form"] not in ("10-Q","10-Q/A") or q["fp"] not in ("Q1","Q2","Q3"):return None,"anchor_form"
    if not same_concept(a,q) or q["fy"]!=a["fy"]+1:return None,"anchor_fiscal_or_concept_change"
    A,B,C,D=map(core.day,(a["start"],a["end"],q["start"],q["end"]))
    start=B+DAY
    lo,hi={"Q1":(66,111),"Q2":(155,199),"Q3":(245,290)}[q["fp"]]
    if not (350<=core.duration(a)<=380 and 66<=core.duration(q)<=111 and lo<=(D-start).days+1<=hi and start<=C<=D and (q["fp"]!="Q1" or C==start) and B<D and core.day(a["filed"])<=core.day(q["filed"])):
        return None,"noncontiguous_fiscal_annual_interim"
    return dict(annual=a,quarter=q,annual_start=A,annual_end=B,current_start=start,current_end=D,lo=lo,hi=hi),None

def bridge(metric, annual, facts, anchor):
    a=anchor["annual"];q=anchor["quarter"]; A,B,C,D=map(anchor.get,("annual_start","annual_end","current_start","current_end"))
    if not same_filing(annual,a):return None,"annual_source_not_same_filing_as_fiscal_anchor"
    if metric=="net_income" and annual["tag"]!="NetIncomeLoss":return None,"unsupported_earnings_scope"
    eligible=[f for f in facts if valid_fact(f,ASOF) and same_concept(f,annual)]
    # A conflicting eligible later annual vintage means this bridge is not
    # established merely by arithmetic. Preserve instead of choosing a value.
    conflict=[f for f in eligible if f["form"] in ("10-K","10-K/A") and f["start"]==annual["start"] and f["end"]==annual["end"] and f["val"]!=annual["val"]]
    if conflict:return dict(operands=[annual]+conflict),"annual_vintage_conflict"
    same=[f for f in eligible if same_filing(f,q)]
    cur,why=choose([f for f in same if f["start"]==C.isoformat() and f["end"]==D.isoformat()])
    if why:return dict(operands=[annual]),"current_ytd_"+why
    prior,why=choose([f for f in same if f["start"]==A.isoformat() and core.day(f["end"])<=B and anchor["lo"]<=core.duration(f)<=anchor["hi"]
                      and 357<=(D-core.day(f["end"])).days<=373 and abs(core.duration(f)-core.duration(cur))<=7])
    if why:return dict(operands=[annual,cur]),"same_filing_prior_ytd_"+why
    E=core.day(prior["end"]);T=E+DAY
    if not (A<=E<B<C<=D and 350<=(D-T).days+1<=380 and 357<=(C-A).days<=373):
        return dict(operands=[annual,cur,prior]),"ttm_period_not_comparable"
    # Exact prior fiscal YTD originally disclosed before the annual filing.
    # If any eligible earlier same-context original differs, hold the bridge.
    originals=[f for f in eligible if f["start"]==prior["start"] and f["end"]==prior["end"] and f["form"] in ("10-Q","10-Q/A") and f["fp"]==q["fp"] and f["fy"]==a["fy"] and core.day(f["filed"])<=core.day(a["filed"])]
    orig,why=choose(originals)
    if why:return dict(operands=[annual,cur,prior]+originals),"prior_original_ytd_"+why
    if orig["val"]!=prior["val"]:return dict(operands=[annual,cur,prior,orig]),"prior_comparative_value_changed"
    # Cash purchases are positive-disclosed outflows. Never flip a mis-signed input.
    value=annual["val"]+cur["val"]-prior["val"]
    if not core.finite(value):return None,"nonfinite_bridge"
    if metric=="capital_expenditure" and min(annual["val"],cur["val"],prior["val"],value)<0:return None,"capex_sign_or_scope"
    return dict(value=value,start_date=T.isoformat(),end_date=D.isoformat(),operands=[annual,cur,prior,orig]),None

def source_evidence(ev,cik,m,f):
    i=dict(zip(core.INPUT,core.key(f)),cik=cik,metric=m,source_url=f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json")
    ob=dict(metric=m,value=f["val"],unit=f["unit"],start_date=f["start"],end_date=f["end"],method="reported",inputs=[i])
    return core.evidence_id(ev,"normalized_observation",ob)

def issuer(cik,u,raw,ev):
    annual=u["periods"]["annual"];quarter=u["periods"]["quarterly"]
    a,_=direct(annual,"revenue",raw["fields"].get("revenue",[]),cik)
    q,_=direct(quarter,"revenue",raw["fields"].get("revenue",[]),cik)
    anchor,anchor_hold=anchors(a,q)
    done={};rows=[];anchors_ids=[]
    for f in (a,q):
        if f:anchors_ids.append(source_evidence(ev,cik,"revenue",f))
    def row(m):
        # Keep cutoff and the stated intended end even when a metric is held.
        return dict(cik=cik,period_type="ttm",period_end=quarter["view"]["period_end"],metric=m,calculation="actual",
                    currency="USD",as_of=ASOF,formula_version=VERSION,value=None,status=None,unit=None,start_date=None,end_date=None,
                    basis=None,method=None,input_ids=list(anchors_ids))
    for m in ADDITIVE:
        r=row(m);f,hold=direct(annual,m,raw["fields"].get(m,[]),cik)
        if anchor_hold:r["status"]=anchor_hold
        elif hold:r["status"]=hold
        else:
            result,why=bridge(m,f,raw["fields"].get(m,[]),anchor)
            if why:
                r["status"]=why
                if result:
                    r["input_ids"]=[source_evidence(ev,cik,m,x) for x in result["operands"]]+anchors_ids
                    r["basis"]=["held_source_witnesses_not_arithmetic"]
            else:
                done[m]=result
                ids=[source_evidence(ev,cik,m,x) for x in result["operands"]]
                r.update(value=result["value"],status="available",unit="USD",start_date=result["start_date"],end_date=result["end_date"],
                         input_ids=ids+anchors_ids,basis=["annual","current_ytd","same_filing_prior_ytd","prior_original_ytd_witness","annual_revenue_anchor","quarter_revenue_anchor"],
                         method="annual_plus_current_ytd_minus_prior_ytd")
        rows.append(r)
    r=row("free_cash_flow")
    if not all(m in done for m in ("operating_cash_flow","capital_expenditure")):r["status"]="fcf_component_held"
    else:
        x,y=(done[m] for m in ("operating_cash_flow","capital_expenditure"))
        if (x["start_date"],x["end_date"])!=(y["start_date"],y["end_date"]) or not all(same_filing(f,g) and (f["start"],f["end"])==(g["start"],g["end"]) for f,g in zip(x["operands"],y["operands"],strict=True)):
            r["status"]="fcf_component_period_or_vintage_mismatch"
        else:
            value=x["value"]-y["value"]
            if not core.finite(value):r["status"]="nonfinite_fcf"
            else:
                r.update(value=value,status="available",unit="USD",start_date=x["start_date"],end_date=x["end_date"],
                  input_ids=[source_evidence(ev,cik,m,f) for m,z in (("operating_cash_flow",x),("capital_expenditure",y)) for f in z["operands"]]+anchors_ids,
                  basis=["ttm_operating_cash_flow_minus_positive_purchases_of_ppe"],method="ttm_free_cash_flow")
    rows.append(r)
    r=row("eps_diluted");r["status"]="eps_nonadditive_split_share_basis_not_established";rows.append(r)
    return rows

def cohort(st,cache,d):
    core.need(core.pin(st)=={k:d[k] for k in ("bytes","sha256","git_blob")},"statement pin")
    j=json.loads(st.read_bytes());core.need(j["as_of"]==ASOF and set(j["issuers"])==set(d["ciks"]),"statement scope")
    rows=[];ev={};pins={}
    for cik,u in sorted(j["issuers"].items()):
        p=cache/(cik+".json.gz");pins[cik]=core.pin(p)
        core.need(pins[cik]==u["source_pins"]["companyfacts"],"raw pin")
        raw=json.loads(gzip.decompress(p.read_bytes()))
        core.need(raw["cik"]==cik and raw["source_url"]==f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json","raw identity")
        rows.extend(issuer(cik,u,raw,ev))
    core.need(len(rows)==len(j["issuers"])*len(METRICS),"cohort denominator")
    return dict(schema_version=1,status="candidate_for_independent_review_not_production",as_of=ASOF,source_revision=SOURCE,source_statement_pin=d,
            source_pins=pins,catalog={"version":VERSION,"ttm":"FY+same accession current YTD-prior YTD; prior original same-value witness; exact native USD concept and fiscal anchor; actual (not organic); EPS held"},
            rows=rows,evidence=ev,coverage={"slots":len(rows),"status_counts":dict(collections.Counter(r["status"] for r in rows)),"canonical_admitted":0},
            limitations=["Retained compact actual source only; original filing and independent canonical/release gates remain. No prices, consensus or estimates; no annual-only proxy or sum of EPS. Negative actual cash flow/earnings is not growth."])

def build(statements,cache,out):
    path=statements/RECEIPT
    core.need(core.pin(path)["sha256"]==RECEIPT_SHA,"source receipt pin")
    rec=json.loads(path.read_bytes())
    ds=[d for d in rec["cohorts"] if 290<=int(d["path"].split("-")[-1].split(".")[0])<=309]
    ids=[c for d in ds for c in d["ciks"]]
    import hashlib
    core.need(len(ds)==20 and len(ids)==len(set(ids))==79 and hashlib.sha256(("\n".join(sorted(ids))+"\n").encode()).hexdigest()==ROSTER_SHA,"exact scope roster")
    core.need(not out.exists(),"immutable output exists");out.mkdir()
    allcounts=collections.Counter();metrics=collections.Counter();valid=set();pins=[];evn=0
    for d in ds:
        c=cohort(statements/d["path"],cache,d)
        allcounts.update(c["coverage"]["status_counts"]);evn+=len(c["evidence"])
        for r in c["rows"]:
            if r["status"]=="available":metrics[r["metric"]]+=1;valid.add(r["cik"])
        index=d["path"].split("-")[-1].split(".")[0]
        pins.append({**core.write(out/f"2026-12-28-us-ttm-bridge-{index}.json",c),"coverage":c["coverage"],"ciks":d["ciks"]})
    core.need(sum(allcounts.values())==79*len(METRICS) and sum(metrics.values())==allcounts["available"],"slot conservation")
    return core.write(out/"2026-12-28-us-ttm-bridge-290-309-receipt.json",dict(schema_version=1,catalog_version=VERSION,as_of=ASOF,parent=PARENT,source_revision=SOURCE,source_receipt_pin=core.pin(path),lease_comments=LEASE,roster_sha256=ROSTER_SHA,candidate_issuer_denominator=79,approved_us_denominator=None,metric_slot_denominator=sum(allcounts.values()),status_counts=dict(allcounts),available_by_metric=dict(metrics),issuers_with_any_available=len(valid),evidence_items=evn,structural_rejects=0,canonical_admitted=0,cohorts=pins))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("statements","cache","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();print(build(a.statements,a.cache,a.output))
