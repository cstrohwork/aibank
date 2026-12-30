"""Targeted private gate logic: synthetic provider/role/receipt transport only."""
import base64
import copy
import datetime as dt
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

import npx_initial_wan_gate as g
import npx_zero_traffic_stage_gate as s
import private_role_bound_stage as role
import private_module_rollback_gate as n

INC='55555555-5555-4555-8555-555555555555'
CAND='33333333-3333-4333-8333-333333333333'
DEP='44444444-4444-4444-8444-444444444444'
RESTORE='77777777-7777-4777-8777-777777777777'
OTHER='88888888-8888-4888-8888-888888888888'
COOKIE='CF_Authorization=synthetic.admin.fixture'
BAD='CF_Authorization=synthetic.nonadmin.fixture'
TOKEN='synthetic.control.fixture'
ADMIN='synthetic-admin@example.invalid'
NONADMIN='synthetic-other@example.invalid'
PIN=g.sha(ADMIN.encode())
HTML=b'<html>Capital Signal synthetic incumbent</html>'
HTML_SHA=g.sha(HTML)
SECRETS=(COOKIE,BAD,TOKEN,ADMIN,NONADMIN,PIN,'sensitive-module-source-not-output','SYNTHETIC_PROVIDER_SECRET')
P1=b'sensitive-module-source-not-output'
P2=b'candidate fixture bundled JS bytes reviewed offline'
P3=b'candidate second module with exact content'
SOURCE={INC:{'index.js':P1},CAND:{'index.js':P2,'data.bin':P3}}
TYPES={'index.js':'application/javascript+module','data.bin':'application/octet-stream'}
UTC=dt.timezone.utc

def encode(o):return json.dumps(o,sort_keys=True).encode()
def now():return dt.datetime.now(UTC)
def timestamp(offset=0):return (now()+dt.timedelta(seconds=offset)).isoformat()
def approved():
    return {'schema':1,'worker':'aibank-dashboard','scope_accession':'0001903883-26-000002',
            'index_sha256':g.INDEX,**{k:{'version_id':v,'source_commit':'a'*40 if k=='incumbent' else 'b'*40,
            'main_module':'index.js','modules':[{'name':name,'content_type':TYPES[name],'bytes':len(b),
            'sha256':g.sha(b)} for name,b in SOURCE[v].items()]} for k,v in [('incumbent',INC),('candidate',CAND)]}}
def proof():
    stage={'phase':'stage','role_gate_schema':1,'role_bound_readback_complete':True,
          'network_readback_complete':True,'provider_roster_readback_complete':True,'existing_nonadmin_tested':True,
          'index_sha256':g.INDEX,'scope_accession':'0001903883-26-000002','asset_count':45,'rows_in_witness':205,
          'incumbent_html_sha256':HTML_SHA,'started_utc':timestamp(-20),'finished_utc':timestamp(-10),
          'role_proof':{k:True for k in ('actual_cloudflare_same_host_identity_pair','distinct_user_uuid_and_email',
          'admin_role_matches_operator_pin','nonadmin_role_differs_from_operator_pin',
          'exact_admin_incumbent_200_and_nonadmin_worker_403','default_npx_inactive',
          'exact_stage_admin_page_range_and_nonadmin_worker_403','actual_identity_pair_unchanged_after',
          'exact_worker_role_denials_rechecked')},
          'checks':{'initial_anonymous_denials':2,'existing_nonadmin_denials':2,'static_exact':5,
          'static_denials':5,'pin_exact':1,'pin_denial':1,'range_exact':135,'asset_denials':45,
          'invalid_range_denials':135,'unknown_asset_denials':1,'authorized_default_dashboard':2,
          'default_inactive_routes_before':2,'default_inactive_routes_after':2}}
    roster={'deployment_id':DEP,'version_percentages':{INC:100,CAND:0},'exact_versions_verified':True,
            'workers_dev_enabled':False,'preview_urls_enabled':False}
    stage['control_plane_before']=roster;stage['control_plane_after']=roster
    raw=encode(stage)
    browser={'source':'actual-existing-protected-host-private-operator','index_sha256':g.INDEX,
      'started_from_stage_receipt_sha256':g.sha(raw),'hosted_browser_through_fixed_get_adapter':True,
      'roster_before_after_exact':True,'strict_distinct_access_principals_rechecked':True,
      'exact_nonadmin_worker_denials_rechecked':True,'production_write':False,'canonical_admission':False,
      'browser':{'page_rows_exact':205,'full_export_rows_exact':205,'sql_cells_compared':15170,
                 'additional_query_rows':5,'additional_sql_cells':148},
      'relay':{'requests':25,'exact_responses':25,'failed':False}}
    return raw,encode(browser)

def response(code,data=b'',headers=None):
    return g.Response(code,headers or {},data,1.0)
def result(data):
    return response(200,encode({'success':True,'result':data}))
def deploy(id,created,versions):
    return {'id':id,'created_on':created,'versions':[{'version_id':k,'percentage':v} for k,v in versions.items()],
            'private_metadata':'SYNTHETIC_PROVIDER_SECRET'}

class Fake:
    def __init__(self,stage_clock,restore_clock=None,mutation=None):
        self.stage_clock=stage_clock;self.restore_clock=restore_clock;self.mutation=mutation
        self.calls=[];self.module_reads=0;self.history_reads=0;self.identity_reads=0
    def get(self,url,headers,limit):
        self.calls.append(url)
        if url.startswith(n.MODERN):
            assert headers=={'Authorization':'Bearer '+TOKEN,'Accept':'application/json'}
            self.module_reads+=1
            ver=url[len(n.MODERN):].removesuffix('?include=modules')
            mods=[{'name':name,'content_type':TYPES[name],'content_base64':base64.b64encode(b).decode()}
                  for name,b in SOURCE[ver].items()]
            d={'id':ver,'main_module':'index.js','urls':[],'modules':mods,
               'bindings':[{'secret':'SYNTHETIC_PROVIDER_SECRET'}]}
            if self.mutation=='wrong_digest' and ver==CAND:mods[0]['content_base64']=base64.b64encode(b'X'*len(P2)).decode()
            if self.mutation=='module_drift' and self.module_reads>=3:mods[0]['content_base64']=base64.b64encode(b'X'*len(SOURCE[ver]['index.js'])).decode()
            if self.mutation=='wrong_name':mods[0]['name']='other.js'
            if self.mutation=='wrong_mime':mods[0]['content_type']='text/plain'
            if self.mutation=='duplicate_module' and ver==CAND:mods[1]=mods[0].copy()
            if self.mutation=='extra_module':mods.append(mods[0].copy())
            if self.mutation=='invalid_base64':mods[0]['content_base64']='!'*len(mods[0]['content_base64'])
            if self.mutation=='unexpected_preview':d['urls']=['https://fixture.invalid/']
            if self.mutation=='wrong_main':d['main_module']='different.js'
            if self.mutation=='wrong_version':d['id']=OTHER
            if self.mutation=='403':return response(403,b'SYNTHETIC_PROVIDER_SECRET')
            return result(d)
        if url.startswith(g.CF):
            assert headers=={'Authorization':'Bearer '+TOKEN,'Accept':'application/json'}
            path=url[len(g.CF):]
            if path=='/deployments':
                self.history_reads+=1
                ds=[deploy(DEP,self.stage_clock,{INC:100,CAND:0})]
                if self.restore_clock:
                    ds.insert(0,deploy(RESTORE,self.restore_clock,{INC:100}))
                    if self.mutation=='wrong_previous':ds[1]['id']=OTHER
                    if self.mutation=='intervening_deployment':ds.insert(1,deploy(OTHER,self.stage_clock,{INC:100}))
                    if self.mutation=='wrong_restore_clock':ds[0]['created_on']=timestamp(-600)
                if self.mutation=='roster_drift' and self.history_reads>=3:ds[0]['id']=OTHER
                return result({'deployments':ds})
            if path.startswith('/versions/'):return result({'id':path.split('/')[-1]})
            if path=='/subdomain':return result({'enabled':False,'previews_enabled':False})
            raise AssertionError(path)
        assert url.startswith(g.HOST+'/') and 'Authorization' not in headers
        path=url[len(g.HOST):];cookie=headers.get('Cookie');selector=headers.get(s.OVERRIDE)
        if path==role.IDENTITY:
            self.identity_reads+=1
            return response(200,encode({'email':ADMIN if cookie==COOKIE else NONADMIN,
                'user_uuid':'11111111-1111-4111-8111-111111111111' if cookie==COOKIE else
                '22222222-2222-4222-8222-222222222222','account_id':role.ACCOUNT}),
                {'content-type':'application/json'})
        if cookie==COOKIE:
            if path=='/':
                return response(200,HTML,{'content-type':'text/html','cache-control':'no-store',
                    'x-content-type-options':'nosniff'})
            if selector and self.mutation=='stale_selector_serves':return response(200,b'candidate valid')
            return response(404)
        if cookie==BAD and path=='/':
            return response(403,b'Forbidden',{'content-type':'text/plain','cache-control':'no-store',
                'x-content-type-options':'nosniff','referrer-policy':'no-referrer'})
        if cookie is None:
            return response(302,headers={'location':'https://'+g.ACCESS_HOST+'/login'})
        raise AssertionError(path)

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        for name,b in SOURCE[CAND].items():(self.root/name).write_bytes(b)
        self.m=encode(approved());self.mpin=g.sha(self.m)
        self.stage_raw,self.browser_raw=proof();self.clock=timestamp(-40)
    def tearDown(self):self.tmp.cleanup()
    def stage(self,t=None,**kw):
        t=t or Fake(self.clock)
        o={'phase':'stage','incumbent':INC,'candidate':CAND,'html_sha':HTML_SHA,'admin':COOKIE,
            'nonadmin':BAD,'token':TOKEN,'role_pin':PIN,'mraw':self.m,'mpin':self.mpin,
            'candidate_dir':self.root,'stage_raw':self.stage_raw,'browser_raw':self.browser_raw,'env':{}}
        o.update(kw)
        r=n.run(t,**o);self.safe(r)
        return r,t
    def safe(self,r):
        for val in SECRETS:self.assertNotIn(val,json.dumps(r))
        for k in ('operator_action_performed_by_this_gate','production_writes','canonical_admission',
                  'independent_release_approval','cpu_quota_verified','operator_authority_verified'):
            self.assertIs(r[k],False)
    def prior(self):
        r,t=self.stage();self.assertTrue(r['exact_module_readback_complete'],r)
        # Independent action simulation after the observed stage; no actual action.
        r['finished_utc']=timestamp(-3)
        prior=encode(r)
        action=encode({'schema':1,'stage_module_receipt_sha256':g.sha(prior),'previous_deployment_id':DEP,
                    'restored_deployment_id':RESTORE,'action_completed_utc':timestamp(-1),
                    'separately_authorized_operator_record':True})
        return prior,action
    def rollback(self,mutation=None,**overrides):
        prior,action=self.prior()
        t=Fake(self.clock,timestamp(-2),mutation)
        return self.stage(t,phase='rollback',prior_raw=prior,prior_pin=g.sha(prior),
                          action_raw=action,action_pin=g.sha(action),**overrides)
    def test_module_bytes_and_roster_rechecked(self):
        r,t=self.stage()
        self.assertTrue(r['exact_module_readback_complete'],r)
        self.assertEqual(t.module_reads,4);self.assertEqual(t.identity_reads,4)
        self.assertEqual(r['modules']['candidate']['module_count'],2)
        self.assertEqual(r['modules']['candidate']['module_bytes'],len(P2)+len(P3))
        self.assertEqual(r['history']['current']['deployment_id'],DEP)
        self.assertFalse(r['actual_provider_rollback_transition_verified'])
        print('SYNTHETIC_MODULE_STAGE',json.dumps({'provider_module_reads':t.module_reads,
               'total_gets':len(t.calls),'two_version_rosters':r['modules'],'real_gets':0},sort_keys=True))
    def test_mutated_provider_modules_fail(self):
        for m in ('wrong_digest','module_drift','wrong_name','wrong_mime','duplicate_module','extra_module',
                  'invalid_base64','unexpected_preview','wrong_main','wrong_version','403','roster_drift'):
            with self.subTest(m=m):
                r,t=self.stage(Fake(self.clock,mutation=m))
                self.assertFalse(r['exact_module_readback_complete'],r)
    def test_local_module_and_independent_manifest_pin_required(self):
        r,t=self.stage(mpin='0'*64);self.assertFalse(r['exact_module_readback_complete']);self.assertFalse(t.calls)
        (self.root/'index.js').write_bytes(b'X'*len(P2))
        r,t=self.stage();self.assertFalse(r['exact_module_readback_complete']);self.assertFalse(t.calls)
    def test_private_prerequisites_fail_before_transport(self):
        for opts in ({'env':{'GITHUB_ACTIONS':'true'}},{'admin':''},{'nonadmin':COOKIE},{'role_pin':''},{'token':''}):
            r,t=self.stage(**opts);self.assertFalse(r['exact_module_readback_complete']);self.assertFalse(t.calls)
    def test_stage_browser_cannot_be_substituted(self):
        b=json.loads(self.browser_raw);b['started_from_stage_receipt_sha256']='0'*64
        r,t=self.stage(browser_raw=encode(b));self.assertFalse(r['exact_module_readback_complete']);self.assertFalse(t.calls)
        b=json.loads(self.browser_raw);b['browser']['sql_cells_compared']=15169
        r,t=self.stage(browser_raw=encode(b));self.assertFalse(r['exact_module_readback_complete']);self.assertFalse(t.calls)
    def test_rollback_transition_provider_history_and_modules(self):
        r,t=self.rollback()
        self.assertTrue(r['actual_provider_rollback_transition_verified'],r)
        self.assertEqual(r['history']['previous']['deployment_id'],DEP)
        self.assertEqual(r['history']['current']['deployment_id'],RESTORE)
        self.assertEqual(r['rollback_anonymous_denials'],4)
        self.assertEqual(t.module_reads,4)
        print('SYNTHETIC_MODULE_ROLLBACK',json.dumps({'total_gets':len(t.calls),
              'provider_module_reads':t.module_reads,'stale_selector_inactive':True,'real_gets':0}))
    def test_rollback_rejects_nonadjacent_wrong_clock_stale_selector_or_substitution(self):
        for m in ('wrong_previous','intervening_deployment','wrong_restore_clock','roster_drift',
                  'stale_selector_serves','wrong_digest','module_drift'):
            with self.subTest(m=m):
                r,t=self.rollback(m);self.assertFalse(r['actual_provider_rollback_transition_verified'],r)
    def test_rollback_requires_independent_action_and_prior_receipt_pins(self):
        prior,action=self.prior()
        r,t=self.stage(Fake(self.clock,timestamp(-2)),phase='rollback',prior_raw=prior,prior_pin='0'*64,
                       action_raw=action,action_pin=g.sha(action))
        self.assertFalse(r['actual_provider_rollback_transition_verified']);self.assertFalse(t.calls)
        r,t=self.stage(Fake(self.clock,timestamp(-2)),phase='rollback',prior_raw=prior,prior_pin=g.sha(prior),
                       action_raw=action,action_pin='0'*64)
        self.assertFalse(r['actual_provider_rollback_transition_verified']);self.assertFalse(t.calls)
        a=json.loads(action);a['previous_deployment_id']=OTHER;raw=encode(a)
        r,t=self.stage(Fake(self.clock,timestamp(-2)),phase='rollback',prior_raw=prior,prior_pin=g.sha(prior),
                       action_raw=raw,action_pin=g.sha(raw))
        self.assertFalse(r['actual_provider_rollback_transition_verified']);self.assertFalse(t.calls)
    def test_unsafe_or_duplicate_module_pins_rejected(self):
        for name in ('../escape','/index.js','x//file','x/./file'):
            d=approved();d['candidate']['modules'][0]['name']=name;raw=encode(d)
            r,t=self.stage(mraw=raw,mpin=g.sha(raw));self.assertFalse(r['exact_module_readback_complete']);self.assertFalse(t.calls)
        d=approved();d['candidate']['modules'].append(copy.deepcopy(d['candidate']['modules'][0]));raw=encode(d)
        r,t=self.stage(mraw=raw,mpin=g.sha(raw));self.assertFalse(r['exact_module_readback_complete']);self.assertFalse(t.calls)
    def test_real_transport_only_exact_read_only_version_endpoint(self):
        class Reply:
            status=200
            def __enter__(self):return self
            def __exit__(self,*a):return False
            def read(self,n):return b'{"success":true}'
        class Opener:
            def __init__(self):self.calls=[]
            def open(self,req,timeout):
                self.calls.append((req.full_url,req.get_method(),timeout))
                return Reply()
        t=n.Transport();t.opener=Opener()
        url=n.MODERN+INC+'?include=modules'
        h={'Authorization':'Bearer '+TOKEN,'Accept':'application/json'}
        self.assertEqual(t.get(url,h,1000).status,200)
        self.assertEqual(t.opener.calls,[(url,'GET',12)])
        for bad in (n.MODERN+'latest?include=modules',n.MODERN+INC+'?include=modules,sourcemaps',
                    n.MODERN+INC+'/content',n.MODERN+'../'+INC+'?include=modules'):
            with self.assertRaises(n.GateError):t.get(bad,h,1000)
        with self.assertRaises(n.GateError):t.get(url,{**h,'Cookie':COOKIE},1000)
        self.assertEqual(len(t.opener.calls),1)
    def test_cli_no_credentials_and_private_exclusive_receipt(self):
        manifest=self.root/'manifest.json';manifest.write_bytes(self.m)
        stage=self.root/'role.json';stage.write_bytes(self.stage_raw)
        browser=self.root/'browser.json';browser.write_bytes(self.browser_raw)
        out=self.root/'receipt.json'
        argv=['gate','--private-operator-run','--phase','stage','--incumbent',INC,'--candidate',CAND,
              '--incumbent-html-sha256',HTML_SHA,'--manifest',str(manifest),'--manifest-sha256',self.mpin,
              '--candidate-module-dir',str(self.root),'--role-stage-receipt',str(stage),
              '--browser-receipt',str(browser),'--out',str(out)]
        t=Fake(self.clock)
        with patch.dict(os.environ,{},clear=True),patch.object(sys,'argv',argv),patch.object(n,'Transport',return_value=t):
            self.assertEqual(n.main(),2);self.assertEqual(n.main(),2)
        self.assertEqual(stat.S_IMODE(out.stat().st_mode),0o600);self.assertFalse(t.calls)
        self.safe(json.loads(out.read_text()))

if __name__=='__main__':unittest.main(verbosity=2)
