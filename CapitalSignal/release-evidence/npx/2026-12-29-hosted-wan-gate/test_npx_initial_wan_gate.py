import base64,json,os,subprocess,sys,time,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,os.environ.get('NPX_WAN_SCRIPTS',str(HERE.parent/'scripts')))
import npx_initial_wan_gate as g
ROOT=HERE.parents[1]
INDEX=Path(os.environ.get('NPX_WAN_INDEX',str(ROOT/'run42/code/CapitalSignal/validation/npx-initial-20261228/serving-index.json')))
ASSETS=Path(os.environ.get('NPX_WAN_ASSETS',str(ROOT/'run42/range-replay4')))
FIXTURE=Path(os.environ.get('NPX_WAN_FIXTURE',str(HERE.parent/'fixture')))
EVIDENCE=Path(os.environ.get('NPX_WAN_EVIDENCE',str(HERE.parent/'evidence')))
EVIDENCE.mkdir(exist_ok=True,parents=True)
VERSION='11111111-1111-1111-1111-111111111111'
COOKIE='CF_Authorization=synthetic-session'
TOKEN='synthetic-control'
class Fixture:
    def __init__(self,phase='candidate',mutate=None):
        self.phase=phase;self.mutate=mutate;self.calls=0
        self.p=subprocess.Popen(['node',str(HERE/'npx_initial_wan_gate_fixture.mjs'),str(FIXTURE)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,bufsize=1)
    def __enter__(self):return self
    def __exit__(self,*a):
        self.p.stdin.close(); self.p.wait(timeout=5);self.p.stdout.close()
    def get(self,url,headers,limit,timeout=8):
        self.calls+=1;t=time.monotonic()
        self.p.stdin.write(json.dumps(dict(url=url,headers=headers,phase=self.phase))+'\n');self.p.stdin.flush()
        d=json.loads(self.p.stdout.readline())
        if 'error' in d:raise g.GateError(d['error'])
        r=g.Response(d['status'],d['headers'],base64.b64decode(d['body']), (time.monotonic()-t)*1000)
        if self.mutate:r=self.mutate(url,headers,r)
        if len(r.data)>limit:raise g.GateError('fixture body exceeded bound')
        return r
def run(phase='candidate',mutate=None,cookie=COOKIE,version=VERSION):
    with Fixture(phase,mutate) as f:
        r=g.check(f,phase,INDEX,ASSETS,version,cookie,TOKEN)
        return r,f.calls
class TestWan(unittest.TestCase):
    def test_pins_and_scope(self):
        scope,assets=g.pins(INDEX,ASSETS)
        self.assertEqual((len(assets),sum(map(len,assets.values())),scope['source_rows']), (45,952047,205))
    def test_candidate_actual_local_worker(self):
        r,c=run();self.assertTrue(r['network_readback_complete'],r)
        self.assertEqual(r['checks'],{'anonymous_initial_denials':2,'authenticated_existing_dashboard':1,'static_exact':5,'static_denials':5,'pin_exact':1,'pin_denial':1,'range_exact':135,'asset_denials':45,'invalid_range_denials':135,'unknown_asset_denials':1})
        for x in ('canonical_admission','production_writes','cpu_quota_verified','independent_release_review_verified','rollback_action_performed'):self.assertFalse(r[x])
        (EVIDENCE/'local-candidate.json').write_text(json.dumps({'synthetic_local_fixture':True,'actual_current_main_worker_code':True,'not_wan_or_host_acceptance':True,'receipt':r},indent=2)+'\n')
    def test_incumbent_rollback_local_only(self):
        for phase in ('incumbent','rollback'):
            r,c=run(phase);self.assertTrue(r['network_readback_complete'],r);self.assertEqual(r['checks']['authenticated_candidate_absence'],2)
            self.assertFalse(r['rollback_action_performed'])
            (EVIDENCE/('local-'+phase+'.json')).write_text(json.dumps({'synthetic_local_fixture':True,'not_wan_or_host_acceptance':True,'receipt':r},indent=2)+'\n')
    def test_no_existing_session_stop_before_any_control_plane_or_positive_request(self):
        r,c=run(cookie='');self.assertFalse(r['network_readback_complete']);self.assertEqual(c,2)
    def test_drift_fails_closed(self):
        r,c=run(version='33333333-3333-3333-3333-333333333333');self.assertIn('version drift',r['blocked_reason']);self.assertFalse(r['network_readback_complete'])
    def test_denial_redirect_not_other_origin(self):
        def m(url,h,r):
            if url.endswith(g.SITE) and not h:r.headers['location']='https://example.invalid/';return r
            return r
        r,c=run(mutate=m);self.assertFalse(r['network_readback_complete']);self.assertEqual(c,1)
    def test_candidate_mime_drift(self):
        def m(url,h,r):
            if url.endswith('research.js') and h.get('Cookie'):r.headers['content-type']='text/html'
            return r
        r,c=run(mutate=m);self.assertIn('MIME mismatch',r['blocked_reason'])
    def test_candidate_range_digest_drift(self):
        def m(url,h,r):
            if url.endswith('npx-range-activism-investor.bin') and h.get('Cookie') and r.status==206:r.data=b'X'+r.data[1:]
            return r
        r,c=run(mutate=m);self.assertIn('range bytes mismatch',r['blocked_reason'])
    def test_candidate_range_missing(self):
        def m(url,h,r):
            if r.status==206:r.headers.pop('content-range',None)
            return r
        r,c=run(mutate=m);self.assertIn('range header mismatch',r['blocked_reason'])
    def test_candidate_leak_fails(self):
        def m(url,h,r):
            if not h.get('Cookie') and url.endswith('research.js'):r.status=200
            return r
        r,c=run(mutate=m);self.assertIn('authorization not denied',r['blocked_reason'])
    def test_active_route_not_rollback(self):
        with Fixture('candidate') as f:r=g.check(f,'rollback',INDEX,ASSETS,VERSION,COOKIE,TOKEN)
        self.assertIn('expected inactive candidate',r['blocked_reason'])
    def test_deployment_changed_midrun(self):
        seen=0
        def m(url,h,r):
            nonlocal seen
            if url.endswith('/deployments'):
                seen+=1
                if seen==2:
                    d=json.loads(r.data);d['result']['deployments'][0]['id']='44444444-4444-4444-4444-444444444444';r.data=json.dumps(d).encode()
            return r
        r,c=run('incumbent',m);self.assertIn('deployment changed',r['blocked_reason'])
if __name__=='__main__':unittest.main()
