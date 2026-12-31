"""Synthetic control-plane and local byte-gate tests; no real host or credentials."""
import copy
import datetime as dt
import json
import io
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import private_witness_activation as w
import test_private_stage_transition as zt
import test_private_module_rollback_gate as f
z=w.z
A,B,R,S=f.INC,f.CAND,f.RESTORE,f.DEP
N="a1111111-1111-4111-8111-111111111111"
BACK="a2222222-2222-4222-8222-222222222222"

class Fake(zt.Fake):
    def __init__(self,q,mutation=None):
        super().__init__("restore",mutation)
        self.ds=[f.deploy(x["deployment_id"],x["created_on"],x["version_percentages"])
                 for x in (q["history"]["current"],q["history"]["previous"])]
    def deploy_active_once(self,token,version):
        self.posts.append(version)
        if self.mutation=="post_timeout":raise w.g.GateError("uncertain")
        item=f.deploy(N if version==B else BACK,f.timestamp(2 if version==B else 3),{version:100})
        self.ds.insert(0,item)
        if self.mutation=="foreign_after":self.ds.insert(0,f.deploy(f.OTHER,f.timestamp(4),{A:100}))
        return z.row(item)

class Tests(unittest.TestCase):
    def setUp(self):
        self.root_tmp=tempfile.TemporaryDirectory();self.root=Path(self.root_tmp.name)
        for n,raw in f.SOURCE[B].items():(self.root/n).write_bytes(raw)
        self.stage,self.browser=f.proof()
        m=f.encode(f.approved());mp=w.g.sha(m);self.clock=f.timestamp(-40)
        kw=dict(incumbent=A,candidate=B,html_sha=f.HTML_SHA,admin=f.COOKIE,nonadmin=f.BAD,
                token=f.TOKEN,role_pin=f.PIN,mraw=m,mpin=mp,candidate_dir=self.root,env={})
        p=w.mod.run(f.Fake(self.clock),phase="stage",stage_raw=self.stage,browser_raw=self.browser,**kw)
        self.assertTrue(p["exact_module_readback_complete"],p)
        p["finished_utc"]=f.timestamp(-3);pr=f.encode(p)
        ar=f.encode(dict(schema=1,stage_module_receipt_sha256=w.g.sha(pr),
          previous_deployment_id=S,restored_deployment_id=R,action_completed_utc=f.timestamp(-1),
          separately_authorized_operator_record=True))
        q=w.mod.run(f.Fake(self.clock,f.timestamp(-2)),phase="rollback",prior_raw=pr,
          prior_pin=w.g.sha(pr),action_raw=ar,action_pin=w.g.sha(ar),**kw)
        self.assertTrue(q["actual_provider_rollback_transition_verified"],q)
        c=dict(structural_cpu_and_capacity_join_complete=True,candidate_version=B,deployment_id=S,
          role_receipt_sha256=w.g.sha(self.stage),positive_fetches=145,invalid_or_unknown_fetches=136,
          exact_worker_denials=6,matched_provider_events=287,max_reported_cpu_ms_floor=8)
        self.q=q;self.e=dict(manifest=m,stage_role=self.stage,stage_browser=self.browser,
          stage_module=pr,stage_cpu=f.encode(c),restore_action=ar,restore_module=f.encode(q))
        self.now=f.now(); capacity=zt.capacity();capacity.update(utc_day=self.now.date().isoformat(),observed_utc=self.now.isoformat())
        self.e["capacity"]=f.encode(capacity)
        self.d=dict(schema=1,scope=w.SCOPE,worker=w.cap.SCRIPT,phase="activate",incumbent_version=A,
          candidate_version=B,restored_deployment_id=R,staged_deployment_id=S,expected_main_sha="a"*40,
          incumbent_html_sha256=f.HTML_SHA,index_sha256=w.g.INDEX,authorized_served_witness_rows=205,
          held_rows_authorized=0,canonical_rows_authorized=0,rollback_to_exact_incumbent_authorized=True,
          candidate_binding_contract_sha256=z.candidate_binding_contract_sha256(),
          not_before_utc=(self.now-dt.timedelta(minutes=1)).isoformat(),
          expires_utc=(self.now+dt.timedelta(minutes=20)).isoformat())
        self.e["watch"]=f.encode(dict(source_url="https://github.com/cstrohwork/aibank/issues/21#issuecomment-123",
          **{k:self.d[k] for k in ("scope","worker","expected_main_sha","incumbent_version","candidate_version",
          "restored_deployment_id","staged_deployment_id","not_before_utc","expires_utc","candidate_binding_contract_sha256")},
          exclusive_shared_worker_lease=True,actions=["activate_exact_candidate_100","restore_exact_incumbent_100"]))
        self.e["qa"]=f.encode(dict(source_url="https://github.com/cstrohwork/aibank/issues/52#issuecomment-456",
          **{k:self.d[k] for k in ("scope","expected_main_sha","index_sha256","incumbent_version",
          "candidate_version","restored_deployment_id","held_rows_authorized","canonical_rows_authorized","candidate_binding_contract_sha256")},
          stage_evidence_sha256={k:w.g.sha(v) for k,v in self.e.items() if k!="watch"},
          accession="0001903883-26-000002",approved_scoped_witness_rows=205,
          raw_sql_coverage_reviewed=True,amendment_identity_notice_reviewed=True,
          actual_stage_browser_cpu_rollback_reviewed=True,existing_access_only=True,
          approved_witness_host_activation=True,approved_exact_incumbent_rollback=True))
        self.repin()
        self.events=[]
    def tearDown(self):self.root_tmp.cleanup()
    def repin(self):self.d["evidence_sha256"]={k:w.g.sha(v) for k,v in self.e.items()}
    def attempt(self,t,fail=False,role_ok=True,git_check=lambda x:None,env=None):
        def rr(*args,**kwargs):
            return dict(role_bound_readback_complete=role_ok,
                        control_plane_before={"deployment_id":z.row(t.ds[0])["id"]})
        def sm(*args,**kwargs):
            if fail:raise w.g.GateError("live regression")
            return {"deployment_id":N,"checks":{}}
        with patch.object(w.role,"readback",side_effect=rr),patch.object(w.mod,"inactive_selector"),\
             patch.object(w.mod,"exact_anon"),patch.object(w.g,"pins"):
            return w.run(t,self.d,self.e,self.root,self.root,self.root,f.COOKIE,f.BAD,f.PIN,f.TOKEN,
                         self.events.append,clock=lambda:self.now,env={} if env is None else env,
                         git_check=git_check,host_smoke=sm)
    def test_scope_and_linked_gate(self):
        m,p,q,c=w.gate(self.d,self.e,self.now);self.assertEqual(q,self.q)
    def test_current_actual_roster_logic(self):
        t=Fake(self.q);r=self.attempt(t);self.assertEqual(t.posts,[B])
        self.assertEqual(r["event"],"actual_B100_default_host_smoke_passed")
        self.assertFalse(r["production_acceptance"]);self.assertEqual(r["canonical_rows_admitted"],0)
        self.assertEqual(r["witness_rows_hosted_for_review"],205)
    def test_exact_rollback_after_failed_smoke(self):
        t=Fake(self.q);r=self.attempt(t,fail=True);self.assertEqual(t.posts,[B,A])
        self.assertEqual(r["event"],"actual_B100_regression_restored_A100_host_verified")
        self.assertEqual(r["witness_rows_hosted_for_review"],0)
    def test_no_retry_uncertain_or_foreign_pointer(self):
        for mutation in ("post_timeout","foreign_after"):
            t=Fake(self.q,mutation)
            with self.assertRaises(w.g.GateError):self.attempt(t)
            self.assertEqual(t.posts,[B])
    def test_private_preconditions(self):
        for env,role_ok in (({"CI":"1"},True),({},False)):
            t=Fake(self.q)
            with self.assertRaises(w.g.GateError):self.attempt(t,env=env,role_ok=role_ok)
            self.assertEqual(t.posts,[])
    def test_held_or_canonical_or_widening_not_allowed(self):
        for k,v in (("held_rows_authorized",1),("canonical_rows_authorized",205),
                    ("authorized_served_witness_rows",206),("rollback_to_exact_incumbent_authorized",False)):
            old=self.d[k];self.d[k]=v
            t=Fake(self.q)
            with self.assertRaises(w.g.GateError):self.attempt(t)
            self.assertEqual(t.posts,[]);self.d[k]=old
    def test_cpu_evidence_mutation_rejected_even_when_rehashed(self):
        o=json.loads(self.e["stage_cpu"]);o["max_reported_cpu_ms_floor"]=10
        self.e["stage_cpu"]=f.encode(o);self.repin()
        t=Fake(self.q)
        with self.assertRaises(w.g.GateError):self.attempt(t)
        self.assertFalse(t.posts)
    def test_qa_exact_stage_link_required(self):
        o=json.loads(self.e["qa"]);o["stage_evidence_sha256"]["stage_role"]="0"*64
        self.e["qa"]=f.encode(o);self.repin()
        t=Fake(self.q)
        with self.assertRaises(w.g.GateError):self.attempt(t)
        self.assertFalse(t.posts)
    def test_git_drift_at_rollback_does_not_compete(self):
        t=Fake(self.q)
        def git(_):
            if t.posts:raise w.g.GateError("foreign main")
        with self.assertRaises(w.g.GateError):self.attempt(t,fail=True,git_check=git)
        self.assertEqual(t.posts,[B])
    def test_default_selector_guard_and_exact_marker(self):
        class R:
            def get(self,url,headers,limit):return f.response(206,b"a",{w.s.ID_HEADER:A})
        x=w.DefaultReads(R(),B)
        with self.assertRaises(w.g.GateError):x.get(w.g.HOST+w.g.API+"x",{},10)
        with self.assertRaises(w.g.GateError):x.get(w.g.HOST+w.g.API+"x",{w.s.OVERRIDE:"whatever"},10)

    def test_single_fixed_transport_POST_no_force_or_retry(self):
        class Resp(io.BytesIO):
            status=200
            def geturl(self):return z.DEPLOYMENTS
        class Op:
            def __init__(self,fail=False):self.calls=[];self.fail=fail
            def open(self,req,timeout):
                self.calls.append((req,timeout))
                if self.fail:raise TimeoutError()
                return Resp(f.encode({"success":True,"result":f.deploy(N,f.timestamp(),{B:100})}))
        t=w.Transport();op=Op();t.opener=op
        out=t.deploy_active_once(f.TOKEN,B)
        req,timeout=op.calls[0]
        self.assertEqual((req.full_url,req.method,timeout),(z.DEPLOYMENTS,"POST",20))
        self.assertEqual(json.loads(req.data),{"strategy":"percentage","versions":[{"version_id":B,"percentage":100}]})
        self.assertEqual(len(op.calls),1);self.assertEqual(out["versions"],{B:100})
        op=Op(True);t.opener=op
        with self.assertRaises(w.g.GateError):t.deploy_active_once(f.TOKEN,B)
        self.assertEqual(len(op.calls),1)

    @unittest.skipUnless(os.getenv("NPX_TEST_ASSETS") and os.getenv("NPX_TEST_STATIC"),
                         "requires independently retained actual asset/static fixtures")
    def test_full_default_request_roster_from_retained_bytes(self):
        assets=Path(os.environ["NPX_TEST_ASSETS"]);static=Path(os.environ["NPX_TEST_STATIC"])
        index=assets/"serving-index.json";_,raws=w.g.pins(index,assets)
        class Full(f.Fake):
            def __init__(self):
                super().__init__(f.timestamp(-1));self.hits=0
            def get(self,url,headers,limit):
                self.hits+=1
                if url==w.g.CF+"/deployments":
                    return f.result({"deployments":[f.deploy(N,f.timestamp(-1),{B:100})]})
                if url.startswith(w.g.CF) or url in (w.g.HOST+"/",w.g.HOST+w.role.IDENTITY):
                    return super().get(url,headers,limit)
                assert not any(k.lower()==w.s.OVERRIDE.lower() for k in headers)
                path=url[len(w.g.HOST):];cookie=headers.get("Cookie")
                if cookie is None:return f.response(302,headers={"location":"https://"+w.g.ACCESS_HOST+"/login"})
                hdr={"cache-control":"private, no-store","x-content-type-options":"nosniff",
                     "referrer-policy":"no-referrer","x-frame-options":"DENY",
                     "cross-origin-resource-policy":"same-origin",
                     "content-security-policy":"default-src 'none'; frame-ancestors 'none'"}
                if cookie==f.BAD:return f.response(403,b"Forbidden",{**hdr,"content-type":"text/plain"})
                assert cookie==f.COOKIE
                if path.startswith(w.g.SITE):
                    name=path[len(w.g.SITE):] or "research.html"
                    if name=="range-release-pin.mjs":b=w.g.PIN;mime="application/javascript"
                    else:b=(static/name).read_bytes();mime=w.g.STATIC[name][2]
                    return f.response(200,b,{**hdr,"content-type":mime,w.s.ID_HEADER:B})
                name=path[len(w.g.API):]
                if name not in raws:return f.response(404)
                raw=raws[name];m=re.fullmatch(r"bytes=([0-9]+)-([0-9]+)",headers.get("Range",""))
                if not m:return f.response(416)
                a,b=map(int,m.groups())
                if not 0<=a<=b<len(raw):return f.response(416)
                return f.response(206,raw[a:b+1],{**hdr,"content-type":"application/octet-stream",
                   w.s.ID_HEADER:B,"content-range":f"bytes {a}-{b}/{len(raw)}",
                   "content-length":str(b-a+1),"accept-ranges":"bytes"})
        t=Full()
        result=w.smoke(t,A,B,f.HTML_SHA,f.COOKIE,f.BAD,f.PIN,f.TOKEN,index,assets)
        self.assertEqual(result["checks"]["range_exact"],135)
        self.assertEqual(result["nonadmin_exact_denials"],51)
        self.assertLessEqual(t.hits,430)
        print("RETAINED_BYTES_DEFAULT_SYNTHETIC_TRANSPORT",t.hits,"GETs, 0 network")

if __name__=="__main__":unittest.main()
