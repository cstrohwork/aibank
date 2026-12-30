#!/usr/bin/env python3
"""GET-only validator for an EXISTING, independently authorized 100/0 Worker stage.

No upload, deployment, route, preview, binding, policy or credential creation.
Never sends the version selector or session to the control plane. A stage that
does not already exist fails closed. A candidate version must present its actual
Cloudflare version-metadata ID only after authenticated successful asset reads.
"""
import argparse, json, os, pathlib, time
import npx_initial_wan_gate as g

OVERRIDE='Cloudflare-Workers-Version-Overrides'
ID_HEADER='x-npx-worker-version'
def roster(t,token,incumbent,candidate,phase):
    g.require(phase in ('stage','rollback'),'unsupported phase')
    g.require(g.VERSION.fullmatch(incumbent) and g.VERSION.fullmatch(candidate) and incumbent!=candidate and bool(token),'two distinct version pins and existing control-plane read required')
    def get(path):
        r=t.get(g.CF+path,{'Authorization':'Bearer '+token,'Accept':'application/json'},2_000_000)
        g.require(r.status==200,'provider GET HTTP '+str(r.status))
        d=json.loads(r.data)
        g.require(d.get('success') is True,'provider result unavailable')
        return d['result']
    d=get('/deployments')['deployments'][0]
    expected={incumbent:100,candidate:0} if phase=='stage' else {incumbent:100}
    g.require(all(type(v['percentage']) is int and g.VERSION.fullmatch(v['version_id']) for v in d['versions']),'invalid provider deployment version/percentage')
    observed={v['version_id']:v['percentage'] for v in d['versions']}
    g.require(len(d['versions'])==len(expected) and observed==expected,'exact deployment roster/percentages not observed')
    g.require(g.VERSION.fullmatch(d['id']),'invalid deployment ID')
    for ver in (incumbent,candidate):
        g.require(get('/versions/'+ver).get('id')==ver,'exact retained version unavailable')
    s=get('/subdomain')
    g.require(s.get('enabled') is False and s.get('previews_enabled') is False,'existing preview settings not disabled')
    return {'deployment_id':d['id'],'version_percentages':observed,'exact_versions_verified':True,'workers_dev_enabled':False,'preview_urls_enabled':False}

def check(t,phase,index,assets,incumbent,candidate,admin_cookie,control_token,incumbent_html_sha256,wrong_role_cookie=''):
    start=time.monotonic(); calls=0; delays=[]
    receipt={'phase':phase,'started_utc':g.now(),'existing_host':g.HOST,'production_writes':False,'canonical_admission':False,'independent_host_acceptance':False,'rollback_action_performed':False,'cpu_quota_verified':False,'network_readback_complete':False,'checks':{}}
    c=receipt['checks']
    try:
        scope,raws=g.pins(index,assets)
        receipt.update({'scope_accession':scope['accession'],'rows_in_witness':scope['source_rows'],'asset_count':len(raws),'index_sha256':g.INDEX})
        g.require(phase in ('stage','rollback') and g.VERSION.fullmatch(incumbent) and g.VERSION.fullmatch(candidate) and incumbent!=candidate,'distinct exact version pins required')
        g.require(g.HEX.fullmatch(incumbent_html_sha256),'exact independently reviewed incumbent HTML SHA256 required')
        # No provider or authenticated reads until existing anonymous protected surface is demonstrated.
        selector={OVERRIDE:'aibank-dashboard="'+candidate+'"'}
        def read(path,h=None,override=False,limit=350000):
            nonlocal calls
            g.require(time.monotonic()-start<180,'WAN deadline exceeded')
            headers={**(h or {}),**(selector if override else {})}
            calls+=1
            r=t.get(g.HOST+path,headers,limit)
            delays.append(r.ms);return r
        def denial(path,h=None,override=False,label='denial'):
            r=read(path,h,override,200000);g.deny(r,label)
            g.require(ID_HEADER not in r.headers,'version marker leaked on denial')
        denial(g.SITE,label='default anonymous governance')
        denial(g.API+'serving-index.json',{'Range':'bytes=0-0'},True,'override anonymous index')
        c['initial_anonymous_denials']=2
        h=g.auth_headers(admin_cookie)
        receipt['control_plane_before']=roster(t,control_token,incumbent,candidate,phase)
        root=read('/',h)
        g.require(root.status==200 and root.headers.get('content-type','').split(';')[0]=='text/html' and b'Capital Signal' in root.data,'actual authorized incumbent dashboard not observed')
        receipt['incumbent_html_sha256']=g.sha(root.data)
        g.require(receipt['incumbent_html_sha256']==incumbent_html_sha256,'authenticated incumbent HTML digest mismatch')
        c['authorized_default_dashboard']=1
        def absent(override=False):
            for path in (g.SITE,g.API+'serving-index.json'):
                hdr={**h,**({'Range':'bytes=0-0'} if path.startswith(g.API) else {})}
                r=read(path,hdr,override)
                g.require(r.status==404 and ID_HEADER not in r.headers,'candidate unexpectedly served without active override or after rollback')
        absent()
        c['default_inactive_routes_before']=2
        if phase=='rollback':
            # Actual action is an external, separately recorded authorized operator action.
            # An override for the removed version must now be ignored by all checked locations.
            absent(True)
            c['removed_override_inactive_routes']=2
        else:
            def success(r,mime,label):
                g.protected(r,mime,label)
                g.require(r.headers.get(ID_HEADER)==candidate,'actual responding stage version not exact '+label)
            if wrong_role_cookie:
                g.require(wrong_role_cookie!=admin_cookie,'non-admin session must be distinct')
                bad=g.auth_headers(wrong_role_cookie)
                for path in (g.SITE,g.API+'serving-index.json'):
                    denial(path,{**bad,**({'Range':'bytes=0-0'} if path.startswith(g.API) else {})},True,'existing non-admin '+path)
                c['existing_nonadmin_denials']=2
            for n,(size,digest,mime) in g.STATIC.items():
                path=g.SITE+('' if n=='research.html' else n)
                r=read(path,h,True,size+4096)
                g.require(r.status==200 and len(r.data)==size and g.sha(r.data)==digest,'stage static exact bytes mismatch '+n)
                success(r,mime,n);c['static_exact']=c.get('static_exact',0)+1
                denial(path,override=True,label='stage anonymous '+n);c['static_denials']=c.get('static_denials',0)+1
            path=g.SITE+'range-release-pin.mjs'
            r=read(path,h,True,4096)
            g.require(r.status==200 and r.data==g.PIN,'stage release pin mismatch')
            success(r,'application/javascript','pin')
            denial(path,override=True,label='stage anonymous pin')
            c['pin_exact']=c['pin_denial']=1
            for n,raw in sorted(raws.items()):
                path=g.API+n
                for a,b in ((0,len(raw)-1),(0,0),(len(raw)-1,len(raw)-1)):
                    r=read(path,{**h,'Range':f'bytes={a}-{b}'},True,len(raw)+4096)
                    g.require(r.status==206 and r.data==raw[a:b+1],'stage range bytes mismatch '+n)
                    g.require(r.headers.get('content-range')==f'bytes {a}-{b}/{len(raw)}' and r.headers.get('content-length')==str(b-a+1) and r.headers.get('accept-ranges')=='bytes','stage range header mismatch '+n)
                    success(r,'application/octet-stream',n);c['range_exact']=c.get('range_exact',0)+1
                denial(path,{'Range':'bytes=0-0'},True,'stage anonymous '+n)
                c['asset_denials']=c.get('asset_denials',0)+1
                for badrange in ('','bytes=0-',f'bytes={len(raw)}-{len(raw)}'):
                    r=read(path,{**h,**({'Range':badrange} if badrange else {})},True,16384)
                    g.require(r.status==416 and ID_HEADER not in r.headers,'stage invalid range not denied '+n)
                    c['invalid_range_denials']=c.get('invalid_range_denials',0)+1
            r=read(g.API+'not-an-approved-asset.bin',{**h,'Range':'bytes=0-0'},True,16384)
            g.require(r.status==404 and ID_HEADER not in r.headers,'unknown stage asset exposed')
            c['unknown_asset_denials']=1
        absent()
        c['default_inactive_routes_after']=2
        after=read('/',h)
        g.require(after.status==200 and g.sha(after.data)==receipt['incumbent_html_sha256'],'incumbent authenticated root changed')
        c['authorized_default_dashboard']+=1
        receipt['control_plane_after']=roster(t,control_token,incumbent,candidate,phase)
        g.require(receipt['control_plane_before']==receipt['control_plane_after'],'provider deployment changed during test')
        receipt['network_readback_complete']=True
        receipt['existing_nonadmin_tested']=bool(c.get('existing_nonadmin_denials'))
    except g.GateError as e:
        receipt['blocked_reason']=str(e)
    except (KeyError,TypeError,ValueError,OSError,IndexError) as e:
        receipt['blocked_reason']='invalid or unavailable proof: '+type(e).__name__
    finally:
        receipt['finished_utc']=g.now();receipt['data_plane_requests']=calls
        if delays:receipt['data_plane_ms']={'p95':round(sorted(delays)[max(0,(95*len(delays)+99)//100-1)],3),'max':round(max(delays),3)}
    return receipt

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--phase',required=True,choices=('stage','rollback'))
    p.add_argument('--index',required=True,type=pathlib.Path);p.add_argument('--assets',required=True,type=pathlib.Path)
    p.add_argument('--incumbent',required=True);p.add_argument('--candidate',required=True);p.add_argument('--incumbent-html-sha256',required=True);p.add_argument('--out',required=True,type=pathlib.Path)
    a=p.parse_args()
    r=check(g.Transport(),a.phase,a.index,a.assets,a.incumbent,a.candidate,os.environ.get('NPX_EXISTING_ACCESS_COOKIE',''),os.environ.get('CLOUDFLARE_API_TOKEN',''),a.incumbent_html_sha256,os.environ.get('NPX_EXISTING_NONADMIN_ACCESS_COOKIE',''))
    a.out.write_text(json.dumps(r,indent=2)+'\n')
    return 0 if r['network_readback_complete'] else 2
if __name__=='__main__':raise SystemExit(main())
