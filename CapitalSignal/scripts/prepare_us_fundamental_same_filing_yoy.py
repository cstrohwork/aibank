#!/usr/bin/env python3
"""#227, no network or database: same-filing comparative growth from #533.
Read exact pinned statement handoffs and retained compact Companyfacts only.
"""
import argparse, collections, datetime as dt, gzip, hashlib, json, math
from pathlib import Path
import re

VERSION="cs227-same-filing-yoy-1.0.0"
ASOF="2026-12-28"
PARENT="272476120154c183048b381810b2f01acd28a367"
RECEIPT="2026-12-28-us-current-statement-outside-prior-290-368-receipt.json"
RECEIPT_SHA="79998e383dfa9b6c698528942d2b336dedeca649b9d69c5f40b401df9a7873eb"
METRICS=("revenue","gross_profit","operating_income","net_income","eps_diluted",
         "operating_cash_flow","capital_expenditure","depreciation_amortization")
FIELDS=("taxonomy","tag","unit","start","end","filed","accn","form","fy","fp","frame","val")
INPUT=("taxonomy","tag","unit","start_date","end_date","filed","accession","form","fiscal_year","fiscal_period","frame","value")

def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def sha(x):return hashlib.sha256(canonical(x)).hexdigest()
def pin(p):
 b=p.read_bytes();return dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),git_blob=hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest())
def need(ok,msg):
 if not ok:raise ValueError(msg)
def day(v):
 d=dt.date.fromisoformat(v);need(d.isoformat()==v,"date");return d
def finite(v):return type(v) in (float,int) and math.isfinite(v)
def key(f):return tuple((f.get(k) or "") if k in ("start","frame") else f.get(k) for k in FIELDS)
def ikey(i):return tuple(i.get(k) for k in INPUT)
def evidence_id(ev,kind,payload):
 obj={"kind":kind,"payload":payload};h=sha(obj);ev[h]=obj;return h
def duration(f):return (day(f["end"])-day(f["start"])).days+1
def compare_period(cur,prev,frequency):
 try:
  a,b=day(cur["start"]),day(cur["end"]);c,d=day(prev["start"]),day(prev["end"])
  lo,hi=(350,380) if frequency=="annual" else (66,111)
  return (lo<=duration(cur)<=hi and lo<=duration(prev)<=hi and
          357<=(a-c).days<=373 and 357<=(b-d).days<=373
          and abs(duration(cur)-duration(prev))<=7 and c<d<a<=b)
 except (KeyError,TypeError,ValueError):return False

def metric_row(cik,frequency,view,d,obs,facts,ev):
 metric=d["metric"];end=view["view"]["period_end"];anchor=view["fiscal_anchor_start"]
 row=dict(cik=cik,period_type=frequency,period_end=end,metric=metric,calculation="yoy",
          currency="USD",as_of=ASOF,formula_version=VERSION,value=None,status=None,
          unit=None,start_date=None,end_date=None,basis=None,method=None,input_ids=[])
 def hold(reason):row["status"]=reason;return row
 source_url=f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
 if obs is None:
  need(d["disposition"] in ("source_hold","review_hold"),"missing disposition")
  return hold("current_statement_"+d["reason"])
 need(d["disposition"]=="candidate","candidate disposition")
 row["input_ids"]=[evidence_id(ev,"normalized_observation",{"metric":metric,**obs})]
 if obs["method"] not in ("reported","reported_discrete") or len(obs["inputs"])!=1:
  return hold("current_not_direct_reported")
 i=obs["inputs"][0];unit="USD/shares" if metric=="eps_diluted" else "USD"
 need(i["cik"]==cik and i["metric"]==metric and i["source_url"]==source_url and i["taxonomy"]=="us-gaap" and i["unit"]==unit and obs["unit"]==unit and obs["value"]==i["value"] and finite(i["value"]),"current source identity")
 need(metric!="net_income" or i["tag"]=="NetIncomeLoss","earnings scope")
 need(re.fullmatch(r"\d{10}-\d{2}-\d{6}",i["accession"]) is not None and day(i["end_date"])<=day(i["filed"])<=day(ASOF),"source chronology")
 need(i["start_date"]==obs["start_date"]==anchor and i["end_date"]==obs["end_date"]==end,"anchor")
 forms=("10-K","10-K/A") if frequency=="annual" else ("10-Q","10-Q/A")
 fps=("FY",) if frequency=="annual" else ("Q1","Q2","Q3")
 need(i["form"] in forms and i["fiscal_period"] in fps,"current form")
 current=[f for f in facts if key(f)==ikey(i)]
 need(bool(current),"current input not source-witnessed")
 cur=current[0]
 same=[f for f in facts if all(f.get(k)==cur.get(k) for k in ("taxonomy","tag","unit","filed","accn","form","fy","fp"))]
 # Different frames for the same values are not economically different.
 # Do not select one of conflicting periods/values or mix filing vintages.
 prior=[f for f in same if finite(f.get("val")) and compare_period(cur,f,frequency)]
 choices=collections.defaultdict(list)
 for f in prior:choices[(f["start"],f["end"],f["val"])].append(f)
 if not choices:return hold("same_filing_comparable_prior_unavailable")
 if len(choices)!=1:return hold("same_filing_prior_ambiguous")
 p=min(next(iter(choices.values())),key=lambda f:str(f.get("frame") or ""))
 # Other facts in the same accession with identical economics but conflicting
 # primary filing metadata/source concept are not substituted.
 previous=dict(zip(INPUT,key(p)),cik=cik,metric=metric,source_url=source_url)
 prev_o=dict(value=p["val"],unit=unit,start_date=p["start"],end_date=p["end"],method="reported",inputs=[previous])
 row["input_ids"].append(evidence_id(ev,"normalized_observation",{"metric":metric,**prev_o}))
 if p["val"]==0:return hold("zero_growth_base")
 if p["val"]<0:
  return hold("sign_change_growth_basis" if cur["val"]>=0 else "negative_growth_basis")
 if cur["val"]<0:return hold("sign_change_growth_basis")
 result=cur["val"]/p["val"]-1
 if not finite(result):return hold("invalid_nonfinite_result")
 row.update(value=result,status="available",unit="ratio",start_date=cur["start"],end_date=cur["end"],
            basis=["comparable_periods",[metric,cur["tag"],unit]],method="reported_growth_not_organic")
 return row

def cohort(st,cache,desc):
 need(pin(st)=={k:desc[k] for k in ("bytes","sha256","git_blob")},"statement cohort pin")
 j=json.loads(st.read_bytes());need(j["as_of"]==ASOF and set(j["issuers"])==set(desc["ciks"]),"cohort roster")
 rows=[];ev={};pins={}
 for cik,u in sorted(j["issuers"].items()):
  p=cache/(cik+".json.gz");pins[cik]=pin(p);need(pins[cik]==u["source_pins"]["companyfacts"],"raw source pin")
  raw=json.loads(gzip.decompress(p.read_bytes()))
  need(raw["cik"]==cik and raw["source_url"]==f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json","raw identity")
  for f,pv in sorted(u["periods"].items()):
   need(f in ("annual","quarterly"),"frequency")
   ds={d["metric"]:d for d in pv["dispositions"]};obs={r["metric"]:r["observation"] for v in pv["view"]["statements"].values() for r in v}
   for m in METRICS:rows.append(metric_row(cik,f,pv,ds[m],obs[m],raw["fields"].get(m,[]),ev))
 need(len(rows)==len(j["issuers"])*2*len(METRICS),"slot denominator")
 counts=dict(collections.Counter(r["status"] for r in rows))
 return dict(schema_version=1,status="candidate_for_independent_review_not_production",as_of=ASOF,
             source_revision=PARENT,source_statement_pin=desc,source_pins=pins,catalog={"version":VERSION,"yoy":"same-accession direct reported current / comparable prior - 1; same native unit and measurement concept; no organic or independent split/restatement claim"},
             rows=rows,evidence=ev,coverage={"slots":len(rows),"status_counts":counts,"canonical_admitted":0},
             limitations=["Not independently accepted, no canonical or production writes; no prices or estimates. Same filing comparative only; missing/held source stays held. FY/quarter dates are source measurement dates, fiscal metadata describes submitting filing. Reported EPS comparative not an independent split-basis or share-class witness."])
def write(p,obj):p.write_bytes(canonical(obj)+b"\n");return {"path":p.name,**pin(p)}
def build(st,cache,out):
 need(pin(st/RECEIPT)["sha256"]==RECEIPT_SHA,"parent receipt")
 rec=json.loads((st/RECEIPT).read_bytes());need(not out.exists(),"immutable output exists");out.mkdir()
 all_ciks=set();total=collections.Counter();descs=[];ninputs=0
 for d in rec["cohorts"]:
  need(not all_ciks.intersection(d["ciks"]),"overlap");all_ciks.update(d["ciks"])
  c=cohort(st/d["path"],cache,d);total.update(c["coverage"]["status_counts"]);ninputs+=len(c["evidence"])
  index=d["path"].split("-")[-1].split(".")[0]
  descs.append({**write(out/f"2026-12-28-us-same-filing-yoy-{index}.json",c),"coverage":c["coverage"],"ciks":d["ciks"]})
 need(len(all_ciks)==308 and len(descs)==79 and sum(total.values())==4928,"scope conservation")
 return write(out/"2026-12-28-us-same-filing-yoy-receipt.json",dict(schema_version=1,catalog_version=VERSION,as_of=ASOF,
      parent=PARENT,parent_receipt_pin=pin(st/RECEIPT),lease_comments=[8148623041,8148623347,8148623661],
      candidate_issuer_denominator=len(all_ciks),approved_us_denominator=None,metric_slot_denominator=sum(total.values()),statuses=dict(total),
      structural_rejects=0,canonical_admitted=0,evidence_items=ninputs,cohorts=descs))
if __name__=="__main__":
 p=argparse.ArgumentParser(description=__doc__)
 for k in ("statements","cache","output"):p.add_argument("--"+k,type=Path,required=True)
 a=p.parse_args();print(build(a.statements,a.cache,a.output))
