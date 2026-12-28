#!/usr/bin/env python3
"""#227 bounded TTM preparation using existing #541 source-verified formula,
actual retained #528/#530 statement cohorts only. No network, canonical or serving writes.
"""
import argparse, collections, hashlib, json
from pathlib import Path
from unittest.mock import patch
import prepare_us_fundamental_ttm_bridge_290_309 as bridge
core=bridge.core
PARENT="611d955aae1bb1cdd531ee1966d1e8bf14e1f702"
MAIN="1b9c6924e2a610a6d7fec365947ac4e16151a1ac"
REGISTRY="3a2413b70630d63d7a0e5d320476b12a72cb7a5d"
LEASE=[8158404860,8158405223,8158405664]
HELPERS={"prepare_us_fundamental_ttm_bridge_290_309.py":"ff6d4720effaf79125a2939ef32618529da0b78f",
         "prepare_us_fundamental_same_filing_yoy.py":"694b345f699185bed371319f7939cb032e4a4197"}
SOURCE=(
    (200,239,158,"380c944053f627d2d71e67618a7ad4dfe14a9320","d30fc1a836d527d5f7471ba0c6afd14882fbafa44d460af018fd9bb5a067e8e4","329b3e99845ca1f707a468db9a35bd996c3bfadc","a35a1d6c09fa456dbd679687ce742ba9473195a192fab492d1fb2d80b891649d"),
    (240,289,198,"48894f10a6ad3c89b00138b19a7ddafae50846bf","92a05b2f6fdd8ba9b4adb1af1d0d0b6e0e65733d74c5f3eed63c38bd8e380053","74d5209a83fa74bd818f2940097d188ba86ea99d","980a1246bb7dbd26ab97a15085cb986edc870a52203290bf578ecabff2e6e3cf"),
)
PREV=(
 ("2026-12-28-us-ttm-bridge-290-309-receipt.json","84f90653b587008e587f910d29ba928bb6a093f2007672308fe5ddaf73646e28","862453c62475068242a004b20e366517e07d4431",79),
 ("2026-12-28-us-ttm-bridge-310-368-receipt.json","c2c6da1d1f87b9551622fab8d7d2b15588de89df0526008f6b68e3fd08333a1f","5833236d8f7ebef72edc0b42e7056de95475920c",229),
)
YOY=(
 ("2026-12-28-us-same-filing-yoy-200-289-receipt.json","d36239dee3b791c674299af8994ef694714443b0c92edac4c8cf4079aec9116b","f6d7c1b83e4deab012d957036eda48d4b944bf06",356),
 ("2026-12-28-us-same-filing-yoy-113-199-receipt.json","fe5ae1c057155e97c8340b2583563304e67a8ac82a4a80f6940efa32fa791cce","105dbd88661e7e892873e262e0581fd9a4ed0263",337),
)
ROSTER_SHA="12318488f946e9084623a9f2ce8da690216a9bba97c002d43bcccd813fb2550a"
COMBINED_SHA="4beb40d57f0bd795f94696cf08286e666088044d8d0ee091ea7c52d88268ccc5"
TOTAL_SHA="d3df69c0a544dc461814dad813a5bf5cbca75bb548a8d3f7b2a7784dc1f37a62"
PRIOR_FULL_SHA="fe2b0b94d9624384c8e0fdbee9222282f512b1a6211b9ebfa7341a4d5407e2e1"
RECEIPT="2026-12-28-us-ttm-bridge-200-289-receipt.json"

def roster_sha(ids):return hashlib.sha256(("\n".join(sorted(ids))+"\n").encode()).hexdigest()
def exact(p,sha,git):
    pin=core.pin(p);core.need((pin["sha256"],pin["git_blob"])==(sha,git),"receipt pin:"+p.name)
    return json.loads(p.read_bytes()),pin
def roster(r,n):
    ids=[c for p in r["cohorts"] for c in p["ciks"]]
    core.need(len(ids)==len(set(ids))==n,"source roster cardinality")
    return set(ids)
def index(d):return int(d["path"].split("-")[-1].split(".")[0])
def select(srcs,prevs,yoys):
    new=set()
    for r,s in zip(srcs,SOURCE,strict=True):
        lo,hi,n,rev,sha,git,roster_pin=s
        ids=roster(r,n)
        core.need(r["as_of"]==bridge.ASOF and roster_sha(ids)==roster_pin,"source roster/date")
        core.need(sorted(index(d) for d in r["cohorts"])==list(range(lo,hi+1)),"exact source index range")
        core.need(not new&ids,"source overlap");new|=ids
        # #537 is the exact prior same-filing growth scope, not additional issuers.
        actual={index(d):set(d["ciks"]) for d in r["cohorts"]}
        y={index(d):set(d["ciks"]) for d in yoys[0]["cohorts"] if lo<=index(d)<=hi}
        core.need(actual==y and all(d["source_revision"]==rev for d in yoys[0]["cohorts"] if lo<=index(d)<=hi),"prior growth scope/source mismatch")
    core.need(len(new)==356 and roster_sha(new)==ROSTER_SHA and new==roster(yoys[0],356),"new exact roster")
    prior=set()
    for p,s in zip(prevs,PREV,strict=True):
        ids=roster(p,s[3]);core.need(not ids&(new|prior),"previous TTM roster overlap");prior|=ids
    core.need(len(prior)==308 and roster_sha(prior)==PRIOR_FULL_SHA,"prior full roster")
    remaining=roster(yoys[1],337)
    core.need(not remaining&(new|prior),"unscreened roster overlap")
    core.need(len(new|prior|remaining)==1001 and roster_sha(new|prior|remaining)==TOTAL_SHA and yoys[1]["full_roster_sha256"]==TOTAL_SHA,"full bounded narrow roster")
    core.need(roster_sha(new|prior)==COMBINED_SHA,"combined roster")
    return new,prior,remaining

def build(statements,cache,prior,yoy,out):
    for mod in (bridge,core):
        p=Path(mod.__file__);core.need(core.pin(p)["git_blob"]==HELPERS[p.name],"formula helper pin")
    srcs=[];srcpins=[]
    for d,s in zip(statements,SOURCE,strict=True):
        lo,hi,n,rev,sha,git,_=s
        r,pin=exact(d/f"2026-12-28-us-current-statement-outside-prior-{lo}-{hi}-receipt.json",sha,git)
        srcs.append(r);srcpins.append(dict(scope=f"{lo}-{hi}",revision=rev,**pin))
    prev=[];ppins=[]
    for d,s in zip(prior,PREV,strict=True):
        r,pin=exact(d/s[0],s[1],s[2]);prev.append(r);ppins.append(dict(path=s[0],**pin))
    yr=[];ypins=[]
    for d,s in zip(yoy,YOY,strict=True):
        r,pin=exact(d/s[0],s[1],s[2]);yr.append(r);ypins.append(dict(path=s[0],**pin))
    new,old,remaining=select(srcs,prev,yr)
    core.need(not out.exists(),"immutable output exists");out.mkdir()
    allcounts=collections.Counter();metrics=collections.Counter();valid=set();pins=[];evn=0
    for d,ca,r,s in zip(statements,cache,srcs,SOURCE,strict=True):
        revision=s[3]
        # Unchanged formula helper records source revision in output; only this
        # metadata parameter is scoped here. All fiscal / evidence gates persist.
        with patch.object(bridge,"SOURCE",revision):
            for src in r["cohorts"]:
                x=bridge.cohort(d/src["path"],ca,src)
                core.need(x["source_revision"]==revision,"source revision provenance")
                allcounts.update(x["coverage"]["status_counts"]);evn+=len(x["evidence"])
                for row in x["rows"]:
                    if row["status"]=="available":metrics[row["metric"]]+=1;valid.add(row["cik"])
                pins.append({**core.write(out/f"2026-12-28-us-ttm-bridge-{index(src)}.json",x),"coverage":x["coverage"],"ciks":src["ciks"],"source_revision":revision})
    core.need(len(pins)==90 and sum(allcounts.values())==len(new)*len(bridge.METRICS) and sum(metrics.values())==allcounts["available"],"slot conservation")
    combined=collections.Counter()
    for p in prev:combined.update(p["status_counts"])
    combined.update(allcounts)
    core.need(sum(combined.values())==len(new|old)*len(bridge.METRICS),"combined slot conservation")
    return core.write(out/RECEIPT,dict(schema_version=1,catalog_version=bridge.VERSION,as_of=bridge.ASOF,parent=PARENT,current_main=MAIN,registry=REGISTRY,source_receipts=srcpins,
        prior_ttm_receipts=ppins,yoy_receipts=ypins,helper_git_pins=HELPERS,lease_comments=LEASE,roster_sha256=ROSTER_SHA,candidate_issuer_denominator=len(new),approved_us_denominator=None,
        metric_slot_denominator=sum(allcounts.values()),status_counts=dict(allcounts),available_by_metric=dict(metrics),issuers_with_any_available=len(valid),evidence_items=evn,
        structural_rejects=0,canonical_admitted=0,source_acquisition_requests=0,cohorts=pins,combined_bounded_ttm_issuers=len(new|old),
        combined_bounded_ttm_status_counts=dict(combined),combined_bounded_ttm_roster_sha256=COMBINED_SHA,remaining_narrow_yoy_issuers=len(remaining),full_bounded_narrow_roster_sha256=TOTAL_SHA))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("statements","cache","prior","yoy"):p.add_argument("--"+k,type=Path,nargs=2,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();print(build(a.statements,a.cache,a.prior,a.yoy,a.output))
