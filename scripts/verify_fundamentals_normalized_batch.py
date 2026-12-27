#!/usr/bin/env python3
"""Read-only #227 normalized batch replay receipt. No acquisition/admission."""
import argparse
import collections
import copy
import datetime as dt
import gzip
import hashlib
import json
import math
import tempfile
from pathlib import Path

MARGINS = {"gross_margin":"gross_profit", "operating_margin":"operating_income",
           "net_margin":"net_income", "fcf_margin":"free_cash_flow"}
COMPONENTS = {"free_cash_flow":("operating_cash_flow","capital_expenditure","-"),
              "operating_income_plus_da_proxy":("operating_income","depreciation_amortization","+"),
              **{m:(n,"revenue","/") for m,n in MARGINS.items()}}

def require(cond, message):
    if not cond:
        raise ValueError(message)

def pin(path):
    b = path.read_bytes()
    return {"path":path.name,"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest(),
            "git_blob":hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()}

def day(s):
    return dt.date.fromisoformat(s)

def near(a,b):
    return math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-10)

def validate(path, cache, scripts):
    batch = json.loads(path.read_bytes())
    require(batch["catalog"]["version"] in ("cs227-actual-metric-batch-1.0.0","cs227-actual-metric-batch-1.1.0"),"unexpected catalog")
    strict=batch["catalog"]["version"].endswith("1.1.0")
    anchors={}
    asof = batch["as_of"]
    require(batch["market_input_pin"]==pin(cache/"market_inputs.json"),"market pin mismatch")
    for n,p in batch["normalizer_pins"].items():
        require(p==pin(scripts/n),"normalizer pin mismatch: "+n)
    sources = {}
    def source_key(metric,r):
        return (metric,r["taxonomy"],r["tag"],r["unit"],r.get("start") or "",
                r["end"],r["filed"],r["accn"],r["form"],r.get("fy"),r.get("fp") or "",
                r.get("frame") or "",r["val"])
    for cik,p in batch["source_pins"].items():
        source = cache/"companyfacts"/(cik+".json.gz")
        require(p["companyfacts"]==pin(source),"companyfacts mismatch: "+cik)
        require(p["filed_statements"] is None,"this verifier only accepts cache-only cohorts")
        d=json.loads(gzip.decompress(source.read_bytes()))
        require(d["cik"]==cik and d["source_url"]=="https://data.sec.gov/api/xbrl/companyfacts/CIK"+cik+".json","issuer source mismatch")
        sources[cik]={source_key(m,f) for m,fs in d["fields"].items() for f in fs}
        if strict:
            by_end=collections.defaultdict(set)
            for r in d["fields"].get("revenue",[]):
                start,end,filed=r.get("start"),r["end"],r["filed"]
                if (start and r["taxonomy"]=="us-gaap" and r["unit"]=="USD"
                    and r["form"] in ("10-K","10-K/A") and r.get("fp")=="FY"
                    and start<=end<=filed<=asof and 350<=(day(end)-day(start)).days+1<=380):
                    by_end[end].add(start)
            anchors[cik]={end:next(iter(starts)) for end,starts in by_end.items() if len(starts)==1}
            coverage=batch["issuers"][cik]["coverage"]
            require(anchors[cik]==coverage["annual_anchor_start_by_end"],"fiscal anchor census mismatch")
            require(coverage["annual"]["latest"]==max(anchors[cik],default=None),"latest fiscal year anchor mismatch")
    ev = batch["evidence"]
    references=0
    evid_math=0
    for k,e in ev.items():
        digest=hashlib.sha256(json.dumps(e,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
        require(k==digest,"evidence hash")
        p=e["payload"]
        is_ytd=e["kind"]=="same_filing_comparative_ytd"
        require(is_ytd or e["kind"]=="normalized_observation","unsupported evidence kind")
        inputs=[p["current"],p["prior"]] if is_ytd else p["inputs"]
        for i in inputs:
            raw={"taxonomy":i["taxonomy"],"tag":i["tag"],"unit":i["unit"],"start":i["start_date"],
                 "end":i["end_date"],"filed":i["filed"],"accn":i["accession"],"form":i["form"],
                 "fy":i["fiscal_year"],"fp":i["fiscal_period"],"frame":i["frame"],"val":i["value"]}
            require(i["source_url"]=="https://data.sec.gov/api/xbrl/companyfacts/CIK"+i["cik"]+".json","evidence URL")
            require(source_key(i["metric"],raw) in sources[i["cik"]],"input not in exact cache: "+k)
            require(i["end_date"]<=i["filed"]<=asof,"input chronology")
            references+=1
        if is_ytd:
            a,b=inputs
            require(a["accession"]==b["accession"] and a["filed"]==b["filed"] and
                    a["tag"]==b["tag"] and a["unit"]==b["unit"],"YTD comparative vintage")
        elif p["method"]=="cumulative_difference":
            require(len(inputs)==2,"difference input count")
            require(near(p["value"],inputs[0]["value"]-inputs[1]["value"]),"difference arithmetic")
            evid_math+=1
        elif p["method"] in ("reported","reported_discrete"):
            require(len(inputs)==1 and near(p["value"],inputs[0]["value"]),"direct evidence arithmetic")
            evid_math+=1
    # Reconstruct the value represented by a group of evidence references for
    # a *single* period. The group can contain component chains and a FY/YTD
    # bridge. Never assume a prior/current value from its ticker or a price.
    def value(m, ids):
        if m in COMPONENTS:
            a,b,op=COMPONENTS[m]
            # FCF and proxy have disjoint raw inputs. FCF margin has three
            # components, so select the complete numerator chain.
            a_metrics={a} if a not in COMPONENTS else set(COMPONENTS[a][:2])
            ar=[k for k in ids if ev[k]["payload"]["metric"] in a_metrics]
            br=[k for k in ids if ev[k]["payload"]["metric"]==b]
            require(len(ar)+len(br)==len(ids),"unexpected component evidence")
            av,bv=value(a,ar),value(b,br)
            if op=="/":
                require(bv>0,"nonpositive denominator")
                return av/bv
            return av-bv if op=="-" else av+bv
        ps=[ev[k]["payload"] for k in ids]
        require(ps and all(p["metric"]==m for p in ps),"missing/wrong raw metric inputs")
        ytd=[p for k,p in zip(ids,ps) if ev[k]["kind"]=="same_filing_comparative_ytd"]
        norms=[p for k,p in zip(ids,ps) if ev[k]["kind"]=="normalized_observation"]
        if ytd:
            require(len(ytd)==1 and len(norms)==1,"invalid bridge")
            y=ytd[0]
            require(day(norms[0]["end_date"])+dt.timedelta(days=1)==day(y["current"]["start_date"]) and
                    norms[0]["start_date"]==y["prior"]["start_date"],"bridge periods")
            return norms[0]["value"]+y["current"]["value"]-y["prior"]["value"]
        require(len(norms) in (1,4),"expected one observation or four quarters")
        if len(norms)==4:
            for current,prior in zip(norms,norms[1:]):
                require(day(prior["end_date"])+dt.timedelta(days=1)==day(current["start_date"]),"noncontiguous quarters")
        return sum(p["value"] for p in norms)
    rows=batch["rows"]
    actual={(r["cik"],r["period_type"],r["period_end"],r["metric"]):r for r in rows if r["calculation"]=="actual"}
    seen=set(); count=collections.Counter(); formula=collections.Counter()
    for r in rows:
        key=tuple(r[k] for k in ("cik","period_type","period_end","metric"))
        full=key+(r["calculation"],r["as_of"])
        require(full not in seen,"duplicate row");seen.add(full)
        require(r["currency"]=="USD" and r["as_of"]==asof and r["formula_version"]==batch["catalog"]["version"],"row basis")
        require(all(k in ev for k in r["input_ids"]),"unresolved evidence")
        count[r["status"]]+=1
        if r["status"]!="available":
            require(r["value"] is None,"held row has value")
            continue
        require(r["value"] is not None and math.isfinite(r["value"]) and r["input_ids"],"missing actual")
        require(r["calculation"] not in ("historical_fiscal_pe","point_in_time_valuation"),"pricing must be separately reviewed")
        require(r["metric"]!="ebitda","EBITDA unavailable")
        ids=r["input_ids"]
        if strict:
            if r["period_type"]=="annual":
                require(r["period_end"]==max(anchors[r["cik"]],default=None) and
                        anchors[r["cik"]].get(r["period_end"])==r["start_date"],"unanchored annual row")
            for ident in ids:
                p=ev[ident]["payload"]
                if ev[ident]["kind"]=="normalized_observation" and 350<=(day(p["end_date"])-day(p["start_date"])).days+1<=380:
                    require(anchors[r["cik"]].get(p["end_date"])==p["start_date"],"unanchored FY evidence")
        if r["calculation"]=="actual":
            v=value(r["metric"],ids)
        else:
            a=actual[key]
            n=len(a["input_ids"])
            require(a["status"]=="available" and ids[:n]==a["input_ids"] and len(ids)>n,"comparison lineage")
            av,bv=value(r["metric"],ids[:n]),value(r["metric"],ids[n:])
            if r["metric"] in MARGINS:
                require(r["unit"]=="percentage_points","margin delta unit")
                v=100*(av-bv)
            else:
                require(av>=0 and bv>0,"invalid growth basis")
                h={"cagr_3y":3,"cagr_5y":5}.get(r["calculation"],1)
                require(h==1 or av>0,"invalid CAGR endpoint")
                v=(av/bv)**(1/h)-1
        require(near(v,r["value"]),f"calculation mismatch {full}: {v} != {r['value']}")
        formula[r["calculation"]]+=1
    require(dict(count)==batch["coverage"]["status_counts"],"status denominator mismatch")
    require(count["available"]==batch["coverage"]["available"] and len(rows)==batch["coverage"]["metric_slots"],"coverage totals")
    require(set(ev)=={k for r in rows for k in r["input_ids"]},"unreferenced evidence")
    return {"artifact":pin(path),"issuer_count":len(sources),"metric_slots":len(rows),"available":count["available"],
            "held":len(rows)-count["available"],"evidence_objects":len(ev),"exact_input_references":references,
            "normalized_evidence_arithmetic_checks":evid_math,"calculated_rows_checked":dict(formula),
            "limitations":"Local source-byte and formula verification only; original filing, scope/restatements, source licences, and production admission remain for #84 and independent QA."}

def negative_checks(path,cache,scripts):
    base=json.loads(path.read_bytes())
    r=copy.deepcopy(base)
    v=next(z for z in r["rows"] if z["status"]=="available")
    v["value"] += max(1,abs(v["value"])*1e-6)
    cases=[("calculation mismatch",r)]
    r=copy.deepcopy(base)
    next(z for z in r["rows"] if z["status"]!="available")["value"]=0
    cases.append(("held row has value",r))
    r=copy.deepcopy(base)
    k=next(k for k,e in r["evidence"].items() if e["kind"]=="normalized_observation" and e["payload"]["inputs"])
    e=r["evidence"].pop(k)
    e["payload"]["inputs"][0]["value"]+=1
    new=hashlib.sha256(json.dumps(e,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    r["evidence"][new]=e
    for row in r["rows"]:
        row["input_ids"]=[new if i==k else i for i in row["input_ids"]]
    cases.append(("input not in exact cache",r))
    if base["catalog"]["version"].endswith("1.1.0"):
        r=copy.deepcopy(base)
        cik=next(iter(r["issuers"]))
        a=r["issuers"][cik]["coverage"]["annual_anchor_start_by_end"]
        a.pop(next(iter(a)))
        cases.append(("fiscal anchor census mismatch",r))
        r=copy.deepcopy(base)
        row=next(z for z in r["rows"] if z["period_type"]=="annual" and z["status"]=="available" and z["calculation"]=="actual")
        row["start_date"]="1900-01-01"
        cases.append(("unanchored annual row",r))
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/"bad.json"
        for expected,doc in cases:
            path.write_text(json.dumps(doc))
            try:
                validate(path,cache,scripts)
            except ValueError as e:
                require(expected in str(e),"unexpected rejection: "+str(e))
            else:
                raise ValueError("mutated artifact not rejected")
    return len(cases)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("artifact",type=Path,nargs="+")
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--scripts",type=Path,required=True)
    p.add_argument("--negative-checks",action="store_true")
    a=p.parse_args()
    result=[validate(x,a.cache,a.scripts) for x in a.artifact]
    if a.negative_checks:
        for r,x in zip(result,a.artifact):
            r["negative_checks_passed"]=negative_checks(x,a.cache,a.scripts)
    print(json.dumps(result,sort_keys=True,indent=2))
