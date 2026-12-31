"""Local synthetic provider/session fixtures; actual existing retained asset bytes.
No network, no real identities, no release certificates or provider mutations.
"""
import base64
import copy
import datetime as dt
import json
import os
from pathlib import Path
import re
import tempfile
import unittest

import followon_continuity_readback as f
import npx_initial_wan_gate as g
import npx_zero_traffic_stage_gate as s
import private_stage_transition as z
import private_stage_cpu_capacity as cap
import private_role_bound_stage as role
import private_module_rollback_gate as mod

def uid(i):return f"00000000-0000-4000-8000-{i:012d}"
A,B,ACCEPTED,STAGE,RESTORE=[uid(i) for i in range(1,6)]
TIME=dt.datetime(2026,12,31,3,20,tzinfo=dt.timezone.utc)
ROOT_A=b"<html>Capital Signal synthetic prior</html>"
ROOT_B=b"<html>Capital Signal synthetic successor</html>"
ADMIN="CF_Authorization=fixture-admin"
NONADMIN="CF_Authorization=fixture-nonadmin"
ADM_SHA=g.sha(b"fixture-admin@example.invalid")
TOKEN="test-only-control-token"
COMMIT_A="1"*40;COMMIT_B="2"*40
def row(id,versions,offset):
    return {"id":id,"versions":versions,"created_on":(TIME+dt.timedelta(seconds=offset)).isoformat()}
FIRST=row(ACCEPTED,{A:100},-900)
MID=row(STAGE,{A:100,B:0},-300)
LAST=row(RESTORE,{A:100},-100)
def module(raw):return {"name":"actual-module.mjs","content_type":"application/javascript+module","bytes":len(raw),"sha256":g.sha(raw)}
RAW_A=b"export default 'test-only-a';";RAW_B=b"export default 'test-only-b';"
def src_comment(i):return f"https://github.com/cstrohwork/aibank/issues/52#issuecomment-{i}"
def spec(phase="stage",stage_result=None):
    plan={"schema":1,"scope":f.SCOPE,"worker":cap.SCRIPT,"phase":phase,
        "incumbent_version":A,"candidate_version":B,"accepted_deployment_id":ACCEPTED,
        "stage_deployment_id":STAGE,"current_deployment_id":STAGE if phase=="stage" else RESTORE,
        "expected_main_sha":COMMIT_B,"incumbent_html_sha256":g.sha(ROOT_A),"candidate_html_sha256":g.sha(ROOT_B),
        "index_sha256":g.INDEX,"fixed_manifest_sha256":f.FIXED_SHA,
        "binding_contract_sha256":z.candidate_binding_contract_sha256(),
        "not_before_utc":(TIME-dt.timedelta(seconds=30)).isoformat(),
        "expires_utc":(TIME+dt.timedelta(seconds=1000)).isoformat()}
    m={"schema":1,"worker":cap.SCRIPT,"scope_accession":"0001903883-26-000002","index_sha256":g.INDEX,
       "incumbent":{"version_id":A,"source_commit":COMMIT_A,"main_module":"actual-module.mjs","modules":[module(RAW_A)]},
       "candidate":{"version_id":B,"source_commit":COMMIT_B,"main_module":"actual-module.mjs","modules":[module(RAW_B)]}}
    activation={"event":"actual_B100_default_host_smoke_passed","current":copy.deepcopy(FIRST),
        "smoke":{"deployment_id":ACCEPTED,"checks":copy.deepcopy(f.FIRST_CHECKS),"nonadmin_exact_denials":51},
        "witness_rows_hosted_for_review":205,"canonical_rows_admitted":0,
        "candidate_binding_contract_sha256":plan["binding_contract_sha256"],
        "production_acceptance":False,"post_activation_independent_review_complete":False}
    acc={"scope":f.FIRST_SCOPE,"source_url":src_comment(100),"worker":cap.SCRIPT,"version_id":A,
         "deployment_id":ACCEPTED,"activation_receipt_sha256":f.pin(activation),
         "approved_module_roster_sha256":f.pin(m["incumbent"]["modules"]),"source_commit":COMMIT_A,
         "incumbent_html_sha256":g.sha(ROOT_A),"index_sha256":g.INDEX,
         "fixed_manifest_sha256":f.FIXED_SHA,"binding_contract_sha256":plan["binding_contract_sha256"],
         "accepted_scoped_witness_rows":205,"held_rows_admitted":0,"canonical_rows_admitted":0,
         "independent_actual_post_activation_acceptance":True,"actual_provider_module_and_config_reviewed":True,
         "actual_signed_role_wan_rollback_reviewed":True}
    capacity={"plan":"Free","account_tag_sha256":g.sha(role.ACCOUNT.encode()),"utc_day":TIME.date().isoformat(),
        "observed_utc":TIME.isoformat(),"counter_scope":"account_worker_requests_utc_day","sampling":"exact",
        "requests_today":500,"other_workers_reserve":90000,"release_reserve":700,"reviewed_projection_sha256":"3"*64}
    e={"prior_activation":activation,"prior_acceptance":acc,"manifest":m,"capacity":capacity}
    if phase=="restore":e["stage_receipt"]=copy.deepcopy(stage_result)
    return plan,e

def sign(plan,e):
    # Fixture only; in production these are independently reviewed exact private records.
    e={k:v for k,v in e.items() if k not in ("watch","qa")}
    ep={k:f.pin(v) for k,v in e.items()}
    shared={"scope":f.SCOPE,"subject_sha256":f.subject(plan),"evidence_sha256":ep}
    e["watch"]={**shared,"source_url":src_comment(101),"exclusive_shared_worker_lease":True,
       "authorized_actions":["read_existing_exact_transition_only"]}
    e["qa"]={**shared,"source_url":src_comment(102),"read_only_continuity_gate_approved":True,
       "exact_prior_accepted_witness_unchanged":True}
    raw={k:z.canonical(v) for k,v in e.items()}
    plan["evidence_sha256"]={k:g.sha(v) for k,v in raw.items()}
    return plan,raw

def resp(code,data=b"",**headers):return g.Response(code,headers,data,0.01)
class Provider:
    def __init__(self,assets,static,phase="stage"):
        self.assets=assets;self.static=static;self.phase=phase;self.calls=[]
        self.history=[copy.deepcopy(x) for x in ([MID,FIRST] if phase=="stage" else [LAST,MID])]
        self.fault=None;self.history_reads=0
        self.bindings=[{"name":"CF_ACCESS_AUD","type":"plain_text","text":"4"*64},
                       {"name":"ADMIN_EMAIL_SHA256","type":"plain_text","text":ADM_SHA}]+z.candidate_extra_bindings()
    def version(self,v):
        raw=RAW_A if v==A else RAW_B
        bindings=copy.deepcopy(self.bindings)
        if self.fault=="legacy-incumbent" and v==A:bindings=bindings[:2]
        if self.fault=="auth-drift" and v==B:bindings[0]["text"]="5"*64
        if self.fault=="flag-boolean" and v==B:bindings[-1]["text"]=True
        if self.fault=="module-drift" and v==B:raw=b"export default 'bad';"
        return {"id":v,"main_module":"actual-module.mjs","urls":[],"compatibility_date":z.SCRIPT_DATE,
           "compatibility_flags":[],"bindings":bindings,
           "modules":[{"name":"actual-module.mjs","content_type":"application/javascript+module",
                       "content_base64":base64.b64encode(raw).decode()}],
           "limits":{"cpu_ms":9 if self.fault=="runtime-drift" and v==B else 10}}
    def get(self,url,h,limit):
        self.calls.append((url,dict(h)))
        if url.startswith(mod.MODERN):
            assert set(h)=={"Authorization","Accept"}
            data=self.version(url[len(mod.MODERN):].split("?")[0])
        elif url==g.CF+"/deployments":
            self.history_reads+=1
            hist=copy.deepcopy(self.history)
            if self.fault=="late-history-drift" and self.history_reads>1:hist[0]["id"]=uid(99)
            data={"deployments":[{**r,"versions":[{"version_id":k,"percentage":v} for k,v in r["versions"].items()]} for r in hist]}
        elif url==g.CF+"/subdomain":data={"enabled":False,"previews_enabled":self.fault=="preview-enabled"}
        else:return self.data(url,h)
        return resp(200,z.canonical({"success":True,"result":data}))
    def data(self,url,h):
        assert url.startswith(g.HOST+"/")
        path=url[len(g.HOST):];cookie=h.get("Cookie")
        sel=h.get(s.OVERRIDE); selected=B if sel and self.phase=="stage" else A
        if sel and self.phase=="restore" and self.fault=="stale-candidate":selected=B
        if path==role.IDENTITY:
            if cookie==ADMIN:who="fixture-admin@example.invalid";u=uid(10)
            else:who="fixture-nonadmin@example.invalid";u=uid(11)
            if self.fault=="same-principal" and cookie==NONADMIN:who="fixture-admin@example.invalid";u=uid(10)
            return resp(200,z.canonical({"email":who,"user_uuid":u,"account_id":role.ACCOUNT}),**{"content-type":"application/json"})
        attrs={"cache-control":"private, no-store","x-content-type-options":"nosniff","referrer-policy":"no-referrer",
               "x-frame-options":"DENY","cross-origin-resource-policy":"same-origin",
               "content-security-policy":"frame-ancestors 'none'"}
        if cookie!=ADMIN:
            if self.fault=="marker-on-denial" and path.startswith(g.API):attrs[s.ID_HEADER]=selected
            return resp(403,b"Forbidden",**{**attrs,"content-type":"text/plain"})
        if path=="/":
            return resp(200,ROOT_A if selected==A else ROOT_B,**{**attrs,"content-type":"text/html"})
        attrs[s.ID_HEADER]=selected
        if path.startswith(g.SITE):
            name=path[len(g.SITE):] or "research.html"
            if name=="range-release-pin.mjs":raw,mime=g.PIN,"application/javascript"
            else:raw,mime=self.static[name],g.STATIC[name][2]
            return resp(200,raw,**{**attrs,"content-type":mime})
        if path.startswith(g.API):
            name=path[len(g.API):]
            if name not in self.assets:return resp(404)
            raw=self.assets[name];rng=h.get("Range","");m=re.fullmatch(r"bytes=(\d+)-(\d+)",rng)
            if not m:return resp(416)
            lo,hi=map(int,m.groups())
            if lo>hi or hi>=len(raw):return resp(416)
            chunk=raw[lo:hi+1]
            if self.fault=="candidate-body-drift" and selected==B:chunk=b"!"*len(chunk)
            if self.fault=="wrong-default-version" and not sel:attrs[s.ID_HEADER]=B
            return resp(206,chunk,**{**attrs,"content-type":"application/octet-stream",
                   "accept-ranges":"bytes","content-range":f"bytes {lo}-{hi}/{len(raw)}","content-length":str(len(chunk))})
        raise AssertionError("unexpected host path")


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.assets_dir=Path(os.environ["NPX_TEST_ASSETS"])
        cls.index=cls.assets_dir/"serving-index.json"
        _,cls.assets=g.pins(cls.index,cls.assets_dir)
        static_dir=Path(os.environ["NPX_TEST_STATIC"])
        cls.static={k:(static_dir/k).read_bytes() for k in g.STATIC}
        for k,v in cls.static.items():assert g.sha(v)==g.STATIC[k][1]
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.cdir=Path(self.tmp.name);(self.cdir/"actual-module.mjs").write_bytes(RAW_B)
    def execute(self,phase="stage",fault=None,stage_result=None,edit=None,env=None):
        d,e=spec(phase,stage_result)
        if edit:edit(d,e)
        d,raw=sign(d,e)
        p=Provider(self.assets,self.static,phase);p.fault=fault
        self.provider=p
        return f.run(p,d,raw,self.cdir,self.index,self.assets_dir,ADMIN,NONADMIN,ADM_SHA,TOKEN,
                     env={} if env is None else env,clock=lambda:TIME,git_check=lambda head:self.assertEqual(head,COMMIT_B))
    def test_stage_and_restore(self):
        st=self.execute()
        self.assertTrue(st["readback_complete"]);self.assertFalse(st["production_acceptance"])
        q=st["role_bound_host_reads"];self.assertEqual(q["default_incumbent"]["range_exact"],45)
        self.assertEqual(q["selected_candidate"],{"static_exact":5,"pin_exact":1,"range_exact":135,
          "anonymous_denials":51,"signed_nonadmin_denials":51,"invalid_range_denials":135,"unknown_asset_denials":1})
        self.assertLessEqual(st["request_count"],f.MAX_CALLS)
        rb=self.execute("restore",stage_result=st)
        self.assertEqual(rb["role_bound_host_reads"]["default_incumbent"]["range_exact"],135)
        self.assertEqual(rb["role_bound_host_reads"]["removed_selector_status"],[200,206])
        self.assertFalse(rb["production_acceptance"]);self.assertLessEqual(rb["request_count"],f.MAX_CALLS)
        print("SYNTHETIC stage GETs",st["request_count"],"restore GETs",rb["request_count"])
    def test_legacy_first_gate_unchanged(self):
        p=Provider(self.assets,self.static);self.assertRaises(g.GateError,z.bindings,p.version(A),False,ADM_SHA)
        self.assertEqual(z.bindings(p.version(A),True,ADM_SHA)["ADMIN_EMAIL_SHA256"],ADM_SHA)
    def test_faults(self):
        for fault in ("legacy-incumbent","auth-drift","flag-boolean","module-drift","runtime-drift","preview-enabled",
                      "same-principal","marker-on-denial","late-history-drift","candidate-body-drift","wrong-default-version"):
            with self.subTest(fault=fault):
                self.assertRaises((g.GateError,ValueError),self.execute,fault=fault)
    def test_stale_selector(self):
        st=self.execute()
        self.assertRaises(g.GateError,self.execute,"restore","stale-candidate",st)
    def test_no_acceptance_no_calls(self):
        self.assertRaises(g.GateError,self.execute,edit=lambda d,e:e["prior_acceptance"].update(independent_actual_post_activation_acceptance=False))
        self.assertEqual(len(self.provider.calls),0)
    def test_fake_activation_rejected(self):
        def edit(d,e):
            e["prior_activation"]["event"]="offline_synthetic_pass"
            e["prior_acceptance"]["activation_receipt_sha256"]=f.pin(e["prior_activation"])
        self.assertRaises(g.GateError,self.execute,edit=edit)
        self.assertEqual(len(self.provider.calls),0)
    def test_wrong_prior_module_acceptance(self):
        self.assertRaises(g.GateError,self.execute,edit=lambda d,e:e["prior_acceptance"].update(approved_module_roster_sha256="0"*64))
    def test_wrong_candidate_main(self):
        self.assertRaises(g.GateError,self.execute,edit=lambda d,e:e["manifest"]["candidate"].update(source_commit="3"*40))
    def test_capacity_shortage(self):
        self.assertRaises(g.GateError,self.execute,edit=lambda d,e:e["capacity"].update(requests_today=99000))
    def test_stale_lease(self):
        self.assertRaises(g.GateError,self.execute,edit=lambda d,e:d.update(expires_utc=(TIME+dt.timedelta(seconds=100)).isoformat()))
    def test_missing_stage_receipt(self):
        self.assertRaises((g.GateError,AttributeError,TypeError),self.execute,"restore")
    def test_stage_receipt_scope_changed(self):
        st=self.execute();st["manifest_sha256"]="0"*64
        self.assertRaises(g.GateError,self.execute,"restore",stage_result=st)
    def test_stage_receipt_counts_changed(self):
        st=self.execute();st["role_bound_host_reads"]["selected_candidate"]["range_exact"]=0
        self.assertRaises(g.GateError,self.execute,"restore",stage_result=st)
    def test_stage_receipt_modules_changed(self):
        st=self.execute();st["modules"]["incumbent"]["module_bytes"]=0
        self.assertRaises(g.GateError,self.execute,"restore",stage_result=st)
    def test_ci_blocked(self):
        self.assertRaises(g.GateError,self.execute,env={"CI":"true"})
        self.assertEqual(len(self.provider.calls),0)
    def test_local_compiled_input_drift(self):
        (self.cdir/"actual-module.mjs").write_bytes(b"changed")
        self.assertRaises(g.GateError,self.execute)
        self.assertEqual(len(self.provider.calls),0)
    def test_review_provenance_and_evidence_pin(self):
        p,e=spec();p,raw=sign(p,e)
        q=mod.decode(raw["qa"]);q["source_url"]=src_comment(101)
        raw["qa"]=z.canonical(q);p["evidence_sha256"]["qa"]=g.sha(raw["qa"])
        self.assertRaises(g.GateError,f.gate,p,raw,TIME)
        p,e=spec();p,raw=sign(p,e)
        raw["prior_acceptance"]+=b" "
        self.assertRaises(g.GateError,f.gate,p,raw,TIME)

if __name__=="__main__":unittest.main(verbosity=2)
