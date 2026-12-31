#!/usr/bin/env python3
"""Existing private operator: execute ONLY authorized A100/B0 stage or A100 restore.

This is the missing control-plane action, not another offline witness. No upload,
B100 activation, force, config/secret/route/preview changes, CI, or new account.
Requires independently pinned actual operator/QA lease records and existing
access. Cloudflare has no compare-and-swap deployment expected-ID field; the
exclusive external shared-Worker deployment lease is indispensable. If POST
outcome is uncertain do not repeat: inspect actual deployment history privately.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import urllib.error
import urllib.request

import npx_initial_wan_gate as g
import npx_zero_traffic_stage_gate as s
import private_role_bound_stage as role
import private_module_rollback_gate as mod
import private_stage_cpu_capacity as cap

DEPLOYMENTS = g.CF + "/deployments"
MAX_BODY = 2_000_000
MAX_LEASE_SECONDS = 2700
SCRIPT_DATE = "2026-11-24"
METADATA_BINDING = "CF_VERSION_METADATA"
NPX_OPT_IN = "NPX_ADMIN_PREVIEW_ENABLED"
GIT_API = "https://api.github.com/repos/cstrohwork/aibank"
AUTH_BINDINGS = {"CF_ACCESS_AUD", "ADMIN_EMAIL_SHA256"}


def need(x, label):
    if not x:
        raise g.GateError(label)


def now():
    return dt.datetime.now(dt.timezone.utc)


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":")).encode()


def candidate_extra_bindings():
    """Candidate-only configuration, not access policy or incumbent mutation."""
    return [{"name":METADATA_BINDING,"type":"version_metadata"},
            {"name":NPX_OPT_IN,"type":"plain_text","text":"true"}]


def candidate_binding_contract_sha256():
    # Bind review to exact inherited auth names, no production auth values.
    return g.sha(canonical({"inherit_from_exact_incumbent":sorted(AUTH_BINDINGS),
                            "candidate_only":candidate_extra_bindings(),
                            "incumbent_extra_bindings":[],"ordinary_candidate_traffic_before_stage":0}))


def approval(d, phase, current_time, manifest_pin, capacity_pin):
    keys={"schema","scope","worker","phase","incumbent_version","candidate_version",
          "expected_deployment_id","expected_main_sha","incumbent_html_sha256","manifest_sha256",
          "capacity_projection_sha256","watch_exclusive_lease_sha256",
          "independent_qa_authorization_sha256","candidate_binding_contract_sha256","not_before_utc","expires_utc"}
    need(set(d)==keys and type(d["schema"]) is int and d["schema"]==1 and
         d["scope"]=="205-row-npx-annual-witness" and d["worker"]==cap.SCRIPT
         and d["phase"]==phase and phase in ("stage","restore"),"WRONG_APPROVAL_SCOPE")
    need(d["candidate_binding_contract_sha256"]==candidate_binding_contract_sha256(),
         "CANDIDATE_BINDING_CONTRACT_REVIEW_REQUIRED")
    a,b,p=d["incumbent_version"],d["candidate_version"],d["expected_deployment_id"]
    need(all(mod.valid_id(x) for x in (a,b,p)) and a!=b,"INVALID_VERSION_OR_DEPLOYMENT")
    need(all(mod.valid_sha(d[k]) for k in ("incumbent_html_sha256","manifest_sha256",
         "watch_exclusive_lease_sha256","independent_qa_authorization_sha256"))
         and d["manifest_sha256"]==manifest_pin and isinstance(d["expected_main_sha"],str)
         and mod.COMMIT.fullmatch(d["expected_main_sha"]),"INDEPENDENT_EXACT_APPROVAL_PINS_REQUIRED")
    need(d["capacity_projection_sha256"]==capacity_pin and
         (mod.valid_sha(capacity_pin) if phase=="stage" else capacity_pin is None),
         "CAPACITY_PIN_MISMATCH")
    begin,end=mod.timestamp(d["not_before_utc"]),mod.timestamp(d["expires_utc"])
    need(begin<=current_time<end and 0<(end-begin).total_seconds()<=MAX_LEASE_SECONDS
         and (end-current_time).total_seconds()>=(600 if phase=="stage" else 30),
         "EXCLUSIVE_LEASE_EXPIRED_OR_TOO_SHORT")
    return a,b,p


def bindings(v, candidate, reviewed_admin_sha):
    """This specific Worker should have only its two existing plain auth vars plus
    the candidate-only explicit N-PX opt-in and read-only version metadata. Do not infer hidden
    secret values or accept the synthetic dry-run config."""
    need(v.get("compatibility_date")==SCRIPT_DATE and v.get("compatibility_flags",[])==[]
         and v.get("urls")==[],"RUNTIME_OR_PREVIEW_SETTINGS_DRIFT")
    actual=v.get("bindings")
    need(isinstance(actual,list),"VERSION_BINDINGS_UNAVAILABLE")
    seen={}
    for x in actual:
        n=x.get("name")
        need(isinstance(n,str) and n not in seen,"INVALID_BINDING_ROSTER")
        seen[n]=x
    want=AUTH_BINDINGS|({METADATA_BINDING,NPX_OPT_IN} if candidate else set())
    need(set(seen)==want,"UNREVIEWED_BINDING_OR_SECRET_PRESENT")
    for n in AUTH_BINDINGS:
        x=seen[n]
        need(set(x)=={"name","type","text"} and x["type"]=="plain_text"
             and mod.valid_sha(x["text"]),"AUTH_BINDING_INVALID_OR_NOT_VISIBLE")
    need(seen["ADMIN_EMAIL_SHA256"]["text"]==reviewed_admin_sha,
         "ACTUAL_ADMIN_PIN_MISMATCH")
    if candidate:
        need(seen[METADATA_BINDING]=={"name":METADATA_BINDING,"type":"version_metadata"},
             "VERSION_METADATA_BINDING_MISMATCH")
        need(seen[NPX_OPT_IN]=={"name":NPX_OPT_IN,"type":"plain_text","text":"true"},
             "CANDIDATE_OPT_IN_BINDING_MISMATCH")
    # Existing config must agree in memory only; no raw binding values in journal.
    return {n:seen[n]["text"] for n in AUTH_BINDINGS}


def exact_versions(t, token, m, reviewed_admin_sha):
    # Provider module digests are verified independently of the local artifact.
    # Reuse actual modern version metadata separately for runtime/binding checks.
    proofs=mod.two_modules(t,token,m)
    aa=mod.get(t,mod.MODERN+m["incumbent"]["version_id"]+"?include=modules",token,mod.MAX_BODY)
    bb=mod.get(t,mod.MODERN+m["candidate"]["version_id"]+"?include=modules",token,mod.MAX_BODY)
    a=bindings(aa,False,reviewed_admin_sha)
    b=bindings(bb,True,reviewed_admin_sha)
    need(a==b,"AUTH_CONFIGURATION_PARITY_FAILED")
    # No new or changed stateful/resource config permitted for this static witness.
    for k in ("assets","containers","exports","cache_options","limits","placement",
              "observability","usage_model","tail_consumers","logpush"):
        need(aa.get(k)==bb.get(k),"UNREVIEWED_RUNTIME_CONFIGURATION_CHANGE")
    return proofs


def row(x):
    vs=x.get("versions")
    need(mod.valid_id(x.get("id")) and isinstance(vs,list) and 1<=len(vs)<=2
         and all(type(v.get("percentage")) is int and mod.valid_id(v.get("version_id"))
                 for v in vs),"INVALID_PROVIDER_ROSTER")
    values={v["version_id"]:v["percentage"] for v in vs}
    need(len(values)==len(vs) and sum(values.values())==100,"INVALID_PROVIDER_ROSTER")
    return {"id":x["id"],"created_on":mod.timestamp(x["created_on"]).isoformat(),
            "versions":values}


def history(t,token):
    d=mod.get(t,DEPLOYMENTS,token,MAX_BODY)
    ds=d.get("deployments")
    need(isinstance(ds,list) and ds,"NO_PROVIDER_DEPLOYMENT")
    return [row(x) for x in ds[:2]]


def roster_for(phase,a,b):
    return ({a:100},{a:100,b:0}) if phase=="stage" else ({a:100,b:0},{a:100})


def read_pointer(t,token,phase,a,b,expected):
    prior,new=roster_for(phase,a,b)
    before=history(t,token)[0]
    need(before["id"]==expected and before["versions"]==prior,"CURRENT_DEPLOYMENT_DRIFT")
    sub=mod.get(t,g.CF+"/subdomain",token,65536)
    need(sub.get("enabled") is False and sub.get("previews_enabled") is False,
         "EXISTING_PREVIEW_SETTINGS_CHANGED")
    return before,new


class GitLeaseCheck:
    """Public read only: no Git credentials or provider token ever sent here.
    This is additional drift detection, not a substitute for Watch's actual
    exclusive lease. Rate limiting or incomplete workflow reads block action.
    """
    def __init__(self):
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),g.NoRedirect())

    def get(self,path):
        url=GIT_API+path
        req=urllib.request.Request(url,headers={"Accept":"application/vnd.github+json",
                   "User-Agent":"CapitalSignal-NPX-private-release-lease",
                   "Accept-Encoding":"identity"})
        with self.opener.open(req,timeout=10) as resp:
            raw=resp.read(MAX_BODY+1)
            need(resp.status==200 and resp.geturl()==url and len(raw)<=MAX_BODY,
                 "GIT_LEASE_READ_UNAVAILABLE")
        return mod.decode(raw)

    def check(self,expected_main):
        def check_head():
            d=self.get("/git/ref/heads/main")
            need(d.get("ref")=="refs/heads/main" and d.get("object",{}).get("type")=="commit"
                 and d["object"]["sha"]==expected_main,"CURRENT_GIT_MAIN_MOVED")
        check_head()
        # All active states of the existing shared private-dashboard writer;
        # exact full result counts avoid treating an empty first page as complete.
        for status in ("queued","in_progress","waiting","requested","pending"):
            d=self.get("/actions/runs?status="+status+"&per_page=100")
            runs=d.get("workflow_runs")
            need(isinstance(runs,list) and type(d.get("total_count")) is int and
                 d["total_count"]==len(runs)<=100,"ACTIVE_JOB_INVENTORY_INCOMPLETE")
            need(all(isinstance(x.get("path"),str) and
                 x["path"].split("@",1)[0]!=".github/workflows/deploy-private-dashboard.yml"
                 for x in runs),"SHARED_DASHBOARD_DEPLOY_ACTIVE_OR_UNKNOWN")
        check_head()


class Transport(mod.Transport):
    def deploy_once(self,token,phase,a,b):
        """Fixed single POST, no force/retry/redirect/proxy; no raw diagnostics."""
        need(phase in ("stage","restore") and mod.valid_id(a) and mod.valid_id(b)
             and a!=b,"UNAPPROVED_CONTROL_PLANE_POST")
        need(isinstance(token,str) and token and len(token)<=4096
             and "\r" not in token and "\n" not in token,"CONTROL_TOKEN_INVALID")
        _,new=roster_for(phase,a,b)
        request=urllib.request.Request(DEPLOYMENTS,method="POST",headers={
            "Authorization":"Bearer "+token,"Content-Type":"application/json",
            "Accept":"application/json","Accept-Encoding":"identity"},
            data=canonical({"strategy":"percentage","versions":[
                {"version_id":k,"percentage":v} for k,v in new.items()]}))
        try:
            with self.opener.open(request,timeout=20) as res:
                raw=res.read(MAX_BODY+1)
                need(res.status in (200,201) and res.geturl()==DEPLOYMENTS and
                     len(raw)<=MAX_BODY,"POST_RESPONSE_UNVERIFIED")
            d=mod.decode(raw)
            need(d.get("success") is True and isinstance(d.get("result"),dict),
                 "POST_RESPONSE_UNVERIFIED")
            r=row(d["result"])
            need(r["versions"]==new,"POST_ROSTER_UNVERIFIED")
            return r
        except Exception:
            # HTTP 4xx/5xx, timeout or ambiguous response is not permission to
            # retry, round 0% to a positive percentage, or force deployment.
            raise g.GateError("POST_OUTCOME_UNCERTAIN_OR_REJECTED_STOP_AND_READ_HISTORY") from None


class Journal:
    def __init__(self,path):
        self.fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    def append(self,x):
        b=canonical(x)+b"\n"
        with os.fdopen(os.dup(self.fd),"ab") as f:
            f.write(b);f.flush();os.fsync(f.fileno())
    def close(self):os.close(self.fd)


def perform(t,phase,reviewed,approval_pin,mpin,mraw,candidate_dir,capacity,capacity_pin,
            admin,nonadmin,role_pin,token,record,*,env=None,clock=now,git_check=None):
    """No POST until independent records, fresh actual role & capacity, exact
    versions/config, actual current pointer, and durable intent all pass.
    restore is only B0 removal; it need not wait on failed stage CPU/browser.
    """
    env=os.environ if env is None else env
    cap.private(env)
    need(mod.valid_sha(approval_pin),"APPROVAL_FILE_PIN_REQUIRED")
    a,b,expected=approval(reviewed,phase,clock(),mpin,capacity_pin)
    # Restore may be necessary after stage auth/CPU failed. It does not require
    # successful candidate reads or another capacity envelope, but still demands
    # exact incumbent config/module, existing token, explicit lease/QA authority.
    need(isinstance(token,str) and token and len(token)<=4096 and
         "\r" not in token and "\n" not in token and mod.valid_sha(role_pin),
         "EXISTING_CONTROL_ACCESS_REQUIRED")
    m=mod.manifest(mraw,mpin,a,b)
    mod.check_local_candidate(m,candidate_dir)
    if git_check is None:git_check=GitLeaseCheck().check
    if phase=="stage":
        need(m["incumbent"]["source_commit"]==reviewed["expected_main_sha"],
             "INCUMBENT_MODULE_SOURCE_NOT_CURRENT_MAIN")
    git_check(reviewed["expected_main_sha"])
    if phase=="stage":
        cap.capacity(capacity,clock())
        # Actual private distinct roles, expected incumbent root and A100 roster.
        d=role.readback(t,"incumbent",a,None,reviewed["incumbent_html_sha256"],
                         admin,nonadmin,token,role_pin,env=env)
        need(d.get("role_bound_readback_complete") is True and
             d.get("provider_roster_readback_complete") is True and
             d["control_plane_before"]["deployment_id"]==expected,
             "ACTUAL_INCUMBENT_ROLE_PREFLIGHT_FAILED")
        exact_versions(t,token,m,role_pin)
    else:
        # Removing B@0 must remain possible if B's bindings or browser failed.
        # But never restore a version whose actual known incumbent bytes/auth
        # config or current roster changed.
        mod.module_pin(t,token,m["incumbent"])
        v=mod.get(t,mod.MODERN+a+"?include=modules",token,mod.MAX_BODY)
        bindings(v,False,role_pin)
    before,new=read_pointer(t,token,phase,a,b,expected)
    approval(reviewed,phase,clock(),mpin,capacity_pin)
    if phase=="stage":cap.capacity(capacity,clock())
    record({"event":"intent_before_POST","phase":phase,"utc":clock().isoformat(),
            "previous_deployment":before,"target_roster":new,
            "module_manifest_sha256":mpin,"approval_projection_file_sha256":approval_pin,
            "candidate_binding_contract_sha256":reviewed["candidate_binding_contract_sha256"],
            "expected_main_sha":reviewed["expected_main_sha"],
            "independent_authority_origin_verified_by_code":False})
    # Last compare immediately before POST; external lease, not this read, is
    # what prevents the remaining race. No provider compare-and-swap exists.
    git_check(reviewed["expected_main_sha"])
    check,_=read_pointer(t,token,phase,a,b,expected)
    need(check==before,"LAST_MOMENT_DEPLOYMENT_DRIFT")
    approval(reviewed,phase,clock(),mpin,capacity_pin)
    returned=t.deploy_once(token,phase,a,b)
    record({"event":"POST_returned_exact_roster","phase":phase,"deployment":returned})
    observed=history(t,token)
    need(len(observed)==2 and observed[0]==returned and observed[1]==before and
         returned["id"]!=before["id"] and
         mod.timestamp(returned["created_on"])>mod.timestamp(before["created_on"]),
         "POST_READBACK_OR_IMMEDIATE_HISTORY_NOT_EXACT")
    sub=mod.get(t,g.CF+"/subdomain",token,65536)
    need(sub.get("enabled") is False and sub.get("previews_enabled") is False,
         "POST_PREVIEW_SETTINGS_CHANGED")
    result={"event":"actual_control_plane_transition_readback","phase":phase,
            "prior":before,"current":returned,"utc":clock().isoformat(),
            "candidate_binding_contract_sha256":reviewed["candidate_binding_contract_sha256"],
            "ordinary_candidate_traffic_percent":0,"new_canonical_rows":0,
            "production_activation":False,"actual_host_acceptance":False,
            "actual_rollback_acceptance":False,
            "independent_release_approval_verified_by_code":False}
    record(result)
    return result


def evidence_file(path, pin):
    need(mod.valid_sha(pin),"EXTERNAL_REVIEW_PIN_REQUIRED")
    with path.open("rb") as f:
        raw=f.read(cap.MAX_BYTES+1)
    need(0<len(raw)<=cap.MAX_BYTES and g.sha(raw)==pin,"EXTERNAL_REVIEW_BYTES_MISMATCH")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private-existing-operator-execute",required=True,action="store_true")
    p.add_argument("--phase",choices=("stage","restore"),required=True)
    p.add_argument("--approved-lease-projection",required=True,type=Path)
    p.add_argument("--approved-lease-projection-sha256",required=True)
    p.add_argument("--watch-lease-evidence",required=True,type=Path)
    p.add_argument("--independent-qa-evidence",required=True,type=Path)
    p.add_argument("--manifest",required=True,type=Path)
    p.add_argument("--manifest-sha256",required=True)
    p.add_argument("--candidate-module-dir",required=True,type=Path)
    p.add_argument("--capacity",type=Path);p.add_argument("--capacity-sha256")
    p.add_argument("--private-journal",required=True,type=Path)
    a=p.parse_args()
    j=None
    try:
        cap.private(os.environ)
        reviewed=cap.read(a.approved_lease_projection_sha256,a.approved_lease_projection)
        evidence_file(a.watch_lease_evidence,reviewed["watch_exclusive_lease_sha256"])
        evidence_file(a.independent_qa_evidence,reviewed["independent_qa_authorization_sha256"])
        capacity=cap.read(a.capacity_sha256,a.capacity) if a.phase=="stage" else None
        need(a.phase=="stage" or a.capacity is None,"RESTORE_CAPACITY_NOT_REQUIRED")
        mraw=mod.read_file(a.manifest)
        approval(reviewed,a.phase,now(),a.manifest_sha256,a.capacity_sha256)
        token=os.environ.pop("CLOUDFLARE_API_TOKEN","")
        admin=os.environ.pop("NPX_EXISTING_ACCESS_COOKIE","")
        nonadmin=os.environ.pop("NPX_EXISTING_NONADMIN_ACCESS_COOKIE","")
        role_pin=os.environ.pop("NPX_EXISTING_ADMIN_EMAIL_SHA256","")
        j=Journal(a.private_journal)
        perform(Transport(),a.phase,reviewed,a.approved_lease_projection_sha256,a.manifest_sha256,mraw,
                a.candidate_module_dir,capacity,a.capacity_sha256,admin,nonadmin,
                role_pin,token,j.append)
        return 0
    except Exception:
        # Private journal only, fixed categorical failure; if intent or
        # returned-roster exists actual history MUST be inspected, no retry.
        if j:j.append({"event":"BLOCKED_OR_UNCERTAIN_STOP_NO_RETRY","utc":now().isoformat()})
        return 2
    finally:
        if j:j.close()

if __name__=="__main__":raise SystemExit(main())
