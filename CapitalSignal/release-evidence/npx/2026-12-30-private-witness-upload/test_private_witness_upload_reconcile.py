"""Synthetic transport only, never provider access or actual role claims."""
import copy
import json
import unittest
from unittest.mock import patch

import private_witness_upload_reconcile as r
import test_private_witness_upload as t

u,z,f=t.u,t.z,t.f
A,B,P=t.A,t.B,t.P


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        self.baseline=t.Tests("test_upload_exact_only_and_actual_returned_id_manifest")
        self.baseline.setUp()
        self.addCleanup(self.baseline.tearDown)
        x=self.baseline
        interrupted=t.Fake("timeout")
        with self.assertRaises(u.g.GateError):x.run_fake(interrupted)
        self.assertEqual(len(interrupted.posts),1)
        self.intent=copy.deepcopy(x.events[0])
        self.initial_provider_pointer=copy.deepcopy(interrupted.current)
        self.assertIn("pre_upload_roster_sha256",self.intent)
        self.assertIn("pre_upload_history_sha256",self.intent)
        self.assertIn("upload_approval_projection_sha256",self.intent)
        self.d=copy.deepcopy(x.d);self.d["phase"]=r.PHASE
        self.e=copy.deepcopy(x.e)
        self.clock=x.t
        self.set_journal([self.intent,{"event":r.BLOCK,"utc":x.t.isoformat()}])
        self.events=[]

    def set_journal(self,rows):
        self.e["prior_journal"]=b"".join(z.canonical(x)+b"\n" for x in rows)
        self.repin()

    def repin(self):
        d=self.d;e=self.e
        common=("scope","worker","expected_main_sha","incumbent_version","expected_deployment_id",
                "not_before_utc","expires_utc","candidate_binding_contract_sha256")
        projection={**{k:d[k] for k in common},"plan_sha256":u.g.sha(e["plan"]),
            "capacity_sha256":u.g.sha(e["capacity"]),"prior_journal_sha256":u.g.sha(e["prior_journal"]),
            "upload_approval_projection_sha256":self.intent["upload_approval_projection_sha256"]}
        e["watch"]=f.encode(dict(projection,source_url="https://github.com/cstrohwork/aibank/issues/21#issuecomment-123",
            exclusive_shared_worker_lease=True,only_unresolved_intent_is_this_exact_journal=True,
            actions=["reconcile_exact_prior_upload_read_only"]))
        e["qa"]=f.encode(dict(projection,source_url="https://github.com/cstrohwork/aibank/issues/52#issuecomment-456",
            approved_exact_prior_upload_reconciliation_only=True,index_sha256=u.g.INDEX,
            accession="0001903883-26-000002",approved_witness_rows=205,held_rows_authorized=0,
            canonical_rows_authorized=0,raw_sql_coverage_reviewed=True,amendment_identity_notice_reviewed=True,
            actual_compiled_bytes_security_regression_reviewed=True,existing_access_only=True))
        self.hashes()

    def hashes(self):self.d["evidence_sha256"]={k:u.g.sha(v) for k,v in self.e.items()}

    def run_fake(self,transport=None,env=None,role_ok=True,git=lambda _:None):
        transport=t.Fake() if transport is None else transport
        transport.created=True
        transport.current=copy.deepcopy(self.initial_provider_pointer)
        receipt={"role_bound_readback_complete":role_ok,"provider_roster_readback_complete":role_ok,"control_plane_before":{"deployment_id":P}}
        root=self.baseline.root
        with patch.object(u.role,"readback",return_value=receipt),patch.object(u.g,"pins"):
            return r.perform(transport,self.d,self.e,root,root,root,f.COOKIE,f.BAD,f.PIN,f.TOKEN,
                    self.events.append,env={} if env is None else env,clock=lambda:self.clock,git_check=git)

    def test_unique_prior_timeout_reconciled_exact_manifest_no_post(self):
        provider=t.Fake();result=self.run_fake(provider)
        self.assertEqual(provider.posts,[])
        self.assertEqual(result["candidate_version"],B)
        self.assertEqual(result["provider_mutation_attempts"],0)
        self.assertEqual(result["candidate_ordinary_traffic_percent"],0)
        self.assertFalse(result["retry_authorized"])
        self.assertFalse(result["production_acceptance"])
        self.assertFalse(result["candidate_hosted_reads_verified"])
        self.assertEqual(result["canonical_admitted_rows"],0)
        manifest=z.canonical(result["manifest"])
        self.assertEqual(u.mod.manifest(manifest,u.g.sha(manifest),A,B),result["manifest"])
        self.assertNotIn(f.PIN,json.dumps(result))
        self.assertNotIn(t.AUTH,json.dumps(result))
        self.assertFalse(hasattr(r.ReadOnlyTransport(),"upload_once"))
        self.assertFalse(hasattr(r.ReadOnlyTransport(),"deploy_once"))

    def test_returned_id_must_match_actual_unique_candidate(self):
        self.set_journal([self.intent,{"event":r.RETURNED,"candidate_version":B,
            "ordinary_candidate_traffic_percent":None}])
        self.assertEqual(self.run_fake()["candidate_version"],B)
        self.set_journal([self.intent,{"event":r.RETURNED,"candidate_version":f.OTHER,
            "ordinary_candidate_traffic_percent":None}])
        provider=t.Fake()
        with self.assertRaises(u.g.GateError):self.run_fake(provider)
        self.assertFalse(provider.posts)

    def test_absence_multiple_and_replaced_prior_id_never_retry(self):
        class Roster(t.Fake):
            def __init__(self,kind):super().__init__();self.kind=kind
            def list_page(self,token,page):
                d=super().list_page(token,page);rows=d["result"]
                if self.kind=="absent":rows.pop()
                if self.kind=="multiple":
                    x=copy.deepcopy(rows[-1]);x["id"]=f.OTHER;rows.append(x)
                if self.kind=="replaced":
                    rows[0]["id"]=f.OTHER
                if self.kind=="extra":
                    x=copy.deepcopy(rows[0]);x["id"]=f.OTHER;rows.append(x)
                if self.kind=="tag":
                    rows[-1]["annotations"]["workers/tag"]="npx205-unexpected"
                if self.kind=="marker":
                    rows[-1]["bindings"]=[x for x in rows[-1]["bindings"] if x["name"] not in (z.METADATA_BINDING,z.NPX_OPT_IN)]
                d["result_info"].update(count=len(rows),total_count=len(rows))
                return d
        for kind in ("absent","multiple","replaced","extra","tag","marker"):
            with self.subTest(kind=kind):
                provider=Roster(kind)
                with self.assertRaises(u.g.GateError):self.run_fake(provider)
                self.assertFalse(provider.posts)
        self.assertFalse(self.events)

    def test_exact_actual_provider_bytes_roles_history_fail_closed(self):
        for kind in ("deploy_unexpected","bad_after_binding","missing_after_opt_in","false_after_opt_in","bad_after_module","pointer_drift"):
            provider=t.Fake(kind)
            with self.assertRaises(u.g.GateError):self.run_fake(provider)
            self.assertFalse(provider.posts)
        for kwargs in ({"role_ok":False},{"env":{"CI":"1"}}):
            provider=t.Fake()
            with self.assertRaises(u.g.GateError):self.run_fake(provider,**kwargs)
            self.assertFalse(provider.posts)

    def test_bad_prior_journal_pins_and_completed_receipt_fail_closed(self):
        for field in ("pre_upload_roster_sha256","pre_upload_history_sha256","candidate_module_sha256","candidate_binding_contract_sha256"):
            bad=dict(self.intent);bad[field]="0"*64
            self.set_journal([bad])
            with self.assertRaises(u.g.GateError):self.run_fake()
        bad=dict(self.intent);del bad["pre_upload_roster_sha256"]
        self.set_journal([bad])
        with self.assertRaises(u.g.GateError):self.run_fake()
        self.set_journal([self.intent,{"event":r.DONE}])
        with self.assertRaises(u.g.GateError):self.run_fake()
        self.set_journal([self.intent,self.intent])
        with self.assertRaises(u.g.GateError):self.run_fake()

    def test_fresh_independent_lease_and_qa_required_not_prior_upload(self):
        for role,key,value in (("watch","actions",["upload_exact_version_without_deployment"]),
                    ("watch","only_unresolved_intent_is_this_exact_journal",False),
                    ("qa","held_rows_authorized",1),
                    ("qa","prior_journal_sha256","0"*64)):
            old=self.e[role]
            payload=json.loads(old);payload[key]=value;self.e[role]=f.encode(payload);self.hashes()
            with self.assertRaises(u.g.GateError):self.run_fake()
            self.e[role]=old;self.hashes()
        def changed(_):raise u.g.GateError("main changed")
        with self.assertRaises(u.g.GateError):self.run_fake(git=changed)

    def test_actual_detail_tag_must_match_list(self):
        class DetailDrift(t.Fake):
            def get(self,url,headers,limit):
                v=super().get(url,headers,limit)
                if url==u.mod.MODERN+B+"?include=modules":
                    d=json.loads(v.data);d["result"]["annotations"]["workers/tag"]="wrong"
                    return f.result(d["result"])
                return v
        with self.assertRaises(u.g.GateError):self.run_fake(DetailDrift())

    def test_prior_journal_owner_only_permissions(self):
        path=self.baseline.root/"private.jsonl"
        path.write_bytes(self.e["prior_journal"]);path.chmod(0o600)
        self.assertEqual(r.private_journal(path),self.e["prior_journal"])
        link=self.baseline.root/"symlink.jsonl";link.symlink_to(path)
        with self.assertRaises(OSError):r.private_journal(link)
        path.chmod(0o644)
        with self.assertRaises(u.g.GateError):r.private_journal(path)


if __name__=="__main__":unittest.main()
