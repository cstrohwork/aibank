#!/usr/bin/env python3
"""Existing private operator: upload one reviewed immutable N-PX witness version.

The only mutation is Cloudflare Create Worker Version with explicit deploy=false.
Never stage, activate, delete, retry, modify access/route/preview/settings, or run
in public CI. Existing authorization and independently issued exclusive Watch and
Core QA records are required. Provider record and actual module/config readback
must match; a version ID alone is not a stage, hosted result or data admission.
"""
import argparse
import base64
import os
from pathlib import Path, PurePosixPath
import re
import time
import urllib.request

import private_stage_transition as z
import private_stage_cpu_capacity as cap
import private_role_bound_stage as role
import private_module_rollback_gate as mod
import private_witness_activation as act
import npx_initial_wan_gate as g

VERSIONS=mod.MODERN.rstrip("/")
CREATE=VERSIONS+"?deploy=false"
PAGE_SIZE=100
MAX_PAGES=10
FILES={"plan","capacity","watch","qa"}
SCOPE=act.SCOPE
TAG_PREFIX="npx205-"
MIME="application/javascript+module"
n=z.need


def approval(d,clock,*,phase="upload_only",files=FILES):
    fields={"schema","scope","worker","phase","expected_main_sha","incumbent_version",
        "expected_deployment_id","incumbent_html_sha256","index_sha256","evidence_sha256",
        "authorized_witness_rows","held_rows_authorized","canonical_rows_authorized",
        "candidate_binding_contract_sha256","not_before_utc","expires_utc"}
    n(set(d)==fields and type(d["schema"]) is int and d["schema"]==1 and
      d["scope"]==SCOPE and d["worker"]==cap.SCRIPT and d["phase"]==phase,
      "UPLOAD_APPROVAL_SCOPE_INVALID")
    n(d["candidate_binding_contract_sha256"]==z.candidate_binding_contract_sha256(),
      "CANDIDATE_BINDING_CONTRACT_REVIEW_REQUIRED")
    n(mod.valid_id(d["incumbent_version"]) and mod.valid_id(d["expected_deployment_id"]) and
      isinstance(d["expected_main_sha"],str) and mod.COMMIT.fullmatch(d["expected_main_sha"]) and
      mod.valid_sha(d["incumbent_html_sha256"]) and d["index_sha256"]==g.INDEX and
      set(d["evidence_sha256"])==files and all(mod.valid_sha(v) for v in d["evidence_sha256"].values()),
      "UPLOAD_APPROVAL_PIN_INVALID")
    n(type(d["authorized_witness_rows"]) is int and d["authorized_witness_rows"]==205 and
      type(d["held_rows_authorized"]) is int and d["held_rows_authorized"]==0 and
      type(d["canonical_rows_authorized"]) is int and d["canonical_rows_authorized"]==0,
      "UPLOAD_SCOPE_WIDENING_FORBIDDEN")
    begin,end=mod.timestamp(d["not_before_utc"]),mod.timestamp(d["expires_utc"])
    n(begin<=clock<end and 0<(end-begin).total_seconds()<=z.MAX_LEASE_SECONDS and
      (end-clock).total_seconds()>=300,"UPLOAD_EXCLUSIVE_LEASE_INVALID")
    return d["incumbent_version"],d["expected_deployment_id"]


def artifact(v,version_required):
    keys={"source_commit","main_module","modules"}|({"version_id"} if version_required else set())
    n(set(v)==keys and isinstance(v["source_commit"],str) and mod.COMMIT.fullmatch(v["source_commit"])
      and mod.valid_name(v["main_module"]),"ARTIFACT_PIN_INVALID")
    if version_required:n(mod.valid_id(v["version_id"]),"INCUMBENT_VERSION_PIN_INVALID")
    # Actual bounded compiler bundles the existing dashboard and witness as one
    # JS module. Don't introduce assets, WASM, externals, storage, or sourcemaps.
    mods=v["modules"]
    n(isinstance(mods,list) and len(mods)==1,"ONE_EXACT_BUNDLED_MODULE_REQUIRED")
    m=mods[0]
    n(set(m)=={"name","content_type","bytes","sha256"} and
      m["name"]==v["main_module"] and m["content_type"]==MIME and
      type(m["bytes"]) is int and 0<m["bytes"]<=mod.MAX_MODULE_BYTES and mod.valid_sha(m["sha256"]),
      "MODULE_PIN_INVALID")
    return m


def local_bytes(candidate,root):
    e=artifact(candidate,False)
    root=root.resolve(strict=True)
    f=root.joinpath(*PurePosixPath(e["name"]).parts)
    n(root.is_dir() and f.resolve(strict=True).is_relative_to(root) and f.is_file() and
      f.stat().st_size==e["bytes"],"LOCAL_REVIEWED_BUNDLE_UNAVAILABLE")
    with f.open("rb") as h: raw=h.read(e["bytes"]+1)
    n(len(raw)==e["bytes"] and g.sha(raw)==e["sha256"],"LOCAL_REVIEWED_BUNDLE_CHANGED")
    return raw


def plan_gate(d,raw):
    a=d["incumbent_version"]
    m=mod.decode(raw)
    n(set(m)=={"schema","worker","scope_accession","index_sha256","incumbent","candidate"} and
      type(m["schema"]) is int and m["schema"]==1 and m["worker"]==cap.SCRIPT and
      m["scope_accession"]=="0001903883-26-000002" and m["index_sha256"]==g.INDEX,
      "UPLOAD_PLAN_SCOPE_INVALID")
    aa,bb=artifact(m["incumbent"],True),artifact(m["candidate"],False)
    n(m["incumbent"]["version_id"]==a and m["incumbent"]["source_commit"]==d["expected_main_sha"]
      and aa["sha256"]!=bb["sha256"],"INCUMBENT_PIN_OR_DISTINCT_CANDIDATE_INVALID")
    return m


def gate(d,evidence,clock):
    approval(d,clock)
    n(set(evidence)==FILES and all(0<len(raw)<=cap.MAX_BYTES and
      g.sha(raw)==d["evidence_sha256"][k] for k,raw in evidence.items()),"UPLOAD_REVIEW_BYTES_MISMATCH")
    m=plan_gate(d,evidence["plan"]);pin=d["evidence_sha256"]
    w=mod.decode(evidence["watch"]);q=mod.decode(evidence["qa"])
    url=re.compile(r"https://github\.com/cstrohwork/aibank/issues/[0-9]+#issuecomment-[0-9]+\Z")
    common=("scope","worker","expected_main_sha","incumbent_version","expected_deployment_id",
            "not_before_utc","expires_utc")
    n(isinstance(w.get("source_url"),str) and url.fullmatch(w["source_url"]) and
      all(w.get(k)==d[k] for k in common) and w.get("exclusive_shared_worker_lease") is True and
      w.get("no_unresolved_candidate_or_upload_intent") is True and
      w.get("actions")==["upload_exact_version_without_deployment"] and
      w.get("plan_sha256")==pin["plan"] and
      w.get("candidate_binding_contract_sha256")==d["candidate_binding_contract_sha256"],"WATCH_UPLOAD_LEASE_NOT_EXACT")
    n(isinstance(q.get("source_url"),str) and url.fullmatch(q["source_url"]) and q["source_url"]!=w["source_url"]
      and all(q.get(k)==d[k] for k in common[:5]) and q.get("plan_sha256")==pin["plan"]
      and q.get("candidate_binding_contract_sha256")==d["candidate_binding_contract_sha256"]
      and q.get("capacity_sha256")==pin["capacity"] and q.get("index_sha256")==g.INDEX and
      q.get("accession")==m["scope_accession"] and type(q.get("approved_witness_rows")) is int and
      q["approved_witness_rows"]==205 and type(q.get("held_rows_authorized")) is int and
      q["held_rows_authorized"]==0 and type(q.get("canonical_rows_authorized")) is int and
      q["canonical_rows_authorized"]==0 and all(q.get(k) is True for k in (
        "raw_sql_coverage_reviewed","amendment_identity_notice_reviewed",
        "actual_compiled_bytes_security_regression_reviewed","existing_access_only",
        "approved_upload_without_deployment")), "QA_EXACT_UPLOAD_APPROVAL_MISSING")
    capacity=mod.decode(evidence["capacity"]);cap.capacity(capacity,clock)
    # Independent origin, exclusive lease, and QA provenance are checked by
    # actual private operator; these file hashes do not confer authority.
    return m,capacity


def payload(incumbent,candidate,raw):
    m=artifact(candidate,False)
    n(mod.valid_id(incumbent) and len(raw)==m["bytes"] and g.sha(raw)==m["sha256"],
      "UPLOAD_BODY_BYTE_MISMATCH")
    # No existing auth values or secrets in request. Inherit precisely from deployed A,
    # never from 'latest' which may not be deployed. Add exact candidate-only
    # opt-in and version metadata; A and its two auth values remain unchanged.
    return {"annotations":{"workers/tag":TAG_PREFIX+m["sha256"],
              "workers/message":"CapitalSignal #52 bounded 205-ballot witness; upload only"},
            "main_module":candidate["main_module"],
            "compatibility_date":z.SCRIPT_DATE,"compatibility_flags":[],
            "bindings":[{"name":k,"type":"inherit","version_id":incumbent} for k in sorted(z.AUTH_BINDINGS)]+
                       z.candidate_extra_bindings(),
            "modules":[{"name":m["name"],"content_type":m["content_type"],
                        "content_base64":base64.b64encode(raw).decode("ascii")}]}


class Transport(mod.Transport):
    def list_page(self,token,page):
        n(type(page) is int and 1<=page<=MAX_PAGES and isinstance(token,str) and
          0<len(token)<=4096 and "\r" not in token and "\n" not in token,"INVALID_VERSION_LIST_REQUEST")
        url=VERSIONS+f"?page={page}&per_page={PAGE_SIZE}"
        req=urllib.request.Request(url,method="GET",headers={"Authorization":"Bearer "+token,
            "Accept":"application/json","Accept-Encoding":"identity"})
        try:
            with self.opener.open(req,timeout=12) as resp:
                raw=resp.read(mod.MAX_BODY+1)
                n(resp.status==200 and resp.geturl()==url and len(raw)<=mod.MAX_BODY,
                  "VERSION_INVENTORY_READ_UNVERIFIED")
            return mod.decode(raw)
        except Exception:raise g.GateError("VERSION_INVENTORY_UNAVAILABLE") from None

    def upload_once(self,token,incumbent,candidate,raw):
        n(isinstance(token,str) and 0<len(token)<=4096 and
          "\r" not in token and "\n" not in token,"CONTROL_TOKEN_INVALID")
        data=z.canonical(payload(incumbent,candidate,raw))
        n(len(data)<=mod.MAX_BODY,"UPLOAD_BODY_TOO_LARGE")
        req=urllib.request.Request(CREATE,method="POST",headers={
          "Authorization":"Bearer "+token,"Content-Type":"application/json",
          "Accept":"application/json","Accept-Encoding":"identity"},data=data)
        try:
            with self.opener.open(req,timeout=25) as resp:
                body=resp.read(mod.MAX_BODY+1)
                n(resp.status in (200,201) and resp.geturl()==CREATE and len(body)<=mod.MAX_BODY,
                  "VERSION_CREATE_RESPONSE_UNVERIFIED")
            d=mod.decode(body);x=d["result"]
            n(d.get("success") is True and mod.valid_id(x.get("id")) and x["id"]!=incumbent,
              "VERSION_CREATE_ID_UNVERIFIED")
            return x["id"]
        except Exception:raise g.GateError("UPLOAD_OUTCOME_UNCERTAIN_STOP_NO_RETRY_READ_PROVIDER_PRIVATELY") from None


def inventory(t,token):
    """Bounded complete provider list; only exact ID/tag/candidate-marker retained.
    Unknown/missing binding roster blocks rather than deeming absent."""
    records={};total=pages=None
    for page in range(1,MAX_PAGES+1):
        d=t.list_page(token,page);r=d.get("result");info=d.get("result_info",{})
        n(d.get("success") is True and isinstance(r,list) and
          all(type(info.get(k)) is int for k in ("count","page","per_page","total_count","total_pages")) and
          info["page"]==page and info["count"]==len(r)<=PAGE_SIZE and info["per_page"]==PAGE_SIZE and
          0<info["total_count"]<=MAX_PAGES*PAGE_SIZE and
          info["total_pages"]==(info["total_count"]+PAGE_SIZE-1)//PAGE_SIZE,
          "VERSION_INVENTORY_INCOMPLETE")
        if page==1:total,pages=info["total_count"],info["total_pages"]
        n(total==info["total_count"] and pages==info["total_pages"],"VERSION_INVENTORY_CHANGED")
        for v in r:
            i=v.get("id");a=v.get("annotations",{});b=v.get("bindings")
            n(mod.valid_id(i) and i not in records and isinstance(a,dict) and
              isinstance(b,list) and all(isinstance(x,dict) and isinstance(x.get("name"),str) and
              isinstance(x.get("type"),str) for x in b),"VERSION_INVENTORY_ROW_INCOMPLETE")
            tag=a.get("workers/tag","");n(isinstance(tag,str),"VERSION_TAG_INVALID")
            marker=any(x["name"] in (z.METADATA_BINDING,z.NPX_OPT_IN) or x["type"]=="version_metadata" for x in b)
            records[i]={"candidate_tag":tag if tag.startswith(TAG_PREFIX) else None,"version_marker":marker}
        if page==pages:break
    n(len(records)==total,"VERSION_INVENTORY_COUNT_MISMATCH")
    return records


def no_conflicting_candidate(records,incumbent):
    n(incumbent in records and not any(v["candidate_tag"] is not None or v["version_marker"]
      for v in records.values()),"EXISTING_OR_UNRESOLVED_VERSION_CANDIDATE_STOP")


def perform(t,d,evidence,directory,index,assets,admin,nonadmin,role_pin,token,record,
            *,env=None,clock=z.now,git_check=None):
    cap.private(os.environ if env is None else env)
    a,p=approval(d,clock())
    role.preconditions("incumbent",a,None,d["incumbent_html_sha256"],admin,nonadmin,token,role_pin,
      env=os.environ if env is None else env)
    m,capacity=gate(d,evidence,clock());raw=local_bytes(m["candidate"],directory);g.pins(index,assets)
    if git_check is None:git_check=z.GitLeaseCheck().check
    git_check(d["expected_main_sha"])
    pre=role.readback(t,"incumbent",a,None,d["incumbent_html_sha256"],admin,nonadmin,token,role_pin,
      env=os.environ if env is None else env)
    n(pre.get("role_bound_readback_complete") is True and
      pre.get("control_plane_before",{}).get("deployment_id")==p,"INCUMBENT_ROLE_PREFLIGHT_FAILED")
    incumbent=m["incumbent"]
    mod.module_pin(t,token,incumbent)
    vv=mod.get(t,mod.MODERN+a+"?include=modules",token,mod.MAX_BODY)
    z.bindings(vv,False,role_pin)
    before=z.history(t,token)
    n(before[0]["id"]==p and before[0]["versions"]=={a:100},"UPLOAD_POINTER_CHANGED")
    act.previews(t,token)
    inv=inventory(t,token);no_conflicting_candidate(inv,a)
    record({"event":"intent_before_upload_without_deployment","incumbent":before[0],
      "plan_sha256":d["evidence_sha256"]["plan"],"candidate_module_sha256":g.sha(raw),
      "existing_version_count":len(inv),"pre_upload_roster_sha256":g.sha(z.canonical(inv)),
      "pre_upload_history_sha256":g.sha(z.canonical(before)),
      "upload_approval_projection_sha256":g.sha(z.canonical(d)),
      "candidate_binding_contract_sha256":d["candidate_binding_contract_sha256"],
      "utc":clock().isoformat(),"independent_authority_origin_verified_by_code":False})
    git_check(d["expected_main_sha"])
    n(z.history(t,token)==before and inventory(t,token)==inv,"LAST_MOMENT_UPLOAD_DRIFT")
    act.previews(t,token);approval(d,clock());cap.capacity(capacity,clock())
    b=t.upload_once(token,a,m["candidate"],raw)
    record({"event":"upload_POST_returned_version_id","candidate_version":b,
      "ordinary_candidate_traffic_percent":None})
    # No further POST/DELETE even if outcome is unexpected. Inspect private
    # provider history, operator lease and existing production path; don't retry.
    n(mod.valid_id(b) and b not in inv,"CREATED_VERSION_ID_NOT_NEW")
    n(z.history(t,token)==before,"UPLOAD_UNEXPECTED_DEPLOYMENT_CHANGE")
    act.previews(t,token)
    manifest={**m,"candidate":{**m["candidate"],"version_id":b}}
    z.exact_versions(t,token,manifest,role_pin)
    new=inventory(t,token)
    expected={**inv,b:{"candidate_tag":TAG_PREFIX+g.sha(raw),"version_marker":True}}
    n(new==expected,"POST_UPLOAD_VERSION_INVENTORY_DRIFT")
    pp=role.readback(t,"incumbent",a,None,d["incumbent_html_sha256"],admin,nonadmin,token,role_pin,
      env=os.environ if env is None else env)
    n(pp.get("role_bound_readback_complete") is True and
      pp.get("control_plane_before",{}).get("deployment_id")==p,"POST_UPLOAD_INCUMBENT_ROLE_FAILED")
    git_check(d["expected_main_sha"])
    n(z.history(t,token)==before and clock()<mod.timestamp(d["expires_utc"]),"POST_UPLOAD_POINTER_OR_LEASE_CHANGED")
    act.previews(t,token)
    result={"event":"actual_uploaded_version_readback_no_deployment","candidate_version":b,
      "incumbent_deployment":before[0],"candidate_module_sha256":g.sha(raw),
      "manifest":manifest,"existing_default_root_and_denials_verified":True,
      "candidate_binding_contract_sha256":d["candidate_binding_contract_sha256"],
      "candidate_ordinary_traffic_percent":0,"candidate_hosted_reads_verified":False,
      "canonical_admitted_rows":0,"production_acceptance":False}
    record(result)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private-existing-operator-execute",required=True,action="store_true")
    p.add_argument("--approval",required=True,type=Path);p.add_argument("--approval-sha256",required=True)
    for k in sorted(FILES):p.add_argument("--"+k,required=True,type=Path)
    for k in ("candidate-dir","index","assets","journal","post-upload-manifest"):
        p.add_argument("--"+k,required=True,type=Path)
    a=p.parse_args();j=None
    try:
        cap.private(os.environ)
        d=cap.read(a.approval_sha256,a.approval);evidence={}
        for k in FILES:
            with getattr(a,k).open("rb") as f:evidence[k]=f.read(cap.MAX_BYTES+1)
        n(not a.post_upload_manifest.exists(),"OUTPUT_MANIFEST_ALREADY_EXISTS")
        token=os.environ.pop("CLOUDFLARE_API_TOKEN","")
        admin=os.environ.pop("NPX_EXISTING_ACCESS_COOKIE","")
        nonadmin=os.environ.pop("NPX_EXISTING_NONADMIN_ACCESS_COOKIE","")
        role_pin=os.environ.pop("NPX_EXISTING_ADMIN_EMAIL_SHA256","")
        j=z.Journal(a.journal)
        out=perform(Transport(),d,evidence,a.candidate_dir,a.index,a.assets,admin,nonadmin,role_pin,token,j.append)
        sha=cap.write(a.post_upload_manifest,out["manifest"])
        j.append({"event":"new_manifest_written_private_operator_readback","manifest_sha256":sha})
        return 0
    except Exception:
        if j:j.append({"event":"BLOCKED_OR_UNCERTAIN_STOP_NO_RETRY_PRIVATE_PROVIDER_RECONCILIATION_REQUIRED","utc":g.now()})
        return 2
    finally:
        if j:j.close()

if __name__=="__main__":raise SystemExit(main())
