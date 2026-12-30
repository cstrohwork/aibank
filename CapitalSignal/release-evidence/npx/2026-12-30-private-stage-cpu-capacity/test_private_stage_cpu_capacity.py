"""Synthetic provider logs/quotas and exact retained bytes; zero network."""
import copy
import datetime as dt
import unittest
from unittest.mock import patch

import private_stage_cpu_capacity as c
import test_private_role_bound_stage as f

class Rays(f.Fake):
    def __init__(self, mutation=None):
        super().__init__(stage=True)
        self.ray_mutation=mutation
    def get(self,url,headers,limit):
        r=super().get(url,headers,limit)
        if self.ray_mutation!="missing":
            r.headers["cf-ray"]=("1234567890abcdef" if self.ray_mutation=="repeat"
                                 else f"{len(self.calls):016x}")+"-IAD"
        return r

def quota(when,used=1000):
    return {"plan":"Free","account_tag_sha256":c.g.sha(c.role.ACCOUNT.encode()),
            "utc_day":when.date().isoformat(),"observed_utc":when.isoformat(),
            "counter_scope":"account_worker_requests_utc_day","sampling":"exact",
            "requests_today":used,"other_workers_reserve":50000,"release_reserve":700,
            "reviewed_projection_sha256":"a"*64}

def capture(mutation=None):
    fake=Rays(mutation)
    transport=c.TraceTransport(fake,f.CAND,f.RAW)
    d=c.role.readback(transport,"stage",f.INC,f.CAND,f.HTML_SHA,
        f.ADMIN_COOKIE,f.NONADMIN_COOKIE,f.TOKEN,f.PIN,f.INDEX,f.ROOT/"assets",env={})
    return d,transport

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d,t=capture()
        assert cls.d["role_bound_readback_complete"],cls.d
        cls.dep,cls.start,cls.end=c.role_pin(cls.d,f.CAND)
        cls.trace={"schema":1,"candidate_version":f.CAND,"deployment_id":cls.dep,
                   "role_receipt_sha256":"b"*64,"entries":t.entries}
        cls.logs={"script":c.SCRIPT,"version_id":f.CAND,
                  "projection":"one_actual_unsampled_fetch_event_per_ray","rows":[
            {"ray_id":e["ray_id"],"script_name":c.SCRIPT,"version_id":f.CAND,"event_type":"fetch",
             "outcome":"ok","cpu_time_ms":9,"wall_time_ms":10,"event_timestamp_utc":e["finished_utc"],
             "status":e["status"],"request_path":e["path"]} for e in t.entries]}
        cls.pre=quota(cls.start)
        cls.post=quota(cls.end,1500)

    def verify(self,**changes):
        args=dict(d=self.d,dsha="b"*64,trace=copy.deepcopy(self.trace),logs=copy.deepcopy(self.logs),
                  pre=copy.deepcopy(self.pre),post=copy.deepcopy(self.post),raws=f.RAW,now=self.end)
        args.update(changes)
        return c.verify(**args)

    def test_exact_join(self):
        result=self.verify()
        self.assertEqual((result["positive_fetches"],result["invalid_or_unknown_fetches"],
                          result["exact_worker_denials"],result["matched_provider_events"]),(145,136,6,287))
        self.assertFalse(result["provider_export_origin_independently_verified_by_code"])
        self.assertFalse(result["production_acceptance"])
    def test_missing_or_repeat_ray(self):
        for mutation in ("missing","repeat"):
            d,_=capture(mutation)
            self.assertFalse(d["role_bound_readback_complete"])
    def test_cpu_cap_or_untyped(self):
        for value in (10,11,9.0,True,-1):
            logs=copy.deepcopy(self.logs);logs["rows"][0]["cpu_time_ms"]=value
            with self.assertRaises(c.g.GateError):self.verify(logs=logs)
    def test_event_wrong_version_path_status_outcome(self):
        for key,value in (("version_id",f.INC),("request_path","/"),("status",302),
                          ("outcome","exceededCpu"),("event_type","scheduled"),
                          ("event_timestamp_utc",(self.start-dt.timedelta(minutes=1)).isoformat())):
            logs=copy.deepcopy(self.logs);logs["rows"][0][key]=value
            with self.assertRaises(c.g.GateError):self.verify(logs=logs)
    def test_partial_duplicate_or_extra_logs(self):
        for rows in (self.logs["rows"][:-1],self.logs["rows"]+[self.logs["rows"][0]]):
            logs=dict(self.logs,rows=rows)
            with self.assertRaises(c.g.GateError):self.verify(logs=logs)
    def test_log_private_payload_rejected(self):
        logs=copy.deepcopy(self.logs);logs["rows"][0]["headers"]={"Cookie":"synthetic"}
        with self.assertRaises(c.g.GateError):self.verify(logs=logs)
    def test_trace_roster_missing(self):
        trace=copy.deepcopy(self.trace);trace["entries"].pop(0)
        with self.assertRaises(c.g.GateError):self.verify(trace=trace)
    def test_capacity_budget_and_scope(self):
        for key,value in (("requests_today",50000),("sampling","sampled"),("plan","Paid"),
                          ("other_workers_reserve",0),("release_reserve",699),
                          ("account_tag_sha256","0"*64),("counter_scope","script")):
            pre=dict(self.pre);pre[key]=value
            with self.assertRaises(c.g.GateError):self.verify(pre=pre)
    def test_stale_or_day_reset(self):
        pre=dict(self.pre,observed_utc=(self.start-dt.timedelta(minutes=6)).isoformat())
        with self.assertRaises(c.g.GateError):self.verify(pre=pre)
        post=dict(self.post,utc_day=(self.end.date()-dt.timedelta(days=1)).isoformat())
        with self.assertRaises(c.g.GateError):self.verify(post=post)
        post=dict(self.post,requests_today=self.pre["requests_today"]+286)
        with self.assertRaises(c.g.GateError):self.verify(post=post)
    def test_role_and_deployment_binding(self):
        trace=dict(self.trace,deployment_id=f.CAND)
        with self.assertRaises(c.g.GateError):self.verify(trace=trace)
        trace=dict(self.trace,role_receipt_sha256="0"*64)
        with self.assertRaises(c.g.GateError):self.verify(trace=trace)
    def test_private_environment(self):
        for value in ("CI","GITHUB_ACTIONS"):
            with self.assertRaises(c.g.GateError):c.private({value:"true"})

if __name__=="__main__":unittest.main()
