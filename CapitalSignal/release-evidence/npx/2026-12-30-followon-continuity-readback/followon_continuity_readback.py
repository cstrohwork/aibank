#!/usr/bin/env python3
"""GET-only next-Watch-publication gate AFTER independently accepted first B100.

Never use to admit the first witness or to stage/activate/restore a version.
Existing first-transition validator deliberately remains unchanged. An actual
accepted incumbent, fresh exclusive Watch lease, independently approved exact
private evidence, and already-executed provider transition are prerequisites.
No credential/projection is minted here. No CI. No provider writes.
"""
import argparse
import os
from pathlib import Path
import re
import time

import npx_initial_wan_gate as g
import npx_zero_traffic_stage_gate as s
import private_module_rollback_gate as mod
import private_stage_transition as z
import private_stage_cpu_capacity as cap
import private_role_bound_stage as role

SCOPE="205-row-npx-follow-on-dashboard-continuity"
FIRST_SCOPE="205-row-npx-annual-witness"
FIXED_SHA="08831fa5251d69b408337174512e71800b7b956a2cdd808d9a8c8bc91186475f"
BASE_FILES={"prior_activation","prior_acceptance","manifest","capacity","watch","qa"}
URL=re.compile(r"https://github\.com/cstrohwork/aibank/issues/[0-9]+#issuecomment-[0-9]+\Z")
MAX_CALLS=550
MAX_SECONDS=260
REVIEW_KEYS={"schema","scope","worker","phase","incumbent_version","candidate_version",
             "accepted_deployment_id","stage_deployment_id","current_deployment_id",
             "expected_main_sha","incumbent_html_sha256","candidate_html_sha256","index_sha256",
             "fixed_manifest_sha256","binding_contract_sha256","not_before_utc","expires_utc",
             "evidence_sha256"}
FIRST_CHECKS={"anonymous_initial_denials":2,"authenticated_existing_dashboard":1,
    "static_exact":5,"static_denials":5,"pin_exact":1,"pin_denial":1,"range_exact":135,
    "asset_denials":45,"invalid_range_denials":135,"unknown_asset_denials":1}
FULL_COUNTS={"static_exact":5,"pin_exact":1,"range_exact":135,"anonymous_denials":51,
             "signed_nonadmin_denials":51,"invalid_range_denials":135,"unknown_asset_denials":1}
DEFAULT_STAGE_COUNTS={"static_exact":5,"pin_exact":1,"range_exact":45,"anonymous_denials":0,
                      "signed_nonadmin_denials":0,"invalid_range_denials":0,"unknown_asset_denials":0}
RUNTIME=("assets","containers","exports","cache_options","limits","placement",
         "observability","usage_model","tail_consumers","logpush")
n=z.need

def pin(x): return g.sha(z.canonical(x))
def subject(d): return pin({k:v for k,v in d.items() if k!="evidence_sha256"})
def exact_int(x,v): return type(x) is int and x==v
def valid_url(x): return isinstance(x,str) and URL.fullmatch(x) is not None

def gate(d, raws, clock):
    """Validate pinned *private* records. Source origin must be confirmed by
    existing operator from actual independent comments; a digest isn't a signature.
    """
    n(set(d)==REVIEW_KEYS and exact_int(d["schema"],1) and d["scope"]==SCOPE
      and d["worker"]==cap.SCRIPT and d["phase"] in ("stage","restore"),
      "FOLLOWON_WRONG_SCOPE")
    p=d["phase"]; a=d["incumbent_version"]; b=d["candidate_version"]
    accepted=d["accepted_deployment_id"]; stage=d["stage_deployment_id"]; current=d["current_deployment_id"]
    n(all(mod.valid_id(x) for x in (a,b,accepted,stage,current)) and a!=b
      and accepted!=stage and (current==stage if p=="stage" else current not in (accepted,stage)),
      "FOLLOWON_VERSION_OR_DEPLOYMENT_INVALID")
    n(isinstance(d["expected_main_sha"],str) and mod.COMMIT.fullmatch(d["expected_main_sha"])
      and all(mod.valid_sha(d[k]) for k in ("incumbent_html_sha256","candidate_html_sha256"))
      and d["incumbent_html_sha256"]!=d["candidate_html_sha256"]
      and d["index_sha256"]==g.INDEX and d["fixed_manifest_sha256"]==FIXED_SHA
      and d["binding_contract_sha256"]==z.candidate_binding_contract_sha256(),
      "FOLLOWON_EXACT_SOURCE_CONFIG_PINS_REQUIRED")
    begin,end=mod.timestamp(d["not_before_utc"]),mod.timestamp(d["expires_utc"])
    n(begin<=clock<end and 0<(end-begin).total_seconds()<=z.MAX_LEASE_SECONDS
      and (end-clock).total_seconds()>=MAX_SECONDS+30,"FOLLOWON_LEASE_WINDOW_INVALID")
    files=BASE_FILES|({"stage_receipt"} if p=="restore" else set())
    ep=d["evidence_sha256"]
    n(set(ep)==set(raws)==files and all(mod.valid_sha(ep[k]) and 0<len(raws[k])<=cap.MAX_BYTES
      and g.sha(raws[k])==ep[k] for k in files),"FOLLOWON_EVIDENCE_BYTES_MISMATCH")
    m=mod.manifest(raws["manifest"],ep["manifest"],a,b)
    n(m["candidate"]["source_commit"]==d["expected_main_sha"],"FOLLOWON_MAIN_PIN_MISMATCH")
    activation=mod.decode(raws["prior_activation"])
    first=activation.get("current",{}); smoke=activation.get("smoke",{})
    n(activation.get("event")=="actual_B100_default_host_smoke_passed"
      and first.get("id")==accepted and first.get("versions")=={a:100}
      and mod.timestamp(first["created_on"])<=clock
      and exact_int(activation.get("witness_rows_hosted_for_review"),205)
      and exact_int(activation.get("canonical_rows_admitted"),0)
      and activation.get("candidate_binding_contract_sha256")==d["binding_contract_sha256"]
      and activation.get("production_acceptance") is False
      and activation.get("post_activation_independent_review_complete") is False
      and smoke.get("deployment_id")==accepted and smoke.get("checks")==FIRST_CHECKS
      and exact_int(smoke.get("nonadmin_exact_denials"),51),"FIRST_ACTUAL_B100_SMOKE_REQUIRED")
    acc=mod.decode(raws["prior_acceptance"])
    n(acc.get("scope")==FIRST_SCOPE and valid_url(acc.get("source_url"))
      and acc.get("worker")==cap.SCRIPT and acc.get("version_id")==a
      and acc.get("deployment_id")==accepted and acc.get("activation_receipt_sha256")==ep["prior_activation"]
      and acc.get("approved_module_roster_sha256")==pin(m["incumbent"]["modules"])
      and acc.get("source_commit")==m["incumbent"]["source_commit"]
      and acc.get("incumbent_html_sha256")==d["incumbent_html_sha256"]
      and acc.get("index_sha256")==g.INDEX and acc.get("fixed_manifest_sha256")==FIXED_SHA
      and acc.get("binding_contract_sha256")==d["binding_contract_sha256"]
      and exact_int(acc.get("accepted_scoped_witness_rows"),205)
      and exact_int(acc.get("canonical_rows_admitted"),0)
      and exact_int(acc.get("held_rows_admitted"),0)
      and all(acc.get(k) is True for k in ("independent_actual_post_activation_acceptance",
          "actual_provider_module_and_config_reviewed","actual_signed_role_wan_rollback_reviewed")),
      "INDEPENDENT_FIRST_B100_ACCEPTANCE_REQUIRED")
    watch=mod.decode(raws["watch"]); qa=mod.decode(raws["qa"])
    review_pins={k:ep[k] for k in sorted(files-{"watch","qa"})}
    for x in (watch,qa):
        n(x.get("scope")==SCOPE and valid_url(x.get("source_url"))
          and x.get("subject_sha256")==subject(d) and x.get("evidence_sha256")==review_pins,
          "FOLLOWON_INDEPENDENT_EXACT_REVIEW_REQUIRED")
    n(len({watch["source_url"],qa["source_url"],acc["source_url"]})==3
      and watch.get("exclusive_shared_worker_lease") is True
      and watch.get("authorized_actions")==["read_existing_exact_transition_only"]
      and qa.get("read_only_continuity_gate_approved") is True
      and qa.get("exact_prior_accepted_witness_unchanged") is True,
      "FOLLOWON_WATCH_AND_QA_AUTHORITY_REQUIRED")
    capacity=mod.decode(raws["capacity"]); cap.capacity(capacity,clock,minimum=700)
    stage_proof=None
    if p=="restore":
        stage_proof=mod.decode(raws["stage_receipt"])
        n(stage_proof.get("schema")==1 and stage_proof.get("scope")==SCOPE
          and stage_proof.get("phase")=="stage" and stage_proof.get("readback_complete") is True
          and stage_proof.get("production_acceptance") is False
          and stage_proof.get("production_writes") is False
          and stage_proof.get("index_sha256")==g.INDEX
          and stage_proof.get("manifest_sha256")==ep["manifest"]
          and stage_proof.get("previous_acceptance_sha256")==ep["prior_acceptance"]
          and stage_proof.get("incumbent_version")==a and stage_proof.get("candidate_version")==b
          and stage_proof.get("current",{}).get("id")==stage
          and stage_proof["current"].get("versions")=={a:100,b:0}
          and stage_proof.get("previous")==first
          and stage_proof.get("role_bound_host_reads")=={"default_incumbent":DEFAULT_STAGE_COUNTS,
             "selected_candidate":FULL_COUNTS,"removed_selector_status":None,
             "default_incumbent_canary_before_after":True}
          and mod.timestamp(stage_proof["current"]["created_on"])<=mod.timestamp(stage_proof["finished_utc"])
          and 0<=(clock-mod.timestamp(stage_proof["finished_utc"])).total_seconds()<=1800,
          "FOLLOWON_RESTORE_REQUIRES_EXACT_PRIOR_STAGE_RECEIPT")
    return m, first, stage_proof, capacity


def exact_versions(t,token,m,admin_digest):
    """Both versions must retain BOTH explicit N-PX bindings, unlike first cutover."""
    proof=mod.two_modules(t,token,m)
    a,b=[mod.get(t,mod.MODERN+m[k]["version_id"]+"?include=modules",token,mod.MAX_BODY)
         for k in ("incumbent","candidate")]
    n(a.get("id")==m["incumbent"]["version_id"] and b.get("id")==m["candidate"]["version_id"],
      "FOLLOWON_VERSION_CONFIG_ID_MISMATCH")
    n(z.bindings(a,True,admin_digest)==z.bindings(b,True,admin_digest),"FOLLOWON_AUTH_CONFIG_DRIFT")
    n(all(a.get(k)==b.get(k) for k in RUNTIME),"FOLLOWON_RUNTIME_CONFIG_DRIFT")
    return proof


def pointer(t,token,d,first,stage_proof):
    a,b=d["incumbent_version"],d["candidate_version"]
    hs=z.history(t,token)
    n(len(hs)==2,"FOLLOWON_HISTORY_UNAVAILABLE")
    cur,prev=hs
    want={a:100,b:0} if d["phase"]=="stage" else {a:100}
    expected_previous=first if d["phase"]=="stage" else stage_proof["current"]
    n(cur["id"]==d["current_deployment_id"] and cur["versions"]==want
      and prev==expected_previous and mod.timestamp(cur["created_on"])>mod.timestamp(prev["created_on"]),
      "FOLLOWON_IMMEDIATE_EXACT_TRANSITION_NOT_OBSERVED")
    sub=mod.get(t,g.CF+"/subdomain",token,65536)
    n(sub.get("enabled") is False and sub.get("previews_enabled") is False,"FOLLOWON_PREVIEW_DRIFT")
    return hs


class Budget:
    def __init__(self,t):
        self.t=t;self.started=time.monotonic();self.calls=0
    def get(self,url,headers,limit):
        n(self.calls<MAX_CALLS and time.monotonic()-self.started<MAX_SECONDS,"FOLLOWON_READ_BUDGET_EXHAUSTED")
        self.calls+=1
        return self.t.get(url,headers,limit)


def host(t,d,raws,admin,nonadmin):
    a,b=d["incumbent_version"],d["candidate_version"]
    p=d["phase"]
    def read(path,cookie=None,rng=None,selector=None,limit=350000):
        h={} if cookie is None else g.auth_headers(cookie)
        if rng is not None:h["Range"]=rng
        if selector is not None:h[s.OVERRIDE]='aibank-dashboard="'+selector+'"'
        return t.get(g.HOST+path,h,limit)
    def good(r,version,mime,raw,status,range_header=None):
        n(r.status==status and r.data==raw and r.headers.get(s.ID_HEADER)==version,"FOLLOWON_WRONG_VERSION_OR_BODY")
        g.protected(r,mime,"follow-on exact witness")
        if range_header is not None:
            n(r.headers.get("content-range")==range_header and r.headers.get("content-length")==str(len(raw))
              and r.headers.get("accept-ranges")=="bytes","FOLLOWON_RANGE_HEADERS_INVALID")
    def unauthorized(r, signed=False):
        if signed:role.exact_forbidden(r,True)
        else:g.deny(r,"follow-on anonymous")
        n(s.ID_HEADER not in r.headers,"FOLLOWON_DENIAL_VERSION_LEAK")
    def root(version,selector,html):
        r=read("/",admin,selector=selector,limit=200000)
        n(r.status==200 and g.sha(r.data)==html and r.headers.get("content-type","").split(";")[0]=="text/html"
          and "no-store" in r.headers.get("cache-control","").lower()
          and r.headers.get("x-content-type-options","").lower()=="nosniff"
          and s.ID_HEADER not in r.headers,"FOLLOWON_ROOT_PARITY_FAILED")
        role.exact_forbidden(read("/",nonadmin,selector=selector,limit=16384))
    def asset(name,raw,lo,hi,version,selector):
        r=read(g.API+name,admin,f"bytes={lo}-{hi}",selector,limit=len(raw)+4096)
        good(r,version,"application/octet-stream",raw[lo:hi+1],206,f"bytes {lo}-{hi}/{len(raw)}")
    def canary(version,selector):
        raw=raws["serving-index.json"];asset("serving-index.json",raw,0,0,version,selector)
    def full(version,selector,strict):
        static=0; exact=0; anon=0; signed=0; invalid=0
        for name,(size,digest,mime) in g.STATIC.items():
            path=g.SITE+("" if name=="research.html" else name)
            r=read(path,admin,selector=selector,limit=size+4096)
            n(r.status==200 and len(r.data)==size and g.sha(r.data)==digest
              and r.headers.get(s.ID_HEADER)==version,"FOLLOWON_STATIC_BYTES_OR_VERSION_MISMATCH")
            g.protected(r,mime,"follow-on static")
            static+=1
            if strict:
                unauthorized(read(path,selector=selector,limit=16384));anon+=1
                unauthorized(read(path,nonadmin,selector=selector,limit=16384),True);signed+=1
        path=g.SITE+"range-release-pin.mjs"
        good(read(path,admin,selector=selector,limit=4096),version,"application/javascript",g.PIN,200)
        if strict:
            unauthorized(read(path,selector=selector,limit=16384));anon+=1
            unauthorized(read(path,nonadmin,selector=selector,limit=16384),True);signed+=1
        for name,raw in sorted(raws.items()):
            for lo,hi in (((0,len(raw)-1),(0,0),(len(raw)-1,len(raw)-1)) if strict else ((0,len(raw)-1),)):
                asset(name,raw,lo,hi,version,selector);exact+=1
            if strict:
                path=g.API+name
                unauthorized(read(path,rng="bytes=0-0",selector=selector,limit=16384));anon+=1
                unauthorized(read(path,nonadmin,"bytes=0-0",selector,limit=16384),True);signed+=1
                for bad in (None,"bytes=0-",f"bytes={len(raw)}-{len(raw)}"):
                    r=read(path,admin,bad,selector,limit=16384)
                    n(r.status==416 and s.ID_HEADER not in r.headers,"FOLLOWON_INVALID_RANGE_NOT_DENIED")
                    invalid+=1
        if strict:
            r=read(g.API+"not-an-approved-asset.bin",admin,"bytes=0-0",selector,limit=16384)
            n(r.status==404 and s.ID_HEADER not in r.headers,"FOLLOWON_UNKNOWN_ASSET_NOT_DENIED")
        return {"static_exact":static,"pin_exact":1,"range_exact":exact,"anonymous_denials":anon,
                "signed_nonadmin_denials":signed,"invalid_range_denials":invalid,"unknown_asset_denials":int(strict)}
    # Both ordinary role canaries and the exact prior accepted data remain live.
    root(a,None,d["incumbent_html_sha256"])
    for path,rng in ((g.SITE,None),(g.API+"serving-index.json","bytes=0-0")):
        unauthorized(read(path,rng=rng,limit=16384))
        unauthorized(read(path,nonadmin,rng,limit=16384),True)
    default=full(a,None,p=="restore")
    if p=="stage":
        root(b,b,d["candidate_html_sha256"])
        candidate=full(b,b,True)
        stale=None
    else:
        candidate=None
        # Cloudflare may ignore a removed override (serve A) or reject it.
        # Either way B must never be reachable. Ordinary A remains protected.
        stale=[]
        index=raws["serving-index.json"]
        for path,rng,body,mime,code,cr in (
          (g.SITE,None,None,"text/html",200,None),
          (g.API+"serving-index.json","bytes=0-0",index[:1],"application/octet-stream",206,f"bytes 0-0/{len(index)}")):
            r=read(path,admin,rng,b,limit=16384)
            if r.status==404:
                n(s.ID_HEADER not in r.headers and "content-range" not in r.headers
                  and r.data in (b"",b"Not found",b"Not Found"),"FOLLOWON_STALE_SELECTOR_LEAK")
            elif body is None:
                size,digest,_=g.STATIC["research.html"]
                n(r.status==200 and r.headers.get(s.ID_HEADER)==a and len(r.data)==size
                  and g.sha(r.data)==digest,"FOLLOWON_REMOVED_CANDIDATE_STILL_REACHABLE")
                g.protected(r,mime,"follow-on stale selector ignored")
            else:good(r,a,mime,body,code,cr)
            stale.append(r.status)
            # The stale selector cannot make the retained witness public.
            unauthorized(read(path,rng=rng,selector=b,limit=16384))
            unauthorized(read(path,nonadmin,rng,b,limit=16384),True)
    canary(a,None)
    root(a,None,d["incumbent_html_sha256"])
    return {"default_incumbent":default,"selected_candidate":candidate,"removed_selector_status":stale,
            "default_incumbent_canary_before_after":True}


def run(t,d,evidence,candidate_dir,index_path,assets,admin,nonadmin,admin_digest,token,
        *,env=None,clock=z.now,git_check=None):
    env=os.environ if env is None else env
    cap.private(env)
    m,first,stage_proof,capacity=gate(d,evidence,clock())
    role.preconditions("stage",d["incumbent_version"],d["candidate_version"],d["incumbent_html_sha256"],
                       admin,nonadmin,token,admin_digest,env=env)
    _,raws=g.pins(index_path,assets)
    mod.check_local_candidate(m,candidate_dir)
    if git_check is None:git_check=z.GitLeaseCheck().check
    git_check(d["expected_main_sha"])
    t=Budget(t)
    identities=role.pair(t,admin,nonadmin,admin_digest)
    before=pointer(t,token,d,first,stage_proof)
    modules=exact_versions(t,token,m,admin_digest)
    if stage_proof is not None:
        n(stage_proof.get("modules")==modules,"FOLLOWON_STAGE_MODULE_PROOF_MISMATCH")
    out=host(t,d,raws,admin,nonadmin)
    n(role.pair(t,admin,nonadmin,admin_digest)==identities,"FOLLOWON_SIGNED_ROLE_DRIFT")
    n(pointer(t,token,d,first,stage_proof)==before and exact_versions(t,token,m,admin_digest)==modules,
      "FOLLOWON_PROVIDER_CHANGED_DURING_READBACK")
    git_check(d["expected_main_sha"])
    n(clock()<mod.timestamp(d["expires_utc"]),"FOLLOWON_LEASE_EXPIRED_DURING_READBACK")
    return {"schema":1,"scope":SCOPE,"phase":d["phase"],"readback_complete":True,
            "previous":before[1],"current":before[0],"index_sha256":g.INDEX,
            "manifest_sha256":d["evidence_sha256"]["manifest"],
            "previous_acceptance_sha256":d["evidence_sha256"]["prior_acceptance"],
            "incumbent_version":d["incumbent_version"],"candidate_version":d["candidate_version"],
            "modules":modules,"role_bound_host_reads":out,"request_count":t.calls,
            "finished_utc":clock().isoformat(),"production_writes":False,"production_acceptance":False,
            "canonical_admission":False,"cpu_browser_independent_acceptance_verified":False,
            "independent_authority_origin_verified_by_code":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private-existing-operator-read-only",required=True,action="store_true")
    p.add_argument("--plan",required=True,type=Path);p.add_argument("--plan-sha256",required=True)
    for k in sorted(BASE_FILES|{"stage_receipt"}):
        p.add_argument("--"+k.replace("_","-"),type=Path,required=k!="stage_receipt")
    for k in ("candidate-dir","index","assets","out"):p.add_argument("--"+k,required=True,type=Path)
    a=p.parse_args()
    try:
        cap.private(os.environ); d=cap.read(a.plan_sha256,a.plan)
        raw={}
        for k in BASE_FILES|({"stage_receipt"} if a.stage_receipt else set()):
            with getattr(a,k).open("rb") as f:raw[k]=f.read(cap.MAX_BYTES+1)
        result=run(mod.Transport(),d,raw,a.candidate_dir,a.index,a.assets,
          os.environ.pop("NPX_EXISTING_ACCESS_COOKIE",""),os.environ.pop("NPX_EXISTING_NONADMIN_ACCESS_COOKIE",""),
          os.environ.pop("NPX_EXISTING_ADMIN_EMAIL_SHA256",""),os.environ.pop("CLOUDFLARE_API_TOKEN",""))
        cap.write(a.out,result)
        return 0
    except Exception:
        # No input data or auth/provider response in a blocked receipt.
        try:cap.write(a.out,{"scope":SCOPE,"readback_complete":False,"production_acceptance":False,
                             "production_writes":False,"blocked":"PRIVATE_READBACK_GATE_FAILED"})
        except Exception:pass
        return 2

if __name__=="__main__":raise SystemExit(main())
