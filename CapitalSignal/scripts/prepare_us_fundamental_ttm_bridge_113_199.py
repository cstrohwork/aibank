#!/usr/bin/env python3
"""#227 bounded TTM preparation using existing #541 source-verified formula,
actual retained #520/#522/#524/#526 statement cohorts only. No network, canonical or serving writes.
"""
import argparse, collections, hashlib, json
from pathlib import Path
from unittest.mock import patch
import prepare_us_fundamental_ttm_bridge_290_309 as bridge
core=bridge.core
PARENT="8878388188ff2a755708b5d96a47313db894f4f2"
MAIN="946ffbbfabb8a4a8e32febcf08e86153e06a4c37"
REGISTRY="d0332e590d3d1f03e91bb2d055cf0384c4bbd4b2"
LEASE=[8160018952,8160019294,8160019602]
HELPERS={"prepare_us_fundamental_ttm_bridge_290_309.py":"ff6d4720effaf79125a2939ef32618529da0b78f",
         "prepare_us_fundamental_same_filing_yoy.py":"694b345f699185bed371319f7939cb032e4a4197"}
SOURCE=((113, 124, 45, 'fade825f08f08764a2f54bda21269ec75b224bd1', '8049c875eb9e33bded36f5137e8c3e37aa9b8e91d7a6f8b9f7df387f5d320854', '486559b6fc1037b6a481760026a6eddc66527d2a', 'b2af25b52b6862e4b84f02e36c66c997d78d840a4a5262940026cf4433179749', '2026-12-27'), (125, 144, 77, 'be82379f78d25c7db06871e67e3dd49eae272deb', '3785178064509d9ce30db4c7a97035e7c13b909c345f9666592b62b5fde825d1', 'e28c7cf5577329d6584d6f361b5d7d0e62b02840', '4e1163be32d4b016ba801b7d7a3647e937971b92c65881cf213d1d0c22dfbc04', '2026-12-28'), (145, 169, 99, '7560928301819af7b4db4adb288d8d51d5b16791', '618d2dd54d7773a338dc79f039138115cbf7a7edeb72bc273b08182ca32a8626', '6e48d77c397f11098e881557e2fa969c491c3a9c', '2b5458312ef0fcdd21f5ed0bf846e630c50c94c86543b5f89380107d86ee5104', '2026-12-28'), (170, 199, 116, '7dacc6957350bec9c7c1b2278a95466504d4ffdf', '2742d76596d8fbfc5512492f4228dc5f9284a708219221d4a4176efe9abde0c1', '2cd6ccdb1d3a7248081d0c03c46f7e57ab657647', 'be0542cd32a1ddbe3c242582e7b9c0af57350f23f7499d8c979c54b274759653', '2026-12-28'))
PREV=(
 ("2026-12-28-us-ttm-bridge-290-309-receipt.json","84f90653b587008e587f910d29ba928bb6a093f2007672308fe5ddaf73646e28","862453c62475068242a004b20e366517e07d4431",79),
 ("2026-12-28-us-ttm-bridge-310-368-receipt.json","c2c6da1d1f87b9551622fab8d7d2b15588de89df0526008f6b68e3fd08333a1f","5833236d8f7ebef72edc0b42e7056de95475920c",229),
 ("2026-12-28-us-ttm-bridge-200-289-receipt.json","c8c7527ab43ae3456bea0d72b848c9f09455c13551dec1bc21e47f93c4cb5301","9854aeb4d73f549b70e7e9d0c0674b56f0ecf0b3",356),
)
YOY=("2026-12-28-us-same-filing-yoy-113-199-receipt.json","fe5ae1c057155e97c8340b2583563304e67a8ac82a4a80f6940efa32fa791cce","105dbd88661e7e892873e262e0581fd9a4ed0263",337)
ROSTER_SHA="cc8ff9e2450014cc79f9e05bdb0a01804efb0bff48c1f8352dee870201f7190e"
PRIOR_FULL_SHA="4beb40d57f0bd795f94696cf08286e666088044d8d0ee091ea7c52d88268ccc5"
TOTAL_SHA="d3df69c0a544dc461814dad813a5bf5cbca75bb548a8d3f7b2a7784dc1f37a62"
RECEIPT="2026-12-28-us-ttm-bridge-113-199-receipt.json"

def roster_sha(ids):return hashlib.sha256(("\n".join(sorted(ids))+"\n").encode()).hexdigest()
def exact(p,sha,git):
    pin=core.pin(p);core.need((pin["sha256"],pin["git_blob"])==(sha,git),"receipt pin:"+p.name)
    return json.loads(p.read_bytes()),pin
def roster(r,n):
    ids=[c for p in r["cohorts"] for c in p["ciks"]]
    core.need(len(ids)==len(set(ids))==n,"source roster cardinality")
    return set(ids)
def index(d):return int(d["path"].split("-")[-1].split(".")[0])
def select(srcs,prevs,yoy):
    new=set()
    for r,s in zip(srcs,SOURCE,strict=True):
        lo,hi,n,rev,sha,git,roster_pin,cutoff=s
        ids=roster(r,n)
        core.need(r["as_of"]==cutoff and roster_sha(ids)==roster_pin,"source roster/date")
        core.need(sorted(index(d) for d in r["cohorts"])==list(range(lo,hi+1)),"exact source index range")
        core.need(not new&ids,"source overlap");new|=ids
        actual={index(d):set(d["ciks"]) for d in r["cohorts"]}
        y={index(d):set(d["ciks"]) for d in yoy["cohorts"] if lo<=index(d)<=hi}
        core.need(actual==y and all(d["source_revision"]==rev and d["source_as_of"]==cutoff for d in yoy["cohorts"] if lo<=index(d)<=hi),"prior growth scope/source/cutoff mismatch")
    core.need(len(new)==337 and roster_sha(new)==ROSTER_SHA and new==roster(yoy,337),"new exact roster")
    prior=set()
    for p,s in zip(prevs,PREV,strict=True):
        ids=roster(p,s[3]);core.need(not ids&(new|prior),"previous TTM roster overlap");prior|=ids
    core.need(len(prior)==664 and roster_sha(prior)==PRIOR_FULL_SHA,"prior full roster")
    core.need(len(new|prior)==1001 and roster_sha(new|prior)==TOTAL_SHA and yoy["full_roster_sha256"]==TOTAL_SHA,"full bounded narrow roster")
    return new,prior

def build(statements,cache,prior,yoy,out):
    for mod in (bridge,core):
        p=Path(mod.__file__);core.need(core.pin(p)["git_blob"]==HELPERS[p.name],"formula helper pin")
    srcs=[];srcpins=[]
    for d,s in zip(statements,SOURCE,strict=True):
        lo,hi,n,rev,sha,git,_,cutoff=s
        r,pin=exact(d/f"{cutoff}-us-current-statement-outside-prior-{lo}-{hi}-receipt.json",sha,git)
        srcs.append(r);srcpins.append(dict(scope=f"{lo}-{hi}",revision=rev,source_as_of=cutoff,**pin))
    prev=[];ppins=[]
    for d,s in zip(prior,PREV,strict=True):
        r,pin=exact(d/s[0],s[1],s[2]);prev.append(r);ppins.append(dict(path=s[0],**pin))
    yr,ypin=exact(yoy/YOY[0],YOY[1],YOY[2])
    new,old=select(srcs,prev,yr)
    core.need(not out.exists(),"immutable output exists");out.mkdir()
    allcounts=collections.Counter();metrics=collections.Counter();valid=set();pins=[];evn=0;dates=collections.Counter()
    for d,ca,r,s in zip(statements,cache,srcs,SOURCE,strict=True):
        revision=s[3];cutoff=s[7]
        # Unchanged formula helper records source revision in output; only this
        # metadata parameter is scoped here. All fiscal / evidence gates persist.
        with patch.multiple(bridge,SOURCE=revision,ASOF=cutoff):
            for src in r["cohorts"]:
                x=bridge.cohort(d/src["path"],ca,src)
                core.need(x["source_revision"]==revision and x["as_of"]==cutoff and all(row["as_of"]==cutoff for row in x["rows"]),"source revision/cutoff provenance")
                allcounts.update(x["coverage"]["status_counts"]);evn+=len(x["evidence"])
                for row in x["rows"]:
                    dates[row["as_of"]]+=1
                    if row["status"]=="available":metrics[row["metric"]]+=1;valid.add(row["cik"])
                pins.append({**core.write(out/f"2026-12-28-us-ttm-bridge-{index(src)}.json",x),"coverage":x["coverage"],"ciks":src["ciks"],"source_revision":revision,"source_as_of":cutoff})
    core.need(len(pins)==87 and dates=={"2026-12-27":405,"2026-12-28":2628} and sum(allcounts.values())==len(new)*len(bridge.METRICS) and sum(metrics.values())==allcounts["available"],"slot conservation")
    combined=collections.Counter()
    for p in prev:combined.update(p["status_counts"])
    combined.update(allcounts)
    core.need(sum(combined.values())==len(new|old)*len(bridge.METRICS),"combined slot conservation")
    return core.write(out/RECEIPT,dict(schema_version=1,catalog_version=bridge.VERSION,prepared_on=bridge.ASOF,source_as_of_slots=dict(dates),parent=PARENT,current_main=MAIN,registry=REGISTRY,source_receipts=srcpins,
        prior_ttm_receipts=ppins,yoy_receipt=ypin,helper_git_pins=HELPERS,lease_comments=LEASE,roster_sha256=ROSTER_SHA,candidate_issuer_denominator=len(new),approved_us_denominator=None,
        metric_slot_denominator=sum(allcounts.values()),status_counts=dict(allcounts),available_by_metric=dict(metrics),issuers_with_any_available=len(valid),evidence_items=evn,
        structural_rejects=0,canonical_admitted=0,source_acquisition_requests=0,cohorts=pins,combined_bounded_ttm_issuers=len(new|old),
        combined_bounded_ttm_status_counts=dict(combined),combined_bounded_ttm_roster_sha256=TOTAL_SHA,remaining_narrow_yoy_issuers=0,full_bounded_narrow_roster_sha256=TOTAL_SHA))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k,n in (("statements",4),("cache",4),("prior",3)):p.add_argument("--"+k,type=Path,nargs=n,required=True)
    p.add_argument("--yoy",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args();print(build(a.statements,a.cache,a.prior,a.yoy,a.output))
