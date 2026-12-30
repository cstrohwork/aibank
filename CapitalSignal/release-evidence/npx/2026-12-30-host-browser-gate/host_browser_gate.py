#!/usr/bin/env python3
"""Private operator-only hosted browser/SQLite gate for the EXISTING A100/B0 stage.
Never run with actual credentials in public CI. No provider or data-plane write.
The browser is fulfilled only by a fixed-origin, no-redirect GET transport;
credentials never enter browser headers, storage, downloads, logs or receipts.
This is hosted HTTP/WAN through a browser route adapter, not direct browser TLS,
and never proves provider CPU, quota, rollback, release authority or admission.
"""
import argparse, asyncio, contextlib, datetime, io, json, os, re, time
from pathlib import Path
from urllib.parse import urlsplit
import npx_initial_wan_gate as g
from npx_zero_traffic_stage_gate import roster, OVERRIDE, ID_HEADER
import browser

MAX_REQUESTS=100
DEADLINE_SECONDS=110
STATIC_CSP="default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
RANGE=re.compile(r'bytes=(0|[1-9][0-9]*)-(0|[1-9][0-9]*)\Z')
STATIC_URLS={g.SITE+('' if n=='research.html' else n):v for n,v in g.STATIC.items()}
STATIC_URLS[g.SITE+'range-release-pin.mjs']=(len(g.PIN),g.PIN_SHA,'application/javascript')

class ExactRelay:
    def __init__(self,t,raws,candidate,existing_cookie):
        g.require(g.VERSION.fullmatch(candidate),'exact candidate version required')
        self.t=t;self.raws=raws;self.candidate=candidate
        self.auth=g.auth_headers(existing_cookie)
        self.start=time.monotonic();self.request_count=0;self.events=[];self.blocked=0;self.failure=False
    def request_spec(self,url,method,range_header):
        u=urlsplit(url)
        g.require(method=='GET' and u.scheme=='https' and u.netloc=='dashboard.ainvestmentbank.ai' and not u.query and not u.fragment,'unapproved browser URL or method')
        if u.path in STATIC_URLS:
            g.require(not range_header,'unexpected static range');s,h,m=STATIC_URLS[u.path]
            return u.path,s,h,m,None,None
        g.require(u.path.startswith(g.API) and u.path[len(g.API):] in self.raws,'unapproved browser path')
        n=u.path[len(g.API):];b=self.raws[n];match=RANGE.fullmatch(range_header or '')
        g.require(match is not None,'exact byte range required')
        a,z=map(int,match.groups());g.require(0<=a<=z<len(b),'invalid exact byte range')
        return u.path,z-a+1,g.sha(b[a:z+1]),'application/octet-stream',a,z
    async def __call__(self,route):
        # No route.continue_ or route.fetch: even malicious redirects and off-origin
        # requests never enter a network context carrying the existing cookie.
        try:
            request=route.request
            path,s,h,m,a,z=self.request_spec(request.url,request.method,request.headers.get('range'))
        except (ValueError,TypeError,g.GateError):
            self.blocked+=1;await route.abort();return
        try:
            g.require(self.request_count<MAX_REQUESTS and time.monotonic()-self.start<DEADLINE_SECONDS,'browser budget exhausted')
            self.request_count+=1
            hdr={**self.auth,OVERRIDE:'aibank-dashboard="'+self.candidate+'"'}
            if a is not None:hdr['Range']=f'bytes={a}-{z}'
            response=await asyncio.to_thread(self.t.get,g.HOST+path,hdr,s+4096)
            g.require(response.status==(200 if a is None else 206),'exact stage browser response status failed')
            g.require(response.headers.get(ID_HEADER)==self.candidate,'stage version mismatch')
            g.protected(response,m,'browser allowed path')
            g.require(response.headers.get('content-security-policy')==(STATIC_CSP if a is None else "default-src 'none'") and response.headers.get('referrer-policy')=='no-referrer','stage browser security policy mismatch')
            if a is None:g.require(response.headers.get('x-frame-options')=='DENY' and response.headers.get('cross-origin-resource-policy')=='same-origin','stage static isolation mismatch')
            g.require(len(response.data)==s and g.sha(response.data)==h,'stage response digest mismatch')
            if a is not None:
                total=len(self.raws[path[len(g.API):]])
                g.require(response.headers.get('content-range')==f'bytes {a}-{z}/{total}' and response.headers.get('content-length')==str(s) and response.headers.get('accept-ranges')=='bytes','stage browser range mismatch')
            # Do not forward cookies, Location, diagnostic headers or other provider
            # metadata into the browser. Preserve browser-enforced CSP and guards.
            safe={k:v for k,v in response.headers.items() if k in {'content-type','content-length','content-range','accept-ranges','cache-control','content-security-policy','x-content-type-options','referrer-policy','x-frame-options','permissions-policy','cross-origin-resource-policy',ID_HEADER}}
            self.events.append({'status':response.status,'bytes':s,'wall_ms':round(response.ms,3)})
            await route.fulfill(status=response.status,headers=safe,body=response.data)
        except Exception:
            self.failure=True
            await route.abort()
    def counts(self):
        times=sorted(e['wall_ms'] for e in self.events)
        return {'requests':self.request_count,'exact_responses':len(self.events),'range_206':sum(e['status']==206 for e in self.events),'bytes':sum(e['bytes'] for e in self.events),'p95_wan_get_ms':times[(95*len(times)+99)//100-1] if times else None,'blocked_browser_requests':self.blocked,'failed':self.failure}

def verify_stage_receipt(r,incumbent,candidate,index):
    g.require(r.get('phase')=='stage' and r.get('network_readback_complete') is True and r.get('existing_nonadmin_tested') is True and r.get('index_sha256')==index and r.get('scope_accession')=='0001903883-26-000002','actual complete stage receipt with distinct existing nonadmin required')
    # A different cookie string or a generic Access redirect is not evidence of
    # a valid distinct signed principal and actual Worker role denial.
    g.require(type(r.get('role_gate_schema')) is int and r['role_gate_schema']==1
              and r.get('role_bound_readback_complete') is True
              and r.get('provider_roster_readback_complete') is True
              and r.get('asset_count')==45 and r.get('rows_in_witness')==205
              and isinstance(r.get('incumbent_html_sha256'),str)
              and bool(g.HEX.fullmatch(r['incumbent_html_sha256'])),
              'strict role-bound private stage receipt required')
    proof=r.get('role_proof',{})
    required={'actual_cloudflare_same_host_identity_pair','distinct_user_uuid_and_email',
              'admin_role_matches_operator_pin','nonadmin_role_differs_from_operator_pin',
              'exact_admin_incumbent_200_and_nonadmin_worker_403','default_npx_inactive',
              'exact_stage_admin_page_range_and_nonadmin_worker_403',
              'actual_identity_pair_unchanged_after','exact_worker_role_denials_rechecked'}
    g.require(isinstance(proof,dict) and set(proof)==required and
              all(proof[k] is True for k in required), 'strict distinct Access identity evidence missing')
    try:
        start=datetime.datetime.fromisoformat(r['started_utc'])
        finish=datetime.datetime.fromisoformat(r['finished_utc'])
        now=datetime.datetime.now(datetime.timezone.utc)
        valid=0 <= (finish-start).total_seconds() <= 270 and 0 <= (now-finish).total_seconds() <= 900
    except (ValueError,KeyError,TypeError):
        valid=False
    g.require(valid,'strict stage receipt stale or invalid')
    c=r.get('checks',{})
    for key,n in {'initial_anonymous_denials':2,'existing_nonadmin_denials':2,'static_exact':5,'static_denials':5,'pin_exact':1,'pin_denial':1,'range_exact':135,'asset_denials':45,'invalid_range_denials':135,'unknown_asset_denials':1,'authorized_default_dashboard':2,'default_inactive_routes_before':2,'default_inactive_routes_after':2}.items():
        g.require(type(c.get(key)) is int and c[key]==n,'stage receipt coverage incomplete')
    a=r.get('control_plane_before');b=r.get('control_plane_after')
    g.require(a==b and isinstance(a,dict) and a.get('version_percentages')=={incumbent:100,candidate:0}
              and a.get('exact_versions_verified') is True and a.get('workers_dev_enabled') is False
              and a.get('preview_urls_enabled') is False and isinstance(a.get('deployment_id'),str)
              and bool(g.VERSION.fullmatch(a['deployment_id'])),
              'stage receipt roster mismatch')
    return a

async def run(t,raws,reader,chrome,candidate,cookie):
    relay=ExactRelay(t,raws,candidate,cookie)
    # Do not send private-host telemetry or exception payloads to stdout.
    with contextlib.redirect_stdout(io.StringIO()):
        result=await asyncio.wait_for(browser.main(g.HOST,reader,chrome,None,route_handler=relay,expected_version=candidate),DEADLINE_SECONDS)
    g.require(not relay.failure and relay.counts()['requests']==relay.counts()['exact_responses'],'incomplete exact hosted reads')
    g.require(result['page_rows_exact']==205 and result['full_export_rows_exact']==205 and result['sql_cells_compared']==15170 and result['additional_query_rows']==5 and result['additional_sql_cells']==148,'exact query acceptance missing')
    return {'browser':result,'relay':relay.counts(),'hosted_browser_through_fixed_get_adapter':True,'direct_browser_tls':False,'independent_release_approval':False,'candidate_cpu_verified':False,'account_quota_verified':False,'actual_rollback_verified':False,'production_write':False,'canonical_admission':False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--private-operator-run',action='store_true',required=True)
    p.add_argument('--index',type=Path,required=True);p.add_argument('--assets',type=Path,required=True)
    p.add_argument('--reader',type=Path,required=True);p.add_argument('--chrome',required=True)
    p.add_argument('--stage-receipt',type=Path,required=True);p.add_argument('--incumbent',required=True);p.add_argument('--candidate',required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    # Refuse CI before reading credentials. Pop BOTH signed sessions and all
    # role/control pins before the Chromium subprocess; only the approved admin
    # cookie is passed in-process to the fixed same-host GET adapter.
    if os.environ.get('GITHUB_ACTIONS') or os.environ.get('CI'):
        return 2
    cookie=os.environ.pop('NPX_EXISTING_ACCESS_COOKIE','')
    nonadmin=os.environ.pop('NPX_EXISTING_NONADMIN_ACCESS_COOKIE','')
    role_pin=os.environ.pop('NPX_EXISTING_ADMIN_EMAIL_SHA256','')
    token=os.environ.pop('CLOUDFLARE_API_TOKEN','')
    try:
        import private_role_bound_stage as roles
        _,raws=g.pins(a.index,a.assets)
        stage_bytes=a.stage_receipt.read_bytes()
        stage=json.loads(stage_bytes)
        expected=verify_stage_receipt(stage,a.incumbent,a.candidate,g.INDEX)
        roles.preconditions('stage',a.incumbent,a.candidate,stage['incumbent_html_sha256'],
                            cookie,nonadmin,token,role_pin,env=os.environ)
        t=g.Transport()
        identity_pair=roles.pair(t,cookie,nonadmin,role_pin)
        roles.incumbent_root(t,cookie,nonadmin,stage['incumbent_html_sha256'])
        before=roster(t,token,a.incumbent,a.candidate,'stage')
        g.require(before==expected,'stage roster changed since WAN receipt')
        roles.stage_roles(t,cookie,nonadmin,a.candidate,raws['serving-index.json'])
        receipt=asyncio.run(run(t,raws,a.reader,a.chrome,a.candidate,cookie))
        g.require(roles.pair(t,cookie,nonadmin,role_pin)==identity_pair,'two actual Access principals changed during browser gate')
        roles.incumbent_root(t,cookie,nonadmin,stage['incumbent_html_sha256'])
        roles.stage_roles(t,cookie,nonadmin,a.candidate,raws['serving-index.json'])
        g.require(roster(t,token,a.incumbent,a.candidate,'stage')==before,'stage roster changed during browser gate')
        receipt.update({'source':'actual-existing-protected-host-private-operator','index_sha256':g.INDEX,'started_from_stage_receipt_sha256':g.sha(stage_bytes),'roster_before_after_exact':True,'strict_distinct_access_principals_rechecked':True,'exact_nonadmin_worker_denials_rechecked':True})
        fd=os.open(a.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as f:json.dump(receipt,f,indent=2);f.write('\n')
    except Exception:
        # Never disclose private authorization results or transport details.
        return 2
    return 0
if __name__=='__main__':raise SystemExit(main())
