#!/usr/bin/env python3
"""Read-only exact-witness WAN acceptance for the existing protected Worker.

Never provisions auth, follows redirects, deploys, or changes routing. Use only
an already authorized operator's existing session injected by that operator in
the execution environment (never from command line, Git, logs or a new token).
No positive gate is implied by anonymous 302 or control-plane version metadata.
"""
import argparse, datetime, hashlib, json, os, pathlib, re, ssl, time
import urllib.error, urllib.parse, urllib.request
from dataclasses import dataclass

HOST = 'https://dashboard.ainvestmentbank.ai'
ACCESS_HOST = 'aibank-ai.cloudflareaccess.com'
SITE = '/CapitalSignal/corpgov/'
API = '/api/npx/v1/asset/'
CF = 'https://api.cloudflare.com/client/v4/accounts/f074af3bef137b9fbf206d8558c4b1d0/workers/scripts/aibank-dashboard'
INDEX = '174d77d9dced5bb678b6e21375e8babae67131710c6e844994ca959d907a1827'
STATIC = {
    'research.html': (3930, 'cabe2f450759f8b8ea027a3cb9e57ecc412db2b69386c928506355e52c7d93e8', 'text/html'),
    'research.js': (19078, 'f272ab5bb403844e0aa03c728a9723aa8aac559374eb33aeedb2d3a140e2c005', 'application/javascript'),
    'research.css': (1332, 'd615e14d8ccd1114a9df7b137dafb7dc88ff16bd0add61793b1c9b0368fb6512', 'text/css'),
    'opposition.css': (1965, '3d03667e0794d756e9e1c8bc9bb098f7d05dba09b5945821b34809d2bcdcdcf3', 'text/css'),
    'range-client.mjs': (18061, 'b9a4f3d8d0d574de966e40ff9971a08485a43aff01a9177edc9dd1d1ff8bcac1', 'application/javascript'),
}
PIN_SHA = 'e8fc4966bece15b0a9ff5858dc8f6191bf25657964b7b2f211702859d42c1530'
PIN = ('export const RELEASE_PIN=Object.freeze('+json.dumps({'sha256':INDEX,'bytes':9208},separators=(',',':'))+');\n').encode()
VERSION = re.compile(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\Z')
ASSET = re.compile(r'(?:serving-index\.json|npx-[a-z0-9.-]+\.(?:json|bin))\Z')
HEX = re.compile(r'[0-9a-f]{64}\Z')
def require(x, msg):
    if not x: raise GateError(msg)
class GateError(Exception): pass
def sha(b): return hashlib.sha256(b).hexdigest()
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
@dataclass
class Response:
    status: int
    headers: dict
    data: bytes
    ms: float
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
class Transport:
    def __init__(self):
        # No proxy environment fallback and no redirect or cookie persistence.
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    def get(self, url, headers, limit, timeout=8):
        require(url.startswith(HOST+'/') or url.startswith(CF+'/'), 'unexpected fixed origin')
        require(not any('\r' in str(v) or '\n' in str(v) for v in headers.values()), 'invalid auth header')
        t=time.monotonic()
        try:
            try: r=self.opener.open(urllib.request.Request(url,method='GET',headers={'Accept-Encoding':'identity',**headers}),timeout=timeout)
            except urllib.error.HTTPError as e: r=e
            with r:
                # Redirect body never read. Never record Location, cookies or
                # response payload from an authorization failure.
                h={k.lower():v for k,v in r.headers.items()}
                data=b'' if 300<=r.status<400 else r.read(limit+1)
                require(len(data)<=limit,'bounded body exceeded')
                return Response(r.status,h,data,(time.monotonic()-t)*1000)
        except GateError: raise
        except Exception as e: raise GateError('transport '+type(e).__name__) from None
def pins(index_path, assets_dir):
    b=index_path.read_bytes()
    require(len(b)==9208 and sha(b)==INDEX and sha(PIN)==PIN_SHA,'immutable index pin mismatch')
    j=json.loads(b); scope=j['release_scope']
    require(scope['accession']=='0001903883-26-000002' and scope['source_rows']==205 and scope['canonical_rows_released']==0 and scope['calendar_accessions_known']==12306,'witness scope mismatch')
    entries=[{'name':'serving-index.json','bytes':len(b),'sha256':INDEX}]
    for route in j['routes']: entries+=route['assets']
    entries+=j['search']['assets'] if isinstance(j['search'],dict) and 'assets' in j['search'] else []
    require(len(entries)==45 and len({a['name'] for a in entries})==45 and sum(a['bytes'] for a in entries)==952047,'asset roster mismatch')
    out={}
    for a in entries:
        n,s,h=a['name'],a['bytes'],a['sha256']
        require(ASSET.fullmatch(n) and type(s)==int and 0<s<=300000 and HEX.fullmatch(h),'unsafe asset pin')
        raw=(assets_dir/n).read_bytes()
        require(len(raw)==s and sha(raw)==h,'retained asset mismatch '+n)
        out[n]=raw
    return scope,out
def deny(r, label):
    is_redirect = r.status==302 and urllib.parse.urlsplit(r.headers.get('location','')).scheme=='https' and urllib.parse.urlsplit(r.headers.get('location','')).hostname==ACCESS_HOST
    require(r.status in (401,403) or is_redirect,'authorization not denied '+label)
    require('content-range' not in r.headers,'denial returned byte range '+label)
    # Positive payload must not be present, even if status indicates denial.
    require(b'RELEASE_PIN=Object.freeze' not in r.data and b'0001903883-26-000002' not in r.data and b'npx-range-activism' not in r.data,'denied response disclosed candidate '+label)
def protected(r, mime, label):
    h=r.headers
    require(h.get('content-type','').split(';')[0].lower()==mime,'MIME mismatch '+label)
    cache=h.get('cache-control','').lower()
    require('private' in cache and 'no-store' in cache and h.get('x-content-type-options','').lower()=='nosniff','cache/security mismatch '+label)
    require('access-control-allow-origin' not in h and h.get('content-encoding','identity').lower()=='identity','unexpected CORS/encoding '+label)
def cf_current(t,token,expected):
    require(bool(token) and VERSION.fullmatch(expected),'existing control-plane read and exact expected version required')
    def get(path):
        r=t.get(CF+path,{'Authorization':'Bearer '+token,'Accept':'application/json'},2000000)
        require(r.status==200,'control-plane read HTTP '+str(r.status))
        try: d=json.loads(r.data)
        except Exception: raise GateError('invalid control-plane response') from None
        require(d.get('success') is True and 'result' in d,'control-plane result unavailable')
        return d['result']
    ds=get('/deployments')['deployments']; require(bool(ds),'no deployment')
    v=ds[0]['versions']; require(len(v)==1 and v[0]['version_id']==expected and v[0]['percentage']==100,'incumbent version drift or split')
    require(VERSION.fullmatch(ds[0]['id']),'invalid deployment id')
    exact=get('/versions/'+expected)
    require(exact.get('id')==expected,'retained version readback mismatch')
    sub=get('/subdomain')
    require(sub.get('enabled') is False and sub.get('previews_enabled') is False,'existing preview configuration changed')
    return {'deployment_id':ds[0]['id'],'version_id':expected,'percentage':100,'retained_version_exact':True,'workers_dev_enabled':False,'preview_urls_enabled':False}
def auth_headers(cookie): 
    require(isinstance(cookie,str) and len(cookie)<=8192 and cookie.startswith('CF_Authorization=') and ';' not in cookie and re.fullmatch(r'CF_Authorization=[A-Za-z0-9_.~%-]+',cookie),'existing approved Access cookie unavailable or invalid format')
    return {'Cookie':cookie}
def check(t,phase,index,assets,expect_version,cookie,cf_token):
    require(phase in ('incumbent','candidate','rollback'),'invalid phase')
    scope, raws=pins(index,assets)
    start=time.monotonic(); receipt={'started_utc':now(),'phase':phase,'host':HOST,'scope_accession':scope['accession'],'rows_in_witness':205,'known_calendar_accessions':12306,'index_sha256':INDEX,'network_readback_complete':False,'production_writes':False,'canonical_admission':False,'cpu_quota_verified':False,'independent_release_review_verified':False,'rollback_action_performed':False,'checks':{}}
    counts=receipt['checks']; delays=[]
    def get(path,headers={},limit=350000):
        require(time.monotonic()-start<180,'WAN total deadline exceeded')
        r=t.get(HOST+path,headers,limit)
        delays.append(r.ms);return r
    try:
        # Prove real anonymous denial first. Do not attempt candidate access
        # with fabricated or unapproved signed identities.
        deny(get(SITE,limit=200000),'anonymous governance')
        deny(get(API+'serving-index.json',{'Range':'bytes=0-0'},200000),'anonymous index')
        counts['anonymous_initial_denials']=2
        h=auth_headers(cookie)
        receipt['control_plane_before']=cf_current(t,cf_token,expect_version)
        existing=get('/',h,350000)
        require(existing.status==200,'authenticated dashboard HTTP '+str(existing.status))
        require(existing.headers.get('content-type','').split(';')[0]=='text/html','authenticated dashboard MIME')
        require(b'Capital Signal' in existing.data,'authenticated incumbent unexpected page')
        receipt['authenticated_dashboard_sha256']=sha(existing.data)
        counts['authenticated_existing_dashboard']=1
        if phase in ('incumbent','rollback'):
            for path in (SITE,API+'serving-index.json'):
                headers={**h,**({'Range':'bytes=0-0'} if path.startswith(API) else {})}
                r=get(path,headers,200000);require(r.status==404,'expected inactive candidate route '+path)
            counts['authenticated_candidate_absence']=2
        else:
            for n,(size,digest,mime) in STATIC.items():
                path=SITE+('' if n=='research.html' else n)
                r=get(path,h,size+4096);require(r.status==200 and len(r.data)==size and sha(r.data)==digest,'static body mismatch '+n)
                protected(r,mime,n);counts['static_exact']=counts.get('static_exact',0)+1
                deny(get(path,limit=200000),'anonymous '+n);counts['static_denials']=counts.get('static_denials',0)+1
            r=get(SITE+'range-release-pin.mjs',h,4096)
            require(r.status==200 and r.data==PIN,'release pin mismatch');protected(r,'application/javascript','release pin')
            deny(get(SITE+'range-release-pin.mjs',limit=200000),'anonymous release pin')
            counts['pin_exact']=1;counts['pin_denial']=1
            for n,raw in sorted(raws.items()):
                path=API+n
                for a,b in ((0,len(raw)-1),(0,0),(len(raw)-1,len(raw)-1)):
                    r=get(path,{**h,'Range':f'bytes={a}-{b}'},len(raw)+4096)
                    require(r.status==206 and r.data==raw[a:b+1],'range bytes mismatch '+n)
                    require(r.headers.get('content-range')==f'bytes {a}-{b}/{len(raw)}' and r.headers.get('content-length')==str(b-a+1) and r.headers.get('accept-ranges')=='bytes','range header mismatch '+n)
                    protected(r,'application/octet-stream',n)
                    counts['range_exact']=counts.get('range_exact',0)+1
                deny(get(path,{'Range':'bytes=0-0'},200000),'anonymous '+n)
                counts['asset_denials']=counts.get('asset_denials',0)+1
                for bad in ('','bytes=0-',f'bytes={len(raw)}-{len(raw)}'):
                    q={**h,**({'Range':bad} if bad else {})}
                    r=get(path,q,16384);require(r.status==416,'invalid range not denied '+n);counts['invalid_range_denials']=counts.get('invalid_range_denials',0)+1
            require(get(API+'not-an-approved-asset.bin',{**h,'Range':'bytes=0-0'},16384).status==404,'unknown asset exposed')
            counts['unknown_asset_denials']=1
        receipt['control_plane_after']=cf_current(t,cf_token,expect_version)
        require(receipt['control_plane_before']==receipt['control_plane_after'],'deployment changed during test')
        receipt['network_readback_complete']=True
    except GateError as e:
        receipt['blocked_reason']=str(e)
    except (KeyError,TypeError,ValueError,OSError) as e:
        receipt['blocked_reason']='invalid or unavailable proof: '+type(e).__name__
    finally:
        receipt['finished_utc']=now();receipt['requests_observed']=len(delays)
        if delays:
            receipt['wall_ms']={'p95':round(sorted(delays)[max(0,(95*len(delays)+99)//100-1)],3),'max':round(max(delays),3)}
    return receipt
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--phase',choices=('incumbent','candidate','rollback'),required=True);p.add_argument('--index',type=pathlib.Path,required=True);p.add_argument('--assets',type=pathlib.Path,required=True);p.add_argument('--expect-version',required=True);p.add_argument('--out',type=pathlib.Path,required=True)
    a=p.parse_args()
    try:
        r=check(Transport(),a.phase,a.index,a.assets,a.expect_version,os.environ.get('NPX_EXISTING_ACCESS_COOKIE',''),os.environ.get('CLOUDFLARE_API_TOKEN',''))
    except GateError as e:
        r={'network_readback_complete':False,'blocked_reason':str(e),'production_writes':False,'canonical_admission':False}
    except (KeyError,TypeError,ValueError,OSError) as e:
        r={'network_readback_complete':False,'blocked_reason':'invalid or unavailable proof: '+type(e).__name__,'production_writes':False,'canonical_admission':False}
    a.out.write_text(json.dumps(r,indent=2)+'\n')
    return 0 if r['network_readback_complete'] else 2
if __name__=='__main__': raise SystemExit(main())
