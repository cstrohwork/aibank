"""Actual Chromium with synthetic fixed-origin adapter; no real WAN or credentials."""
import asyncio, json, os, pathlib, shutil, sys, unittest
from types import SimpleNamespace
import host_browser_gate as h
import npx_initial_wan_gate as g
ROOT=pathlib.Path(__file__).resolve().parent
CID="33333333-3333-3333-3333-333333333333"
OLD="44444444-4444-4444-4444-444444444444"
COOKIE="CF_Authorization=synthetic.fixture.only"
RAW=g.pins(ROOT/'assets/serving-index.json',ROOT/'assets')[1]
STATIC={g.SITE+('' if n=='research.html' else n):(ROOT/'static'/n).read_bytes() for n in g.STATIC}
STATIC[g.SITE+'range-release-pin.mjs']=g.PIN
for path,b in STATIC.items():
    s,d,m=h.STATIC_URLS[path];assert len(b)==s and g.sha(b)==d
class Transport:
    def __init__(self,mutation=None):self.n=0;self.mutation=mutation
    def get(self,url,headers,limit):
        assert url.startswith(g.HOST+'/') and headers['Cookie']==COOKIE and headers[h.OVERRIDE]=='aibank-dashboard="'+CID+'"'
        assert set(headers)<= {'Cookie',h.OVERRIDE,'Range'}
        self.n+=1;path=url[len(g.HOST):]
        out={'cache-control':'private, no-store','referrer-policy':'no-referrer','x-content-type-options':'nosniff',h.ID_HEADER:CID}
        if path in STATIC:
            b=STATIC[path];out.update({'content-type':h.STATIC_URLS[path][2],'content-security-policy':h.STATIC_CSP,'x-frame-options':'DENY','cross-origin-resource-policy':'same-origin'});status=200
        else:
            b=RAW[path[len(g.API):]];a,z=map(int,headers['Range'][6:].split('-'));out.update({'content-type':'application/octet-stream','content-security-policy':"default-src 'none'",'content-range':f'bytes {a}-{z}/{len(b)}','content-length':str(z-a+1),'accept-ranges':'bytes'});b=b[a:z+1];status=206
        # Deliberately hostile response headers must never reach Chromium.
        out['set-cookie']='Synthetic=never-forward';out['x-private-diagnostic']='never-forward'
        if self.mutation=='redirect':status=302;out['location']='https://example.invalid/'
        if self.mutation=='marker':out[h.ID_HEADER]=OLD
        if self.mutation=='digest':b=b[:-1]+bytes([b[-1]^1])
        if self.mutation=='csp':out['content-security-policy']="default-src *"
        if self.mutation=='range':out['content-range']='bytes 0-0/1'
        if self.mutation=='mime':out['content-type']='text/plain'
        return g.Response(status,out,b,1.25)
class Route:
    def __init__(self,url,method='GET',range=None):
        self.request=SimpleNamespace(url=url,method=method,headers={'range':range} if range else {})
        self.aborted=False;self.fulfilled=None
    async def abort(self):self.aborted=True
    async def fulfill(self,**kwargs):self.fulfilled=kwargs
class Tests(unittest.IsolatedAsyncioTestCase):
    async def test_blocked_never_calls_transport(self):
        t=Transport();r=h.ExactRelay(t,RAW,CID,COOKIE)
        urls=['https://example.invalid'+g.SITE,'https://dashboard.ainvestmentbank.ai.evil.invalid'+g.SITE,'https://dashboard.ainvestmentbank.ai@evil.invalid'+g.SITE,g.HOST+g.SITE+'?q=1',g.HOST+'/unknown','http://dashboard.ainvestmentbank.ai'+g.SITE,g.HOST+g.API+'unknown.bin']
        for url in urls:
            req=Route(url);await r(req);self.assertTrue(req.aborted)
        for range in ['bytes=0-','bytes=-1','bytes=0-99999999','bytes=0-0,1-1',None]:
            req=Route(g.HOST+g.API+'serving-index.json',range=range);await r(req);self.assertTrue(req.aborted)
        req=Route(g.HOST+g.SITE,method='POST');await r(req);self.assertTrue(req.aborted)
        self.assertEqual(t.n,0)
    async def test_exact_static_filters_secret_headers(self):
        t=Transport();r=h.ExactRelay(t,RAW,CID,COOKIE);req=Route(g.HOST+g.SITE)
        await r(req);self.assertFalse(req.aborted);self.assertEqual(req.fulfilled['body'],STATIC[g.SITE])
        self.assertNotIn('set-cookie',req.fulfilled['headers']);self.assertNotIn('x-private-diagnostic',req.fulfilled['headers'])
        self.assertEqual(req.fulfilled['headers']['content-security-policy'],h.STATIC_CSP)
    async def test_reject_mutations(self):
        for mutation in ['redirect','marker','digest','csp','range','mime']:
            t=Transport(mutation);r=h.ExactRelay(t,RAW,CID,COOKIE);req=Route(g.HOST+g.API+'serving-index.json',range='bytes=1-2')
            await r(req); self.assertTrue(req.aborted,mutation);self.assertIsNone(req.fulfilled);self.assertTrue(r.failure);self.assertEqual(t.n,1)
    async def test_budget(self):
        t=Transport();r=h.ExactRelay(t,RAW,CID,COOKIE);r.request_count=h.MAX_REQUESTS
        req=Route(g.HOST+g.SITE);await r(req);self.assertTrue(req.aborted);self.assertEqual(t.n,0)
    async def test_stage_receipt_rejects_partial(self):
        for bad in [{},{'phase':'stage','network_readback_complete':True,'existing_nonadmin_tested':False,'index_sha256':g.INDEX}]:
            with self.assertRaises(g.GateError):h.verify_stage_receipt(bad,OLD,CID,g.INDEX)
    async def test_real_chromium_exact_sql(self):
        r=await h.run(Transport(),RAW,pathlib.Path(os.environ['NPX_TEST_READER']),os.environ.get('NPX_TEST_CHROME') or shutil.which('google-chrome') or shutil.which('chromium'),CID,COOKIE)
        self.assertEqual(r['browser']['sql_cells_compared'],15170);self.assertEqual(r['browser']['additional_sql_cells'],148)
        self.assertFalse(r['relay']['failed']);self.assertFalse(r['candidate_cpu_verified'])
        r['source']='synthetic_fixed_origin_transport_real_local_chromium';r['hosted_browser_through_fixed_get_adapter']=False
        r['relay']['simulated_get_p95_ms']=r['relay'].pop('p95_wan_get_ms')
        (ROOT/'synthetic-receipt.json').write_text(json.dumps(r,indent=2)+'\n')
        print('NPX_HOST_BROWSER_SYNTHETIC_RECEIPT '+json.dumps(r),flush=True)
if __name__=='__main__':unittest.main(verbosity=2)
