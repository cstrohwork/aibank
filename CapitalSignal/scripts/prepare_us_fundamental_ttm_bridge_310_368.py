#!/usr/bin/env python3
"""#227 cache-only companion: remaining #533 cohorts 310-368, verified #541 formula."""
import argparse, collections, hashlib, json
from pathlib import Path
import prepare_us_fundamental_ttm_bridge_290_309 as bridge
core=bridge.core
PARENT="15615d66bbc878d7f7f5f6ac6ca8142b6633e38f"
CURRENT_MAIN="c2118ce4898d5036c9ebc77679558c722135f819"
REGISTRY="ba4f157c33d0f8708205bbf1a060cb9673170db2"
LEASE=[8155067101,8155067558,8155067989]
ROSTER_SHA="4fb73e44f97ac10552d9d8fb266ba6c75bfb8cb11bb2368772b68937e457904a"
PRIOR_RECEIPT="2026-12-28-us-ttm-bridge-290-309-receipt.json"
PRIOR_SHA="84f90653b587008e587f910d29ba928bb6a093f2007672308fe5ddaf73646e28"
HELPERS={"prepare_us_fundamental_ttm_bridge_290_309.py":"ff6d4720effaf79125a2939ef32618529da0b78f",
         "prepare_us_fundamental_same_filing_yoy.py":"694b345f699185bed371319f7939cb032e4a4197"}
def roster_sha(ids):
    return hashlib.sha256(("\n".join(sorted(ids))+"\n").encode()).hexdigest()

def select(rec,prev):
    ds=[d for d in rec["cohorts"] if 310<=int(d["path"].split("-")[-1].split(".")[0])<=368]
    ids=[c for d in ds for c in d["ciks"]]
    old=[c for d in prev["cohorts"] for c in d["ciks"]]
    core.need(len(ds)==59 and len(ids)==len(set(ids))==229 and roster_sha(ids)==ROSTER_SHA,"exact scope roster")
    core.need(len(old)==len(set(old))==79 and roster_sha(old)==bridge.ROSTER_SHA and not set(old)&set(ids),"prior TTM roster overlap")
    core.need(set(ids+old)=={c for d in rec["cohorts"] for c in d["ciks"]},"full #533 bounded scope conservation")
    return ds,ids,old

def build(statements,cache,prior,out):
    for mod,expected in [(bridge,HELPERS["prepare_us_fundamental_ttm_bridge_290_309.py"]),(core,HELPERS["prepare_us_fundamental_same_filing_yoy.py"])]:
        core.need(core.pin(Path(mod.__file__))["git_blob"]==expected,"formula helper pin")
    path=statements/bridge.RECEIPT;pp=prior/PRIOR_RECEIPT
    core.need(core.pin(path)["sha256"]==bridge.RECEIPT_SHA,"source receipt pin")
    core.need(core.pin(pp)["sha256"]==PRIOR_SHA,"prior receipt pin")
    rec=json.loads(path.read_bytes());prev=json.loads(pp.read_bytes())
    ds,ids,old=select(rec,prev)
    core.need(not out.exists(),"immutable output exists");out.mkdir()
    allcounts=collections.Counter();metrics=collections.Counter();valid=set();pins=[];evn=0
    for d in ds:
        c=bridge.cohort(statements/d["path"],cache,d)
        allcounts.update(c["coverage"]["status_counts"]);evn+=len(c["evidence"])
        for r in c["rows"]:
            if r["status"]=="available":metrics[r["metric"]]+=1;valid.add(r["cik"])
        index=d["path"].split("-")[-1].split(".")[0]
        pins.append({**core.write(out/f"2026-12-28-us-ttm-bridge-{index}.json",c),"coverage":c["coverage"],"ciks":d["ciks"]})
    core.need(sum(allcounts.values())==229*len(bridge.METRICS) and sum(metrics.values())==allcounts["available"],"slot conservation")
    combined=collections.Counter(prev["status_counts"]);combined.update(allcounts)
    return core.write(out/"2026-12-28-us-ttm-bridge-310-368-receipt.json",dict(schema_version=1,catalog_version=bridge.VERSION,as_of=bridge.ASOF,parent=PARENT,current_main=CURRENT_MAIN,registry=REGISTRY,source_revision=bridge.SOURCE,source_receipt_pin=core.pin(path),prior_receipt_pin=core.pin(pp),helper_git_pins=HELPERS,lease_comments=LEASE,roster_sha256=ROSTER_SHA,candidate_issuer_denominator=229,approved_us_denominator=None,metric_slot_denominator=sum(allcounts.values()),status_counts=dict(allcounts),available_by_metric=dict(metrics),issuers_with_any_available=len(valid),evidence_items=evn,structural_rejects=0,canonical_admitted=0,source_acquisition_requests=0,cohorts=pins,combined_bounded_ttm_issuers=len(old)+len(ids),combined_bounded_ttm_status_counts=dict(combined),combined_bounded_ttm_roster_sha256=roster_sha(old+ids)))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("statements","cache","prior","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();print(build(a.statements,a.cache,a.prior,a.output))
