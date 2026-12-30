import base64,json,sys,subprocess,time,unittest,os
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,os.environ.get("NPX_WAN_SCRIPTS",str(HERE)))
import npx_zero_traffic_stage_gate as s
import npx_initial_wan_gate as g
import instrument_stage_response as i
FIXTURE=Path(os.environ.get("NPX_WAN_FIXTURE",str(HERE/"fixture")))
IDX=Path(os.environ['NPX_WAN_INDEX']); ASSETS=Path(os.environ['NPX_WAN_ASSETS'])
A='11111111-1111-1111-1111-111111111111';B='33333333-3333-3333-3333-333333333333'
HTML_SHA=g.sha(subprocess.check_output(['node','--input-type=module','-e','import h from "file://'+str(FIXTURE/'dashboard-template.mjs')+'";process.stdout.write(h)']))
COOKIE='CF_Authorization=synthetic-session';NONADMIN='CF_Authorization=synthetic-non-admin';TOKEN='synthetic-control'
class Fixture:
 def __init__(self,phase,mode,mutate):
  self.phase=phase;self.mode=mode;self.mutate=mutate;self.calls=[]
  self.p=subprocess.Popen(['node',str(HERE/'stage-fixture.mjs'),str(FIXTURE)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,bufsize=1)
 def __enter__(self):return self
 def __exit__(self,*a):self.p.stdin.close();self.p.wait(timeout=5);self.p.stdout.close()
 def get(self,url,headers,limit,timeout=8):
  self.calls.append((url,dict(headers)));t=time.monotonic()
  self.p.stdin.write(json.dumps(dict(url=url,headers=headers,phase=self.phase,mode=self.mode))+'\n');self.p.stdin.flush()
  d=json.loads(self.p.stdout.readline())
  if 'error' in d:raise g.GateError(d['error'])
  r=g.Response(d['status'],d['headers'],base64.b64decode(d['body']),(time.monotonic()-t)*1000)
  if self.mutate:r=self.mutate(url,headers,r)
  g.require(len(r.data)<=limit,'fixture body limit')
  return r
def run(phase='stage',mode='',mutate=None,cookie=COOKIE,nonadmin=NONADMIN,ver=B,rootsha=HTML_SHA):
 with Fixture(phase,mode,mutate) as f:
  r=s.check(f,phase,IDX,ASSETS,A,ver,cookie,TOKEN,rootsha,nonadmin)
  return r,f.calls
class TestStage(unittest.TestCase):
 def test_adapter_exact(self):
  src=(FIXTURE/'worker-uninstrumented.mjs').read_text()
  out=i.instrument(src)
  self.assertEqual(out.replace(i.NEW,i.OLD,1),src)
  self.assertEqual(out,(FIXTURE/'worker.mjs').read_text())
  with self.assertRaises(ValueError):i.instrument(out)
 def test_stage_real_local_worker(self):
  r,c=run();self.assertTrue(r['network_readback_complete'],r)
  self.assertEqual(r['checks'],{'initial_anonymous_denials':2,'authorized_default_dashboard':2,'default_inactive_routes_before':2,'existing_nonadmin_denials':2,'static_exact':5,'static_denials':5,'pin_exact':1,'pin_denial':1,'range_exact':135,'asset_denials':45,'invalid_range_denials':135,'unknown_asset_denials':1,'default_inactive_routes_after':2})
  self.assertTrue(r['existing_nonadmin_tested'])
  for url,h in c:
   if url.startswith(g.CF):self.assertNotIn(s.OVERRIDE,h);self.assertNotIn('Cookie',h)
   else:self.assertNotIn('Authorization',h)
  self.assertFalse(r['canonical_admission']);self.assertFalse(r['independent_host_acceptance']);self.assertFalse(r['production_writes'])
  (HERE/'stage-local-receipt.json').write_text(json.dumps({'synthetic_local_only':True,'receipt':r},indent=2)+'\n')
 def test_stage_without_role_fixture_labeled(self):
  r,c=run(nonadmin='');self.assertTrue(r['network_readback_complete'],r);self.assertFalse(r['existing_nonadmin_tested'])
 def test_rollback_read_only(self):
  r,c=run('rollback');self.assertTrue(r['network_readback_complete'],r);self.assertEqual(r['checks']['removed_override_inactive_routes'],2);self.assertFalse(r['rollback_action_performed'])
  (HERE/'rollback-local-receipt.json').write_text(json.dumps({'synthetic_local_only':True,'receipt':r},indent=2)+'\n')
 def test_no_session_stops_before_control_plane(self):
  r,c=run(cookie='');self.assertFalse(r['network_readback_complete']);self.assertEqual(len(c),2)
 def test_no_normal_traffic_candidate(self):
  r,c=run(mode='split');self.assertIn('roster/percentages',r['blocked_reason']);self.assertFalse(r['network_readback_complete'])
 def test_ignored_override(self):
  r,c=run(mode='ignored');self.assertIn('authorization not denied',r['blocked_reason'])
  r,c=run(mode='ignored',nonadmin='');self.assertIn('static exact bytes mismatch',r['blocked_reason'])
 def test_missing_version_metadata(self):
  r,c=run(mode='missing-meta');self.assertIn('static exact bytes mismatch',r['blocked_reason'])
 def test_wrong_version_metadata(self):
  r,c=run(mode='wrong-meta');self.assertIn('actual responding stage version',r['blocked_reason'])
 def test_wrong_role_same_session(self):
  r,c=run(nonadmin=COOKIE);self.assertIn('must be distinct',r['blocked_reason'])
 def test_denial_version_leak(self):
  def m(url,h,r):
   if not h.get('Cookie') and h.get(s.OVERRIDE):r.headers[s.ID_HEADER]=B
   return r
  r,c=run(mutate=m);self.assertIn('marker leaked',r['blocked_reason'])
 def test_version_drift(self):
  seen=0
  def m(url,h,r):
   nonlocal seen
   if url.endswith('/deployments'):
    seen+=1
    if seen==2:
     d=json.loads(r.data);d['result']['deployments'][0]['id']='44444444-4444-4444-4444-444444444444';r.data=json.dumps(d).encode()
   return r
  r,c=run(mutate=m);self.assertIn('deployment changed',r['blocked_reason'])
 def test_range_corruption(self):
  def m(url,h,r):
   if r.status==206 and url.endswith('serving-index.json'):r.data=b'x'+r.data[1:]
   return r
  r,c=run(mutate=m);self.assertIn('range bytes mismatch',r['blocked_reason'])
 def test_unknown_mime(self):
  def m(url,h,r):
   if r.status==200 and url.endswith('research.js'):r.headers['content-type']='text/html'
   return r
  r,c=run(mutate=m);self.assertIn('MIME mismatch',r['blocked_reason'])
 def test_preview_setting_change(self):
  def m(url,h,r):
   if url.endswith('/subdomain'):r.data=b'{"success":true,"result":{"enabled":false,"previews_enabled":true}}'
   return r
  r,c=run(mutate=m);self.assertIn('preview settings',r['blocked_reason'])
 def test_wrong_root_digest(self):
  r,c=run(rootsha='0'*64);self.assertIn('incumbent HTML digest mismatch',r['blocked_reason'])
 def test_no_distinct_version(self):
  r,c=run(ver=A);self.assertIn('distinct exact version',r['blocked_reason']);self.assertEqual(len(c),0)
if __name__=='__main__':unittest.main()
