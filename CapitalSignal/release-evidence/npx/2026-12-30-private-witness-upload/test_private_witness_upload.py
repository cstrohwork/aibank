"""Synthetic transport only: never real credentials, GET or POST."""
import copy
import datetime as dt
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import private_witness_upload as u
import test_private_module_rollback_gate as f
import test_private_stage_transition as zt
z=u.z
A,B,P=f.INC,f.CAND,f.DEP
MODULE="index.js"
RAW={A:f.P1,B:f.P2}
AUTH="1"*64


def desc(version):
    return {"source_commit":("a" if version==A else "b")*40,"main_module":MODULE,
            "modules":[{"name":MODULE,"content_type":u.MIME,"bytes":len(RAW[version]),
                       "sha256":u.g.sha(RAW[version])}]}

def version(id):
    import base64
    return {"id":id,"main_module":MODULE,"urls":[],"compatibility_date":z.SCRIPT_DATE,
      "bindings":[{"name":"CF_ACCESS_AUD","type":"plain_text","text":AUTH},
                  {"name":"ADMIN_EMAIL_SHA256","type":"plain_text","text":f.PIN}]+
                  (z.candidate_extra_bindings() if id==B else []),
      "annotations":{"workers/tag":u.TAG_PREFIX+u.g.sha(RAW[B])} if id==B else {},
      "modules":[{"name":MODULE,"content_type":u.MIME,"content_base64":base64.b64encode(RAW[id]).decode()}]}

class Fake:
    def __init__(self,mutation=None):
        self.mutation=mutation;self.created=False;self.posts=[];self.lists=0;self.history=0
        self.current=f.deploy(P,f.timestamp(-60),{A:100})
    def get(self,url,headers,limit):
        if url==z.DEPLOYMENTS:
            self.history+=1
            if self.mutation=="pointer_drift" and self.history>=2:
                return f.result({"deployments":[f.deploy(f.OTHER,f.timestamp(-1),{A:100})]})
            if self.created and self.mutation=="deploy_unexpected":
                return f.result({"deployments":[f.deploy(f.RESTORE,f.timestamp(),{B:100})]})
            return f.result({"deployments":[self.current]})
        if url==u.g.CF+"/subdomain":return f.result({"enabled":False,"previews_enabled":False})
        if url.startswith(u.mod.MODERN):
            id=url.removeprefix(u.mod.MODERN).removesuffix("?include=modules")
            v=version(id)
            if id==B and self.mutation=="bad_after_binding":v["bindings"][0]["text"]="2"*64
            if id==B and self.mutation=="missing_after_opt_in":v["bindings"]=[x for x in v["bindings"] if x["name"]!=z.NPX_OPT_IN]
            if id==B and self.mutation=="false_after_opt_in":next(x for x in v["bindings"] if x["name"]==z.NPX_OPT_IN)["text"]="false"
            if id==B and self.mutation=="bad_after_module":v["modules"][0]["content_base64"]="YQ=="
            return f.result(v)
        raise AssertionError("unexpected GET")
    def list_page(self,token,page):
        self.lists+=1
        r=[version(A)]
        if self.created or self.mutation=="existing_candidate":r.append(version(B))
        if self.mutation=="missing_bindings":r[0].pop("bindings")
        d={"success":True,"result":r,"result_info":{"count":len(r),"page":1,"per_page":100,
                  "total_count":len(r),"total_pages":1}}
        if self.mutation=="incomplete_pagination":d["result_info"]["total_count"]=101
        return d
    def upload_once(self,token,incumbent,candidate,raw):
        self.posts.append(u.payload(incumbent,candidate,raw))
        if self.mutation=="timeout":raise u.g.GateError("ambiguous result")
        self.created=True
        return B


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        (self.root/MODULE).write_bytes(RAW[B])
        self.t=f.now()
        plan={"schema":1,"worker":u.cap.SCRIPT,"scope_accession":"0001903883-26-000002",
              "index_sha256":u.g.INDEX,"incumbent":{**desc(A),"version_id":A},"candidate":desc(B)}
        self.e={"plan":f.encode(plan)}
        c=zt.capacity();c.update(utc_day=self.t.date().isoformat(),observed_utc=self.t.isoformat())
        self.e["capacity"]=f.encode(c)
        self.d={"schema":1,"scope":u.SCOPE,"worker":u.cap.SCRIPT,"phase":"upload_only",
                "expected_main_sha":"a"*40,"incumbent_version":A,"expected_deployment_id":P,
                "incumbent_html_sha256":f.HTML_SHA,"index_sha256":u.g.INDEX,
                "candidate_binding_contract_sha256":z.candidate_binding_contract_sha256(),
                "authorized_witness_rows":205,"held_rows_authorized":0,"canonical_rows_authorized":0,
                "not_before_utc":(self.t-dt.timedelta(minutes=1)).isoformat(),
                "expires_utc":(self.t+dt.timedelta(minutes=20)).isoformat()}
        common=("scope","worker","expected_main_sha","incumbent_version","expected_deployment_id",
                "not_before_utc","expires_utc","candidate_binding_contract_sha256")
        self.e["watch"]=f.encode(dict(source_url="https://github.com/cstrohwork/aibank/issues/21#issuecomment-123",
             **{k:self.d[k] for k in common},exclusive_shared_worker_lease=True,
             no_unresolved_candidate_or_upload_intent=True,actions=["upload_exact_version_without_deployment"],
             plan_sha256=u.g.sha(self.e["plan"])))
        self.e["qa"]=f.encode(dict(source_url="https://github.com/cstrohwork/aibank/issues/52#issuecomment-456",
             **{k:self.d[k] for k in common[:5]},plan_sha256=u.g.sha(self.e["plan"]),
             candidate_binding_contract_sha256=self.d["candidate_binding_contract_sha256"],
             capacity_sha256=u.g.sha(self.e["capacity"]),index_sha256=u.g.INDEX,accession=plan["scope_accession"],
             approved_witness_rows=205,held_rows_authorized=0,canonical_rows_authorized=0,
             raw_sql_coverage_reviewed=True,amendment_identity_notice_reviewed=True,
             actual_compiled_bytes_security_regression_reviewed=True,existing_access_only=True,
             approved_upload_without_deployment=True))
        self.repin();self.events=[]
    def tearDown(self):self.tmp.cleanup()
    def repin(self):self.d["evidence_sha256"]={k:u.g.sha(v) for k,v in self.e.items()}
    def run_fake(self,t,env=None,role_ok=True,git_check=lambda main:None):
        receipt={"role_bound_readback_complete":role_ok,"control_plane_before":{"deployment_id":P}}
        with patch.object(u.role,"readback",return_value=receipt),patch.object(u.g,"pins"):
            return u.perform(t,self.d,self.e,self.root,self.root,self.root,f.COOKIE,f.BAD,f.PIN,f.TOKEN,
                     self.events.append,env={} if env is None else env,clock=lambda:self.t,git_check=git_check)
    def test_upload_exact_only_and_actual_returned_id_manifest(self):
        t=Fake();out=self.run_fake(t)
        self.assertEqual(len(t.posts),1)
        b=t.posts[0]
        self.assertEqual(b["bindings"],[
          {"name":"ADMIN_EMAIL_SHA256","type":"inherit","version_id":A},
          {"name":"CF_ACCESS_AUD","type":"inherit","version_id":A},
          {"name":"CF_VERSION_METADATA","type":"version_metadata"},
          {"name":"NPX_ADMIN_PREVIEW_ENABLED","type":"plain_text","text":"true"}])
        self.assertNotIn(f.PIN,json.dumps(b));self.assertNotIn(AUTH,json.dumps(b))
        self.assertEqual(out["candidate_version"],B)
        self.assertEqual(out["candidate_ordinary_traffic_percent"],0)
        self.assertFalse(out["candidate_hosted_reads_verified"])
        self.assertFalse(out["production_acceptance"])
        self.assertEqual(out["canonical_admitted_rows"],0)
        raw=z.canonical(out["manifest"])
        self.assertEqual(u.mod.manifest(raw,u.g.sha(raw),A,B),out["manifest"])
    def test_incomplete_or_conflicting_inventory_fails_before_write(self):
        for mutation in ("existing_candidate","missing_bindings","incomplete_pagination","pointer_drift"):
            t=Fake(mutation)
            with self.assertRaises(u.g.GateError):self.run_fake(t)
            self.assertFalse(t.posts)
    def test_ambiguous_or_regression_after_post_never_retries(self):
        for mutation in ("timeout","deploy_unexpected","bad_after_binding","missing_after_opt_in","false_after_opt_in","bad_after_module"):
            t=Fake(mutation)
            with self.assertRaises(u.g.GateError):self.run_fake(t)
            self.assertEqual(len(t.posts),1)
    def test_private_roles_lease_and_Held_scope_required(self):
        for env,role_ok in (({"CI":"1"},True),({},False)):
            t=Fake()
            with self.assertRaises(u.g.GateError):self.run_fake(t,env=env,role_ok=role_ok)
            self.assertFalse(t.posts)
        for k,v in (("held_rows_authorized",1),("canonical_rows_authorized",1),("authorized_witness_rows",206),
                    ("expires_utc",self.t.isoformat())):
            old=self.d[k];self.d[k]=v;t=Fake()
            with self.assertRaises(u.g.GateError):self.run_fake(t)
            self.assertFalse(t.posts);self.d[k]=old
    def test_private_review_origin_projections_exact(self):
        q=json.loads(self.e["qa"]);q["plan_sha256"]="0"*64
        self.e["qa"]=f.encode(q);self.repin();t=Fake()
        with self.assertRaises(u.g.GateError):self.run_fake(t)
        self.assertFalse(t.posts)
    def test_unresolved_intent_blocks(self):
        w=json.loads(self.e["watch"]);w["no_unresolved_candidate_or_upload_intent"]=False
        self.e["watch"]=f.encode(w);self.repin();t=Fake()
        with self.assertRaises(u.g.GateError):self.run_fake(t)
        self.assertFalse(t.posts)
    def test_compiled_bytes_change_and_main_mismatch_block(self):
        t=Fake();(self.root/MODULE).write_bytes(b"x"*len(RAW[B]))
        with self.assertRaises(u.g.GateError):self.run_fake(t)
        self.assertFalse(t.posts)
        (self.root/MODULE).write_bytes(RAW[B])
        def git(_):raise u.g.GateError("source drift")
        with self.assertRaises(u.g.GateError):self.run_fake(t,git_check=git)
        self.assertFalse(t.posts)
    def test_fixed_create_URL_deploy_false_no_retry(self):
        class Reply(io.BytesIO):
            status=200
            def geturl(self):return u.CREATE
        class Op:
            def __init__(self,fail=False):self.calls=[];self.fail=fail
            def open(self,req,timeout):
                self.calls.append((req,timeout))
                if self.fail:raise TimeoutError()
                return Reply(f.encode({"success":True,"result":{"id":B}}))
        t=u.Transport();op=Op();t.opener=op
        self.assertEqual(t.upload_once(f.TOKEN,A,desc(B),RAW[B]),B)
        req,timeout=op.calls[0]
        self.assertEqual((req.full_url,req.method,timeout),(u.VERSIONS+"?deploy=false","POST",25))
        self.assertNotIn("deploy",json.loads(req.data));self.assertNotIn(f.TOKEN,req.data.decode())
        self.assertEqual(len(op.calls),1)
        op=Op(True);t.opener=op
        with self.assertRaises(u.g.GateError):t.upload_once(f.TOKEN,A,desc(B),RAW[B])
        self.assertEqual(len(op.calls),1)
    def test_tagged_version_without_binding_marker_blocks(self):
        with self.assertRaises(u.g.GateError):u.no_conflicting_candidate(
          {A:{"candidate_tag":None,"version_marker":False},B:{"candidate_tag":"npx205-old","version_marker":False}},A)
    def test_version_inventory_all_pages_and_duplicate_id_reject(self):
        count=101
        versions=[{"id":f"a0000000-0000-4000-8000-{i:012d}","annotations":{},"bindings":[]} for i in range(count)]
        class Page:
            def __init__(self,dup=False):self.dup=dup
            def list_page(self,_,page):
                r=versions[:100] if page==1 else [versions[0] if self.dup else versions[100]]
                return {"success":True,"result":r,"result_info":{"count":len(r),"page":page,"per_page":100,
                         "total_count":101,"total_pages":2}}
        self.assertEqual(len(u.inventory(Page(),f.TOKEN)),101)
        with self.assertRaises(u.g.GateError):u.inventory(Page(True),f.TOKEN)

if __name__=="__main__":unittest.main()
