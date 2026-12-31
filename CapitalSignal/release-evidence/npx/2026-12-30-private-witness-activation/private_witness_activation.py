#!/usr/bin/env python3
"""Existing private operator only: exact approved A100 -> B100 witness activation.

The owner authorized bounded witness hosting, NOT canonical admission or wider
partitions. Actual stage, private role/browser/CPU, rehearsal restoration, raw
and SQL review, explicit QA and Watch exclusive release/rollback authority are
required. No upload/config/access/route mutation, public CI, force or retry.
Provider has no deployment CAS: independent external exclusive lease is required.
"""
import argparse
import os
import re
from pathlib import Path
import urllib.request

import private_stage_transition as z
import private_stage_cpu_capacity as cap
import private_module_rollback_gate as mod
import private_role_bound_stage as role
import npx_initial_wan_gate as g
import npx_zero_traffic_stage_gate as s

FILES = {"manifest", "stage_role", "stage_browser", "stage_module", "stage_cpu",
         "restore_action", "restore_module", "capacity", "watch", "qa"}
SCOPE = "205-row-npx-annual-witness"
n = z.need


def approval(d, clock):
    keys = {"schema","scope","worker","phase","incumbent_version","candidate_version",
            "restored_deployment_id","staged_deployment_id","expected_main_sha",
            "incumbent_html_sha256","index_sha256","evidence_sha256",
            "authorized_served_witness_rows","held_rows_authorized",
            "canonical_rows_authorized","rollback_to_exact_incumbent_authorized",
            "candidate_binding_contract_sha256","not_before_utc","expires_utc"}
    n(set(d)==keys and type(d["schema"]) is int and d["schema"]==1 and
      d["scope"]==SCOPE and d["worker"]==cap.SCRIPT and d["phase"]=="activate",
      "ACTIVATION_SCOPE_INVALID")
    n(d["candidate_binding_contract_sha256"]==z.candidate_binding_contract_sha256(),
      "CANDIDATE_BINDING_CONTRACT_REVIEW_REQUIRED")
    a,b,r,st=(d[k] for k in ("incumbent_version","candidate_version",
                             "restored_deployment_id","staged_deployment_id"))
    n(all(mod.valid_id(x) for x in (a,b,r,st)) and a!=b and r!=st,
      "EXACT_VERSION_AND_REHEARSAL_IDS_REQUIRED")
    n(d["index_sha256"]==g.INDEX and mod.valid_sha(d["incumbent_html_sha256"]) and
      isinstance(d["expected_main_sha"],str) and mod.COMMIT.fullmatch(d["expected_main_sha"]) and
      set(d["evidence_sha256"])==FILES and all(mod.valid_sha(v) for v in d["evidence_sha256"].values()),
      "EXACT_ACTIVATION_PINS_REQUIRED")
    n(type(d["authorized_served_witness_rows"]) is int and d["authorized_served_witness_rows"]==205 and
      type(d["held_rows_authorized"]) is int and d["held_rows_authorized"]==0 and
      type(d["canonical_rows_authorized"]) is int and d["canonical_rows_authorized"]==0 and
      d["rollback_to_exact_incumbent_authorized"] is True, "REVIEW_ONLY_OR_WIDER_ADMISSION_FORBIDDEN")
    begin,end=mod.timestamp(d["not_before_utc"]),mod.timestamp(d["expires_utc"])
    n(begin<=clock<end and 0<(end-begin).total_seconds()<=z.MAX_LEASE_SECONDS and
      (end-clock).total_seconds()>=600,"EXCLUSIVE_ACTIVATION_AND_ROLLBACK_WINDOW_TOO_SHORT")
    return a,b,r,st


def gate(d, evidence, clock):
    a,b,r,st=approval(d,clock)
    n(set(evidence)==FILES and all(0<len(raw)<=cap.MAX_BYTES and
      g.sha(raw)==d["evidence_sha256"][k] for k,raw in evidence.items()),"PRIVATE_REVIEW_BYTES_MISMATCH")
    pin=d["evidence_sha256"]; m=mod.manifest(evidence["manifest"],pin["manifest"],a,b)
    n(m["incumbent"]["source_commit"]==d["expected_main_sha"],"INCUMBENT_NOT_CURRENT_MAIN")
    stage,rs=mod.browser_evidence(evidence["stage_role"],evidence["stage_browser"],a,b)
    p=mod.decode(evidence["stage_module"]); q=mod.decode(evidence["restore_module"])
    # Use actual reviewed restoration action and its immediately preceding stage.
    prior,action,old=mod.verify_record(evidence["restore_action"],pin["restore_action"],
                                          evidence["stage_module"],a,b,pin["manifest"])
    n(stage["incumbent_html_sha256"]==d["incumbent_html_sha256"] and
      rs["deployment_id"]==st==old["deployment_id"] and
      action["restored_deployment_id"]==r and
      p["role_stage_receipt_sha256"]==pin["stage_role"] and
      p["browser_receipt_sha256"]==pin["stage_browser"] and
      p["incumbent_html_sha256"]==d["incumbent_html_sha256"],"STAGE_PROOF_LINK_MISMATCH")
    n(q.get("schema")==1 and q.get("phase")=="rollback" and
      q.get("manifest_sha256")==pin["manifest"] and q.get("incumbent")==a and q.get("candidate")==b and
      q.get("index_sha256")==g.INDEX and q.get("incumbent_html_sha256")==d["incumbent_html_sha256"] and
      q.get("prior_stage_module_receipt_sha256")==pin["stage_module"] and
      q.get("operator_action_record_sha256")==pin["restore_action"] and
      all(q.get(k) is True for k in ("exact_module_readback_complete",
          "actual_provider_rollback_transition_verified","rollback_default_and_stale_selector_inactive",
          "distinct_roles_and_incumbent_root_rechecked")) and
      q.get("rollback_anonymous_denials")==4 and q.get("canonical_admission") is False and
      q.get("production_writes") is False and q["modules"]==p["modules"] and
      q["history"]["previous"]==old and q["history"]["current"]["deployment_id"]==r and
      q["history"]["current"]["version_percentages"]=={a:100},
      "ACTUAL_RESTORATION_PROOF_INCOMPLETE")
    n(0<=(clock-mod.timestamp(q["finished_utc"])).total_seconds()<=900 and
      mod.timestamp(q["history"]["current"]["created_on"])>mod.timestamp(old["created_on"]),
      "RESTORATION_STALE_OR_OUT_OF_ORDER")
    c=mod.decode(evidence["stage_cpu"])
    n(c.get("structural_cpu_and_capacity_join_complete") is True and
      c.get("candidate_version")==b and c.get("deployment_id")==st and
      c.get("role_receipt_sha256")==pin["stage_role"] and
      c.get("positive_fetches")==145 and c.get("invalid_or_unknown_fetches")==136 and
      type(c.get("exact_worker_denials")) is int and c["exact_worker_denials"]>=4 and
      c.get("matched_provider_events")==c["positive_fetches"]+c["invalid_or_unknown_fetches"]+c["exact_worker_denials"] and
      type(c.get("max_reported_cpu_ms_floor")) is int and 0<=c["max_reported_cpu_ms_floor"]<cap.CPU_LIMIT,
      "EXACT_STAGE_CPU_LOG_JOIN_REQUIRED")
    capacity=mod.decode(evidence["capacity"]); cap.capacity(capacity,clock)
    watch=mod.decode(evidence["watch"]); qa=mod.decode(evidence["qa"])
    url=re.compile(r"https://github\.com/cstrohwork/aibank/issues/[0-9]+#issuecomment-[0-9]+\Z")
    n(isinstance(watch.get("source_url"),str) and url.fullmatch(watch["source_url"]) and
      watch.get("scope")==SCOPE and watch.get("worker")==cap.SCRIPT and
      watch.get("expected_main_sha")==d["expected_main_sha"] and
      watch.get("incumbent_version")==a and watch.get("candidate_version")==b and
      watch.get("restored_deployment_id")==r and watch.get("staged_deployment_id")==st and
      watch.get("not_before_utc")==d["not_before_utc"] and watch.get("expires_utc")==d["expires_utc"] and
      watch.get("candidate_binding_contract_sha256")==d["candidate_binding_contract_sha256"] and
      watch.get("exclusive_shared_worker_lease") is True and
      watch.get("actions")==["activate_exact_candidate_100","restore_exact_incumbent_100"],
      "WATCH_LEASE_PROJECTION_NOT_EXACT")
    n(isinstance(qa.get("source_url"),str) and url.fullmatch(qa["source_url"]) and
      qa["source_url"]!=watch["source_url"] and qa.get("scope")==SCOPE and
      qa.get("expected_main_sha")==d["expected_main_sha"] and
      qa.get("index_sha256")==g.INDEX and qa.get("incumbent_version")==a and
      qa.get("candidate_version")==b and qa.get("restored_deployment_id")==r and
      qa.get("candidate_binding_contract_sha256")==d["candidate_binding_contract_sha256"] and
      qa.get("stage_evidence_sha256")=={k:pin[k] for k in sorted(FILES-{"watch","qa"})} and
      qa.get("accession")=="0001903883-26-000002" and
      type(qa.get("approved_scoped_witness_rows")) is int and qa["approved_scoped_witness_rows"]==205 and
      type(qa.get("held_rows_authorized")) is int and qa["held_rows_authorized"]==0 and
      type(qa.get("canonical_rows_authorized")) is int and qa["canonical_rows_authorized"]==0 and
      all(qa.get(k) is True for k in ("raw_sql_coverage_reviewed","amendment_identity_notice_reviewed",
        "actual_stage_browser_cpu_rollback_reviewed","existing_access_only","approved_witness_host_activation",
        "approved_exact_incumbent_rollback")), "CORE_QA_ACTUAL_SCOPE_APPROVAL_NOT_EXACT")
    # Watch and Core QA are independently retained actual records, not proof
    # of origin just because bytes/hash agree. The operator must confirm the
    # exclusive lease/source provenance and independent scope/QA manually.
    return m,p,q,capacity


def previews(t,token):
    x=mod.get(t,g.CF+"/subdomain",token,65536)
    n(x.get("enabled") is False and x.get("previews_enabled") is False,"PREVIEW_STATE_CHANGED")


class Transport(mod.Transport):
    def deploy_active_once(self, token, version):
        n(mod.valid_id(version) and isinstance(token,str) and 0<len(token)<=4096 and
          "\r" not in token and "\n" not in token,"INVALID_EXACT_ACTIVATION_POST")
        req=urllib.request.Request(z.DEPLOYMENTS,method="POST",headers={
            "Authorization":"Bearer "+token,"Content-Type":"application/json",
            "Accept":"application/json","Accept-Encoding":"identity"},
            data=z.canonical({"strategy":"percentage","versions":[{"version_id":version,"percentage":100}]}))
        try:
            with self.opener.open(req,timeout=20) as resp:
                raw=resp.read(z.MAX_BODY+1)
                n(resp.status in (200,201) and resp.geturl()==z.DEPLOYMENTS and
                  len(raw)<=z.MAX_BODY,"POST_RESPONSE_UNVERIFIED")
            d=mod.decode(raw)
            n(d.get("success") is True,"POST_RESPONSE_UNVERIFIED")
            out=z.row(d["result"])
            n(out["versions"]=={version:100},"POST_ROSTER_UNVERIFIED")
            return out
        except Exception:
            raise g.GateError("POST_OUTCOME_UNCERTAIN_STOP_READ_HISTORY_PRIVATELY") from None


def exact_transition(t,token,prior,returned,want):
    observed=z.history(t,token)
    n(len(observed)==2 and observed==[returned,prior] and returned["versions"]==want and
      returned["id"]!=prior["id"] and mod.timestamp(returned["created_on"])>
      mod.timestamp(prior["created_on"]),"POST_HISTORY_NOT_EXACT")
    previews(t,token)


class DefaultReads:
    """No override or preview selector: prove actual ordinary routing."""
    def __init__(self,t,candidate):
        self.t=t;self.candidate=candidate
    def get(self,url,headers,limit):
        n(not any(k.lower()==s.OVERRIDE.lower() for k in headers),"OVERRIDE_NOT_ALLOWED")
        r=self.t.get(url,headers,limit)
        if url.startswith(g.HOST+g.SITE) or url.startswith(g.HOST+g.API):
            if r.status in (200,206):
                n(r.headers.get(s.ID_HEADER)==self.candidate,"ORDINARY_ROUTE_VERSION_MISMATCH")
            if r.status in (401,403,302,404,416):
                n(s.ID_HEADER not in r.headers,"VERSION_MARKER_LEAK_ON_DENIAL")
        return r


def smoke(t,a,b,html,admin,nonadmin,role_pin,token,index,assets):
    t=DefaultReads(role.BoundedTransport(t),b)
    identities=role.pair(t,admin,nonadmin,role_pin)
    role.incumbent_root(t,admin,nonadmin,html)
    # Full 45 assets, first/last/full byte range, exact hashes, MIME and
    # no-store, invalid ranges, anonymous denials, unapproved asset denied.
    out=g.check(t,"candidate",index,assets,b,admin,token)
    expected={"anonymous_initial_denials":2,"authenticated_existing_dashboard":1,
        "static_exact":5,"static_denials":5,"pin_exact":1,"pin_denial":1,"range_exact":135,
        "asset_denials":45,"invalid_range_denials":135,"unknown_asset_denials":1}
    n(out.get("network_readback_complete") is True and out.get("checks")==expected and
      out.get("authenticated_dashboard_sha256")==html,"ORDINARY_WAN_READBACK_FAILED")
    # Actual distinct valid signed non-admin receives exact Worker denial, not
    # an Access redirect, on every static and candidate asset route.
    _,raws=g.pins(index,assets)
    for path in [g.SITE+("" if name=="research.html" else name) for name in g.STATIC]+[g.SITE+"range-release-pin.mjs"]:
        role.exact_forbidden(t.get(g.HOST+path,g.auth_headers(nonadmin),16384),True)
    for name in raws:
        role.exact_forbidden(t.get(g.HOST+g.API+name,{**g.auth_headers(nonadmin),"Range":"bytes=0-0"},16384),True)
    n(role.pair(t,admin,nonadmin,role_pin)==identities,"DEFAULT_ROLE_CHANGED")
    role.incumbent_root(t,admin,nonadmin,html)
    return {"checks":expected,"nonadmin_exact_denials":51,"wall_ms":out["wall_ms"],
            "deployment_id":out["control_plane_after"]["deployment_id"]}


def run(t,d,evidence,candidate_dir,index,assets,admin,nonadmin,role_pin,token,record,
        *,env=None,clock=z.now,git_check=None,host_smoke=smoke):
    cap.private(os.environ if env is None else env)
    a,b,r,st=approval(d,clock())
    role.preconditions("stage",a,b,d["incumbent_html_sha256"],admin,nonadmin,token,role_pin,
                       env=os.environ if env is None else env)
    m,p,q,capacity=gate(d,evidence,clock())
    mod.check_local_candidate(m,candidate_dir)
    g.pins(index,assets)
    if git_check is None:git_check=z.GitLeaseCheck().check
    git_check(d["expected_main_sha"])
    proof=role.readback(t,"incumbent",a,None,d["incumbent_html_sha256"],admin,nonadmin,token,role_pin,
                       env=os.environ if env is None else env)
    n(proof.get("role_bound_readback_complete") is True and
      proof.get("control_plane_before",{}).get("deployment_id")==r,"ACTUAL_RESTORED_ROLE_PREFLIGHT_FAILED")
    n(z.exact_versions(t,token,m,role_pin)==q["modules"],"VERSION_BYTES_OR_AUTH_DRIFT")
    mod.inactive_selector(t,admin,b)
    before=z.history(t,token)
    n(len(before)==2 and before[0]["id"]==r and before[0]["versions"]=={a:100} and
      before[1]["id"]==st and before[1]["versions"]=={a:100,b:0},"REHEARSED_POINTER_CHANGED")
    for x,key in zip(before,("current","previous")):
        old=q["history"][key]
        n(x["created_on"]==old["created_on"],"REHEARSAL_CLOCK_CHANGED")
    previews(t,token)
    record({"event":"intent_before_activation_POST","prior":before[0],"target":{b:100},
            "evidence_sha256":d["evidence_sha256"],"expected_main_sha":d["expected_main_sha"],
            "scope":SCOPE,"canonical_rows_authorized":0,"candidate_binding_contract_sha256":d["candidate_binding_contract_sha256"],
            "independent_authority_origin_verified_by_code":False})
    git_check(d["expected_main_sha"])
    n(z.history(t,token)==before,"LAST_MOMENT_DEPLOYMENT_DRIFT")
    previews(t,token);approval(d,clock());cap.capacity(capacity,clock())
    returned=t.deploy_active_once(token,b)
    record({"event":"activation_POST_returned_exact_roster","current":returned})
    # If this fails, prior/current uncertain; no automatic second POST.
    exact_transition(t,token,before[0],returned,{b:100})
    record({"event":"actual_B100_provider_readback","current":returned,"canonical_rows_admitted":0})
    try:
        out=host_smoke(t,a,b,d["incumbent_html_sha256"],admin,nonadmin,role_pin,token,index,assets)
        n(out.get("deployment_id")==returned["id"],"DEFAULT_HOST_POINTER_MISMATCH")
        git_check(d["expected_main_sha"])
        n(z.history(t,token)==[returned,before[0]],"POST_SMOKE_PROVIDER_DRIFT")
        previews(t,token)
        n(clock()<mod.timestamp(d["expires_utc"]),"LEASE_EXPIRED_DURING_SMOKE")
        result={"event":"actual_B100_default_host_smoke_passed","current":returned,"smoke":out,
                "witness_rows_hosted_for_review":205,"canonical_rows_admitted":0,
                "candidate_binding_contract_sha256":d["candidate_binding_contract_sha256"],
                "post_activation_independent_review_complete":False,"production_acceptance":False}
        record(result);return result
    except Exception:
        # Roll back only a confirmed B100 -> exact prior A version, while
        # independently authorized shared lease/current main remain valid.
        record({"event":"default_host_gate_failed_attempt_exact_preauthorized_restore"})
        n((mod.timestamp(d["expires_utc"])-clock()).total_seconds()>=30,"ROLLBACK_LEASE_EXPIRED")
        git_check(d["expected_main_sha"])
        n(z.history(t,token)==[returned,before[0]],"ROLLBACK_CURRENT_POINTER_DRIFT")
        n(mod.module_pin(t,token,m["incumbent"])==q["modules"]["incumbent"],"ROLLBACK_MODULE_CHANGED")
        v=mod.get(t,mod.MODERN+a+"?include=modules",token,mod.MAX_BODY)
        z.bindings(v,False,role_pin)
        previews(t,token)
        record({"event":"intent_before_restore_POST","prior":returned,"target":{a:100}})
        git_check(d["expected_main_sha"])
        n(z.history(t,token)==[returned,before[0]] and
          (mod.timestamp(d["expires_utc"])-clock()).total_seconds()>=30,"LAST_MOMENT_ROLLBACK_DRIFT")
        restored=t.deploy_active_once(token,a)
        record({"event":"restore_POST_returned_exact_roster","current":restored})
        exact_transition(t,token,returned,restored,{a:100})
        receipt=role.readback(t,"incumbent",a,None,d["incumbent_html_sha256"],admin,nonadmin,token,role_pin,
                              env=os.environ if env is None else env)
        n(receipt.get("role_bound_readback_complete") is True and
          receipt.get("control_plane_before",{}).get("deployment_id")==restored["id"],"RESTORED_HOST_GATE_FAILED")
        mod.inactive_selector(t,admin,b);mod.exact_anon(t,b)
        n(z.history(t,token)==[restored,returned],"RESTORED_POINTER_DRIFT")
        result={"event":"actual_B100_regression_restored_A100_host_verified","current":restored,
                "witness_rows_hosted_for_review":0,"canonical_rows_admitted":0,"production_acceptance":False,
                "candidate_binding_contract_sha256":d["candidate_binding_contract_sha256"]}
        record(result);return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private-existing-operator-execute",required=True,action="store_true")
    p.add_argument("--approval",required=True,type=Path);p.add_argument("--approval-sha256",required=True)
    for k in sorted(FILES):p.add_argument("--"+k.replace("_","-"),required=True,type=Path)
    for k in ("candidate-dir","index","assets","journal"):p.add_argument("--"+k,required=True,type=Path)
    a=p.parse_args();j=None
    try:
        cap.private(os.environ)
        d=cap.read(a.approval_sha256,a.approval)
        evidence={}
        for k in FILES:
            with getattr(a,k).open("rb") as f:evidence[k]=f.read(cap.MAX_BYTES+1)
        token=os.environ.pop("CLOUDFLARE_API_TOKEN","")
        admin=os.environ.pop("NPX_EXISTING_ACCESS_COOKIE","")
        nonadmin=os.environ.pop("NPX_EXISTING_NONADMIN_ACCESS_COOKIE","")
        role_pin=os.environ.pop("NPX_EXISTING_ADMIN_EMAIL_SHA256","")
        j=z.Journal(a.journal)
        result=run(Transport(),d,evidence,a.candidate_dir,a.index,a.assets,admin,nonadmin,role_pin,token,j.append)
        return 0 if result["event"]=="actual_B100_default_host_smoke_passed" else 2
    except Exception:
        if j:j.append({"event":"BLOCKED_OR_UNCERTAIN_STOP_READ_HISTORY_PRIVATELY_NO_RETRY","utc":g.now()})
        return 2
    finally:
        if j:j.close()


if __name__=="__main__":raise SystemExit(main())
