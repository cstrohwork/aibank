#!/usr/bin/env python3
"""Read-only recovery of one uncertain private #52 upload.

Requires a privately retained fsynced intent, independent fresh Watch/QA authority,
exact same main/plan and actual provider evidence. No create, deployment, delete,
retry, credential change, candidate activation or canonical admission. An absent
candidate does NOT prove that the original POST had no effect.
"""
import argparse
import os
import re
from pathlib import Path
import stat

import private_witness_upload as u

z,cap,role,mod,act,g,n=u.z,u.cap,u.role,u.mod,u.act,u.g,u.n
FILES=u.FILES|{"prior_journal"}
PHASE="reconcile_upload_read_only"
INTENT="intent_before_upload_without_deployment"
RETURNED="upload_POST_returned_version_id"
BLOCK="BLOCKED_OR_UNCERTAIN_STOP_NO_RETRY_PRIVATE_PROVIDER_RECONCILIATION_REQUIRED"
DONE="actual_uploaded_version_readback_no_deployment"


class ReadOnlyTransport(mod.Transport):
    # Only GET. Deliberately does not inherit the mutation-capable adapter.
    list_page=u.Transport.list_page


def prior(raw,d,m,clock):
    """No legacy count-only receipt, no invented intent and no retry authorization."""
    n(0<len(raw)<=cap.MAX_BYTES and raw.endswith(b"\n"),"PRIOR_JOURNAL_INCOMPLETE")
    lines=raw.splitlines()
    n(1<=len(lines)<=3 and all(len(x)>0 for x in lines),"PRIOR_JOURNAL_EVENT_COUNT_INVALID")
    rows=[mod.decode(x) for x in lines]
    n(all(isinstance(x,dict) and z.canonical(x)==line for x,line in zip(rows,lines)),
      "PRIOR_JOURNAL_NOT_EXACT_CANONICAL")
    i=rows[0]
    n(set(i)=={"event","incumbent","plan_sha256","candidate_module_sha256","existing_version_count",
        "pre_upload_roster_sha256","pre_upload_history_sha256","upload_approval_projection_sha256",
        "candidate_binding_contract_sha256","utc","independent_authority_origin_verified_by_code"} and i["event"]==INTENT,
      "PRIOR_UPLOAD_INTENT_WITH_ROSTER_PIN_REQUIRED")
    digest=m["candidate"]["modules"][0]["sha256"]
    n(i["plan_sha256"]==d["evidence_sha256"]["plan"] and
      i["candidate_module_sha256"]==digest and
      i["candidate_binding_contract_sha256"]==d["candidate_binding_contract_sha256"]==z.candidate_binding_contract_sha256() and
      all(mod.valid_sha(i[k]) for k in ("pre_upload_roster_sha256","pre_upload_history_sha256",
      "upload_approval_projection_sha256")) and i["independent_authority_origin_verified_by_code"] is False and
      type(i["existing_version_count"]) is int and 0<i["existing_version_count"]<u.PAGE_SIZE*u.MAX_PAGES,
      "PRIOR_INTENT_PIN_MISMATCH")
    a,p=d["incumbent_version"],d["expected_deployment_id"]
    inc=i["incumbent"]
    n(set(inc)=={"id","created_on","versions"} and inc["id"]==p and inc["versions"]=={a:100},
      "PRIOR_INCUMBENT_NOT_EXACT")
    written=mod.timestamp(i["utc"])
    n(mod.timestamp(inc["created_on"])<=written<=clock,"PRIOR_INTENT_CLOCK_INVALID")
    # Normal journal ordering: intent, optional returned ID, optional stop.
    # A completed upload readback/manifest is not an unresolved upload.
    tail=rows[1:]
    b=None
    if tail and tail[0].get("event")==RETURNED:
        v=tail.pop(0)
        n(set(v)=={"event","candidate_version","ordinary_candidate_traffic_percent"}
          and mod.valid_id(v["candidate_version"]) and v["candidate_version"]!=a
          and v["ordinary_candidate_traffic_percent"] is None,"PRIOR_RETURNED_ID_INVALID")
        b=v["candidate_version"]
    if tail:
        n(len(tail)==1 and set(tail[0])=={"event","utc"} and tail[0]["event"]==BLOCK and
          written<=mod.timestamp(tail[0]["utc"])<=clock,"PRIOR_JOURNAL_NOT_UNRESOLVED")
    return i,b


def validate(d,e,clock):
    u.approval(d,clock,phase=PHASE,files=FILES)
    pin=d["evidence_sha256"]
    n(set(e)==FILES and all(0<len(v)<=cap.MAX_BYTES and g.sha(v)==pin[k] for k,v in e.items()),
      "RECONCILE_EVIDENCE_BYTES_MISMATCH")
    m=u.plan_gate(d,e["plan"])
    i,b=prior(e["prior_journal"],d,m,clock)
    w,q=mod.decode(e["watch"]),mod.decode(e["qa"])
    uri=re.compile(r"https://github\.com/cstrohwork/aibank/issues/[0-9]+#issuecomment-[0-9]+\Z")
    common=("scope","worker","expected_main_sha","incumbent_version","expected_deployment_id",
            "not_before_utc","expires_utc")
    n(all(isinstance(x.get("source_url"),str) and uri.fullmatch(x["source_url"]) for x in (w,q))
      and w["source_url"]!=q["source_url"] and all(w.get(k)==d[k] for k in common)
      and all(q.get(k)==d[k] for k in common) and
      all(x.get("plan_sha256")==pin["plan"] and x.get("prior_journal_sha256")==pin["prior_journal"]
          and x.get("capacity_sha256")==pin["capacity"] and
          x.get("upload_approval_projection_sha256")==i["upload_approval_projection_sha256"]
          and x.get("candidate_binding_contract_sha256")==d["candidate_binding_contract_sha256"]
          for x in (w,q)), "RECONCILE_INDEPENDENT_EXACT_AUTHORITY_REQUIRED")
    n(w.get("exclusive_shared_worker_lease") is True and
      w.get("only_unresolved_intent_is_this_exact_journal") is True and
      w.get("actions")==["reconcile_exact_prior_upload_read_only"] and
      q.get("approved_exact_prior_upload_reconciliation_only") is True and
      q.get("index_sha256")==g.INDEX and q.get("accession")==m["scope_accession"] and
      type(q.get("approved_witness_rows")) is int and q["approved_witness_rows"]==205 and
      type(q.get("held_rows_authorized")) is int and q["held_rows_authorized"]==0 and
      type(q.get("canonical_rows_authorized")) is int and q["canonical_rows_authorized"]==0 and
      all(q.get(k) is True for k in ("raw_sql_coverage_reviewed","amendment_identity_notice_reviewed",
          "actual_compiled_bytes_security_regression_reviewed","existing_access_only")),
      "RECONCILE_SCOPE_OR_AUTHORIZATION_BLOCKED")
    capacity=mod.decode(e["capacity"]);cap.capacity(capacity,clock)
    return m,i,b,capacity


def exact_candidate(inv,i,b,a,digest):
    """Recover only a unique additional exact tagged+marked B, all pre-IDs conserved."""
    n(a in inv,"INCUMBENT_VERSION_MISSING")
    matches=[k for k,v in inv.items() if v["candidate_tag"] is not None or v["version_marker"]]
    n(len(matches)==1 and matches[0]!=a,"NO_UNIQUE_CANDIDATE_STOP_NO_RETRY")
    candidate=matches[0]
    n((b is None or candidate==b) and inv[candidate]=={
        "candidate_tag":u.TAG_PREFIX+digest,"version_marker":True},"CANDIDATE_ID_TAG_MARKER_MISMATCH")
    base={k:v for k,v in inv.items() if k!=candidate}
    u.no_conflicting_candidate(base,a)
    n(len(base)==i["existing_version_count"] and g.sha(z.canonical(base))==i["pre_upload_roster_sha256"],
      "PRE_UPLOAD_VERSION_ROSTER_DRIFT")
    return candidate


def perform(t,d,e,directory,index,assets,admin,nonadmin,role_pin,token,record,
            *,env=None,clock=z.now,git_check=None):
    env=os.environ if env is None else env
    cap.private(env)
    a,p=u.approval(d,clock(),phase=PHASE,files=FILES)
    role.preconditions("incumbent",a,None,d["incumbent_html_sha256"],admin,nonadmin,token,role_pin,env=env)
    m,i,b,capacity=validate(d,e,clock())
    raw=u.local_bytes(m["candidate"],directory);g.pins(index,assets)
    git_check=(z.GitLeaseCheck().check if git_check is None else git_check)
    git_check(d["expected_main_sha"])
    history=z.history(t,token)
    n(history[0]==i["incumbent"] and g.sha(z.canonical(history))==i["pre_upload_history_sha256"],
      "PRIOR_UPLOAD_DEPLOYMENT_HISTORY_DRIFT")
    act.previews(t,token)
    inv=u.inventory(t,token);b=exact_candidate(inv,i,b,a,g.sha(raw))
    manifest={**m,"candidate":{**m["candidate"],"version_id":b}}
    z.exact_versions(t,token,manifest,role_pin)
    v=mod.get(t,mod.MODERN+b+"?include=modules",token,mod.MAX_BODY)
    n(v.get("annotations",{}).get("workers/tag")==u.TAG_PREFIX+g.sha(raw),
      "ACTUAL_CANDIDATE_DETAIL_TAG_DRIFT")
    pre=role.readback(t,"incumbent",a,None,d["incumbent_html_sha256"],
                       admin,nonadmin,token,role_pin,env=env)
    n(pre.get("role_bound_readback_complete") is True and
      pre.get("provider_roster_readback_complete") is True and
      pre.get("control_plane_before",{}).get("deployment_id")==p,
      "ACTUAL_INCUMBENT_ROLE_READBACK_FAILED")
    git_check(d["expected_main_sha"])
    n(z.history(t,token)==history and u.inventory(t,token)==inv,
      "PROVIDER_HISTORY_OR_ROSTER_CHANGED_DURING_RECONCILIATION")
    act.previews(t,token)
    u.approval(d,clock(),phase=PHASE,files=FILES);cap.capacity(capacity,clock())
    result={"event":"actual_prior_upload_reconciled_without_mutation",
        "prior_journal_sha256":d["evidence_sha256"]["prior_journal"],
        "incumbent_deployment":history[0],"candidate_version":b,
        "candidate_module_sha256":g.sha(raw),"manifest":manifest,
        "candidate_binding_contract_sha256":d["candidate_binding_contract_sha256"],
        "actual_module_bytes_and_bindings_verified":True,"existing_default_root_and_denials_verified":True,
        "provider_mutation_attempts":0,"candidate_ordinary_traffic_percent":0,
        "candidate_hosted_reads_verified":False,"canonical_admitted_rows":0,
        "production_acceptance":False,"retry_authorized":False,
        "independent_authority_origin_verified_by_code":False}
    record(result)
    return result


def private_journal(path):
    # Prior journal issued by the existing private operator, not a public artifact.
    # Refuse symlinks and validate the opened object, not a raced path.
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        n(stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and st.st_mode&0o077==0,
          "PRIVATE_OWNER_ONLY_JOURNAL_REQUIRED")
        return f.read(cap.MAX_BYTES+1)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private-existing-operator-read-only",required=True,action="store_true")
    p.add_argument("--approval",required=True,type=Path);p.add_argument("--approval-sha256",required=True)
    for k in sorted(FILES):p.add_argument("--"+k.replace("_","-"),required=True,type=Path)
    for k in ("candidate-dir","index","assets","journal","reconciled-manifest"):
        p.add_argument("--"+k,required=True,type=Path)
    a=p.parse_args();j=None
    try:
        cap.private(os.environ)
        d=cap.read(a.approval_sha256,a.approval);e={}
        for k in FILES:
            path=getattr(a,k)
            if k=="prior_journal":e[k]=private_journal(path)
            else:
                with path.open("rb") as f:e[k]=f.read(cap.MAX_BYTES+1)
        n(not a.reconciled_manifest.exists(),"OUTPUT_MANIFEST_ALREADY_EXISTS")
        token=os.environ.pop("CLOUDFLARE_API_TOKEN","")
        admin=os.environ.pop("NPX_EXISTING_ACCESS_COOKIE","")
        nonadmin=os.environ.pop("NPX_EXISTING_NONADMIN_ACCESS_COOKIE","")
        role_pin=os.environ.pop("NPX_EXISTING_ADMIN_EMAIL_SHA256","")
        j=z.Journal(a.journal)
        out=perform(ReadOnlyTransport(),d,e,a.candidate_dir,a.index,a.assets,
                    admin,nonadmin,role_pin,token,j.append)
        sha=cap.write(a.reconciled_manifest,out["manifest"])
        j.append({"event":"reconciled_manifest_written_private","manifest_sha256":sha,
                  "retry_authorized":False,"production_acceptance":False})
        return 0
    except Exception:
        if j:j.append({"event":"UNRESOLVED_READ_ONLY_NO_RETRY_NO_MUTATION","utc":g.now()})
        return 2
    finally:
        if j:j.close()


if __name__=="__main__":raise SystemExit(main())
