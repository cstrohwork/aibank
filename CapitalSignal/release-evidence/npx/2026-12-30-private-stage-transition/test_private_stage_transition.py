"""Synthetic control-plane operations only. No actual provider or credentials."""
import base64
import copy
import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import private_stage_transition as z
import test_private_module_rollback_gate as f

A,B,D,S,R=f.INC,f.CAND,f.OTHER,f.DEP,f.RESTORE
TIME=dt.datetime(2026,12,30,16,20,tzinfo=dt.timezone.utc)
PIN=f.PIN; AUD="1"*64
MPIN=z.g.sha(f.encode(f.approved()))
PPIN="2"*64
CAP_PIN="3"*64

def approval(phase="stage"):
    return {"schema":1,"scope":"205-row-npx-annual-witness","worker":z.cap.SCRIPT,
       "phase":phase,"incumbent_version":A,"candidate_version":B,
       "expected_deployment_id":D if phase=="stage" else S,"expected_main_sha":"a"*40,
       "incumbent_html_sha256":f.HTML_SHA,"manifest_sha256":MPIN,
       "capacity_projection_sha256":CAP_PIN if phase=="stage" else None,
       "watch_exclusive_lease_sha256":"4"*64,"independent_qa_authorization_sha256":"5"*64,
       "candidate_binding_contract_sha256":z.candidate_binding_contract_sha256(),
       "not_before_utc":(TIME-dt.timedelta(minutes=1)).isoformat(),
       "expires_utc":(TIME+dt.timedelta(minutes=30)).isoformat()}

def capacity():
    return {"plan":"Free","account_tag_sha256":z.g.sha(z.role.ACCOUNT.encode()),
            "utc_day":TIME.date().isoformat(),"observed_utc":TIME.isoformat(),
            "counter_scope":"account_worker_requests_utc_day","sampling":"exact",
            "requests_today":100,"other_workers_reserve":10000,
            "release_reserve":700,"reviewed_projection_sha256":"6"*64}

def ver(version):
    return {"id":version,"main_module":"index.js","urls":[],
            "compatibility_date":z.SCRIPT_DATE,
            "bindings":[{"name":"CF_ACCESS_AUD","type":"plain_text","text":AUD},
                        {"name":"ADMIN_EMAIL_SHA256","type":"plain_text","text":PIN}]+
                        (z.candidate_extra_bindings() if version==B else []),
            "modules":[{"name":n,"content_type":f.TYPES[n],
                        "content_base64":base64.b64encode(v).decode()}
                       for n,v in f.SOURCE[version].items()]}

def dep(id,roster,seconds):
    return f.deploy(id,(TIME+dt.timedelta(seconds=seconds)).isoformat(),roster)

class Fake:
    def __init__(self,phase,mutation=None):
        self.phase,self.mutation=phase,mutation
        self.ds=[dep(D,{A:100},-100)] if phase=="stage" else [
            dep(S,{A:100,B:0},-50),dep(D,{A:100},-100)]
        self.posts=[];self.reads=0
    def get(self,url,headers,limit):
        if url==z.DEPLOYMENTS:
            self.reads+=1
            if self.mutation=="last_drift" and self.reads==2:
                return f.result({"deployments":[dep(R,{A:100},-2)]})
            return f.result({"deployments":self.ds})
        if url==z.g.CF+"/subdomain":
            return f.result({"enabled":False,"previews_enabled":False})
        if url.startswith(z.mod.MODERN):
            v=ver(url.removeprefix(z.mod.MODERN).removesuffix("?include=modules"))
            if v["id"]==B:
                if self.mutation=="bad_aud":v["bindings"][0]["text"]="a"*64
                if self.mutation=="extra_secret":v["bindings"].append({"name":"secret","type":"secret_text"})
                if self.mutation=="bad_version_metadata":v["bindings"]=[x for x in v["bindings"] if x["name"]!=z.METADATA_BINDING]
                if self.mutation=="missing_opt_in":v["bindings"]=[x for x in v["bindings"] if x["name"]!=z.NPX_OPT_IN]
                if self.mutation=="false_opt_in":next(x for x in v["bindings"] if x["name"]==z.NPX_OPT_IN)["text"]="false"
                if self.mutation=="bad_compat":v["compatibility_date"]="2026-12-30"
                if self.mutation=="bad_module":v["modules"][0]["content_base64"]="aaaa"
            return f.result(v)
        raise AssertionError("unexpected request")
    def deploy_once(self,token,phase,a,b):
        self.posts.append((phase,a,b))
        if self.mutation=="post_timeout":raise z.g.GateError("POST uncertain")
        d=dep(S,{A:100,B:0},0) if phase=="stage" else dep(R,{A:100},0)
        self.ds.insert(0,d)
        if self.mutation=="foreign_after":self.ds.insert(0,dep(R,{A:100},1))
        return z.row(d)

class Tests(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory()
        self.root=Path(self.dir.name)
        for n,b in f.SOURCE[B].items():(self.root/n).write_bytes(b)
        self.events=[]
    def tearDown(self):self.dir.cleanup()
    def try_run(self,t,phase="stage",override=None,env=None,role_ok=True):
        p=approval(phase);p.update(override or {})
        receipt={"role_bound_readback_complete":role_ok,
                 "provider_roster_readback_complete":role_ok,
                 "control_plane_before":{"deployment_id":D}}
        with patch.object(z.role,"readback",return_value=receipt):
            return z.perform(t,phase,p,PPIN,MPIN,f.encode(f.approved()),self.root,
                      capacity() if phase=="stage" else None,
                      CAP_PIN if phase=="stage" else None,
                      f.COOKIE,f.BAD,PIN,f.TOKEN,self.events.append,clock=lambda:TIME,
                      env={} if env is None else env,git_check=lambda main:None)
    def test_stage_actual_action_logic(self):
        t=Fake("stage");r=self.try_run(t)
        self.assertEqual(t.posts,[("stage",A,B)])
        self.assertEqual([x["event"] for x in self.events],
             ["intent_before_POST","POST_returned_exact_roster","actual_control_plane_transition_readback"])
        self.assertEqual(r["current"]["versions"],{A:100,B:0})
        self.assertFalse(r["production_activation"])
        self.assertFalse(r["actual_host_acceptance"])
    def test_restore_after_candidate_failure(self):
        t=Fake("restore","bad_aud")
        r=self.try_run(t,"restore",role_ok=False)
        self.assertEqual(t.posts,[("restore",A,B)])
        self.assertEqual(r["current"]["versions"],{A:100})
        self.assertFalse(r["actual_rollback_acceptance"])
    def test_candidate_config_and_module_fail_before_post(self):
        for m in ("bad_aud","extra_secret","bad_version_metadata","missing_opt_in","false_opt_in","bad_compat","bad_module"):
            t=Fake("stage",m)
            with self.assertRaises(z.g.GateError):self.try_run(t)
            self.assertEqual(t.posts,[])
    def test_actual_role_failure_blocks(self):
        t=Fake("stage")
        with self.assertRaises(z.g.GateError):self.try_run(t,role_ok=False)
        self.assertEqual(t.posts,[])
    def test_expected_version_and_last_second_drift_blocks(self):
        for t,o in ((Fake("stage"),{"expected_deployment_id":R}),(Fake("stage","last_drift"),{})):
            with self.assertRaises(z.g.GateError):self.try_run(t,override=o)
            self.assertEqual(t.posts,[])
    def test_public_ci_or_expired_authority_blocks(self):
        for env,o in (({"CI":"1"},{}),({},{"expires_utc":TIME.isoformat()}),
                      ({},{"watch_exclusive_lease_sha256":"bad"})):
            t=Fake("stage")
            with self.assertRaises(z.g.GateError):self.try_run(t,override=o,env=env)
            self.assertEqual(t.posts,[])
    def test_uncertain_no_retry(self):
        for m in ("post_timeout","foreign_after"):
            t=Fake("stage",m)
            with self.assertRaises(z.g.GateError):self.try_run(t)
            self.assertEqual(len(t.posts),1)
            self.assertNotIn("actual_control_plane_transition_readback",
                             [x["event"] for x in self.events])
    def test_git_check_fails_on_active_writer_or_main_drift(self):
        class FakeGit(z.GitLeaseCheck):
            def __init__(self,active=False,moved=False):self.active=active;self.moved=moved
            def get(self,path):
                if path=="/git/ref/heads/main":
                    return {"ref":"refs/heads/main","object":{"type":"commit","sha":"b"*40 if self.moved else "a"*40}}
                return {"total_count":1,"workflow_runs":[{}]} if self.active else {"total_count":0,"workflow_runs":[]}
        FakeGit().check("a"*40)
        for f in (FakeGit(active=True),FakeGit(moved=True)):
            with self.assertRaises(z.g.GateError):f.check("a"*40)
    def test_local_bytes_mismatch_blocks_without_post(self):
        (self.root/"index.js").write_bytes(b"bad")
        t=Fake("stage")
        with self.assertRaises(z.g.GateError):self.try_run(t)
        self.assertEqual(t.posts,[])
    def test_exact_post_body_and_fixed_origin(self):
        class Response:
            status=200
            def geturl(self):return z.DEPLOYMENTS
            def read(self,n):return f.encode({"success":True,"result":dep(S,{A:100,B:0},0)})
            def __enter__(self):return self
            def __exit__(self,*a):pass
        class Opener:
            def __init__(self):self.requests=[]
            def open(self,req,timeout):
                self.requests.append(req);return Response()
        t=z.Transport();t.opener=Opener()
        r=t.deploy_once(f.TOKEN,"stage",A,B)
        req=t.opener.requests[0]
        self.assertEqual(req.full_url,z.DEPLOYMENTS)
        self.assertEqual(req.get_method(),"POST")
        self.assertEqual(json.loads(req.data),{"strategy":"percentage","versions":[
           {"version_id":A,"percentage":100},{"version_id":B,"percentage":0}]})
        self.assertEqual(r["versions"],{A:100,B:0})
        self.assertEqual(len(t.opener.requests),1)
    def test_exclusive_journal_and_external_pin(self):
        p=self.root/"private.jsonl"
        j=z.Journal(p);j.append({"event":"intent"});j.close()
        self.assertEqual(p.stat().st_mode & 0o777,0o600)
        with self.assertRaises(FileExistsError):z.Journal(p)
        z.evidence_file(p,z.g.sha(p.read_bytes()))
        with self.assertRaises(z.g.GateError):z.evidence_file(p,"0"*64)
    def test_journal_does_not_contain_secrets(self):
        self.try_run(Fake("stage"))
        msg=json.dumps(self.events)
        for v in (f.COOKIE,f.BAD,f.TOKEN,PIN,AUD):self.assertNotIn(v,msg)

if __name__=="__main__":unittest.main()
