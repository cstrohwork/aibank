"""Read-only exact-version module receipt for the incumbent and retained predecessor.
No script text, identity, binding contents, secret, alternate URL or API body is logged.
No preview, upload, deployment, network route or access change.
"""
import base64,datetime,hashlib,json,os,re,urllib.error,urllib.parse,urllib.request
HOST='dashboard.ainvestmentbank.ai'
SERVICE='aibank-dashboard'
PINS={'current': {'version': 'c6758f5a-3197-4fc9-b503-0a38d0eeaa8a', 'main_commit': '131fe00e017a1fcee05cefe4546ce133c258ab44', 'template_git': '439b29d2e4c7fe9eee28264ed9c73cf3e611bcb5', 'html_bytes': 77944, 'html_sha256': 'b5f223aadc319f77dcc8ba3cdcc8e7e3e7ef2e4ebdd183118f6980eee0daf44d'}, 'predecessor': {'version': 'fbef8b2f-ef56-4ae8-aeae-517c3a15b84d', 'main_commit': '631e4833aa8ef942d1d7b9312b544c5d54bab296', 'template_git': 'd19fa520f5c9991dea148300782647f8a29df7f3', 'html_bytes': 78108, 'html_sha256': 'a3a1f18b25cea79152b022f3635e6402b8713dbf7b21f8db1e688fab631b6114'}}
UUID=re.compile(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\Z')
HEX=re.compile(r'[0-9a-f]{64}\Z')
def sha(b):return hashlib.sha256(b).hexdigest()
def summarize_deployment(d):
    arr=d.get('deployments',[]) if isinstance(d,dict) else []
    if not arr:return None
    x=arr[0]
    if not isinstance(x,dict) or not UUID.fullmatch(str(x.get('id',''))):return None
    vs=x.get('versions')
    if not isinstance(vs,list) or len(vs)!=1:return None
    v=vs[0]
    if not isinstance(v,dict) or not UUID.fullmatch(str(v.get('version_id',''))) or v.get('percentage')!=100:return None
    return {'id':x['id'],'version':v['version_id'],'percent':100}
def decode_literal(text,start):
    # A literal-only finite decoder; no JS execution, no substitutions.
    q=text[start]; i=start+1; out=[]
    simple={'n':'\n','r':'\r','t':'\t','b':'\b','f':'\f','v':'\v','0':'\0'}
    while i<len(text):
        c=text[i];i+=1
        if c==q:return ''.join(out).encode('utf-16','surrogatepass').decode('utf-16').encode('utf-8')
        if q=='`' and c=='$' and text[i:i+1]=='{':raise ValueError('interpolation')
        if c!='\\':
            if c in '\r\n' and q!='`':raise ValueError('newline in quoted string')
            if c=='\r':
                if text[i:i+1]=='\n':i+=1
                c='\n'
            out.append(c);continue
        if i>=len(text):raise ValueError('truncated escape')
        c=text[i];i+=1
        if c in simple:
            if c=='0' and text[i:i+1].isdigit():raise ValueError('octal')
            out.append(simple[c]);continue
        if c in ('\n','\r'):
            if c=='\r' and text[i:i+1]=='\n':i+=1
            continue
        if c in ('x','u'):
            if c=='u' and text[i:i+1]=='{':
                end=text.find('}',i+1,i+10)
                if end<0:raise ValueError('invalid scalar')
                s=text[i+1:end];i=end+1
                if not re.fullmatch('[0-9a-fA-F]{1,6}',s):raise ValueError('invalid scalar')
            else:
                n=2 if c=='x' else 4;s=text[i:i+n];i+=n
                if len(s)!=n or not re.fullmatch('[0-9a-fA-F]+',s):raise ValueError('invalid hex')
            out.append(chr(int(s,16)));continue
        if c in '123456789':raise ValueError('legacy numeric escape')
        # JS identity escapes (quote, slash, backtick, literal dollar).
        out.append(c)
    raise ValueError('unterminated string')
def literals(text):
    # esbuild may use a backtick for a multiline HTML literal; do not parse
    # every quoted JS token or pretend template interpolation is static HTML.
    starts=re.compile(r"""["'`](?=<!doctype html>|\\x3c!doctype html>|\\u003c!doctype html>)""",re.I)
    for m in starts.finditer(text):
        try:html=decode_literal(text,m.start())
        except (ValueError,UnicodeError,OverflowError):continue
        if html.startswith(b'<!doctype html>') and len(html)>1000:yield html
def summarize_version(v,expected):
    r={'id_exact':isinstance(v,dict) and v.get('id')==expected['version'],'module_roster_available':False,'html_literal_digest_match':False,'html_literal_count':0,'module_byte_count':0,'modules':[]}
    if not r['id_exact']:return r
    urls=v.get('urls')
    if isinstance(urls,list):
        r['version_url_count']=len(urls)
        r['version_url_known_production_matches']=sum(isinstance(u,str) and urllib.parse.urlsplit(u).hostname==HOST for u in urls)
    else:r['version_url_count']=None
    limits=v.get('limits')
    if isinstance(limits,dict):r['configured_cpu_ms']=limits.get('cpu_ms') if type(limits.get('cpu_ms')) is int else None
    arr=v.get('modules')
    if not isinstance(arr,list) or not arr or len(arr)>32:return r
    total=0;found=[]
    for i,m in enumerate(arr):
        if not isinstance(m,dict) or not isinstance(m.get('content_base64'),str):return r
        try:b=base64.b64decode(m['content_base64'],validate=True)
        except (ValueError,TypeError):return r
        total+=len(b)
        if total>2_000_000:return r
        # Only provider hashes, lengths and coarse type/markers are retained.
        d={'ordinal':i,'bytes':len(b),'sha256':sha(b),'javascript':m.get('content_type') in ('application/javascript','text/javascript','application/javascript+module')}
        try:t=b.decode('utf-8')
        except UnicodeDecodeError:t=''
        d['access_assertion_marker']='Cf-Access-Jwt-Assertion' in t
        d['npx_preview_marker']='NPX_ADMIN_PREVIEW_ENABLED' in t
        found.extend((len(h),sha(h)) for h in literals(t))
        r['modules'].append(d)
    r.update(module_roster_available=True,module_byte_count=total,html_literal_count=len(found))
    if expected.get('html_bytes') is not None:
        r['html_literal_digest_match']=found.count((expected['html_bytes'],expected['html_sha256']))==1
    else:r['html_literal_digest_match']=None
    # Actual HTML is never emitted. Digests only.
    r['html_literal_digests']=[{'bytes':n,'sha256':h} for n,h in found]
    return r
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None
def main():
    token=os.environ.get('CF_API_TOKEN','');account=os.environ.get('CF_ACCOUNT','')
    assert re.fullmatch('[0-9a-f]{32}',account)
    root='https://api.cloudflare.com/client/v4/accounts/'+account
    worker='/workers/scripts/'+SERVICE
    modern='/workers/workers/'+SERVICE+'/versions/'
    opener=urllib.request.build_opener(NoRedirect())
    def get(path,limit=3_000_000):
        if not token:return None,None
        assert path.startswith((worker+'/',modern))
        try:
            req=urllib.request.Request(root+path,headers={'Authorization':'Bearer '+token,'Accept':'application/json'},method='GET')
            with opener.open(req,timeout=12) as resp:
                b=resp.read(limit+1)
                if len(b)>limit:return None,resp.status
                j=json.loads(b)
                return (j.get('result') if j.get('success') is True else None),resp.status
        except urllib.error.HTTPError as e:return None,e.code
        except Exception:return None,-1
    r={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'scope':'existing-incumbent exact-version module availability; read-only; source hashes only','pins':PINS,'control_plane_token_configured':bool(token),'production_writes':False,'hosted_candidate_positive':False,'rollback_action_performed':False,'candidate_admission':False}
    dep,s=get(worker+'/deployments');r['deployments_before_http']=s;r['deployment_before']=summarize_deployment(dep)
    if not r['deployment_before'] or r['deployment_before']['version']!=PINS['current']['version']:
        r['blocked']='current deployed version drift or unavailable; do not use stale rollback pointer'
    else:
        for label,pin in PINS.items():
            id=pin['version']
            v,status=get(modern+id+'?include=modules')
            q=summarize_version(v,pin);q['modern_version_http']=status
            old,hs=get(worker+'/versions/'+id)
            q['legacy_version_http']=hs;q['legacy_id_exact']=isinstance(old,dict) and old.get('id')==id
            if q['legacy_id_exact']:
                script=old.get('resources',{}).get('script',{})
                etag=script.get('etag') if isinstance(script,dict) else None
                q['legacy_etag']=etag if isinstance(etag,str) and HEX.fullmatch(etag) else None
            r[label]=q
        sub,s=get(worker+'/subdomain');r['subdomain_http']=s
        r['workers_dev_enabled']=sub.get('enabled') if isinstance(sub,dict) and type(sub.get('enabled')) is bool else None
        r['preview_urls_enabled']=sub.get('previews_enabled') if isinstance(sub,dict) and type(sub.get('previews_enabled')) is bool else None
    # Known currently deployed version selector only; never guess a version,
    # attempt auth, expose a response body, or target a route outside this host.
    r['anonymous_version_selector']=[]
    if (r.get('deployment_before') or {}).get('version')==PINS['current']['version']:
        for path in ('/CapitalSignal/corpgov/','/api/npx/v1/asset/serving-index.json'):
            for override in (False,True):
                h={'Accept-Encoding':'identity'}
                if path.startswith('/api/'):h['Range']='bytes=0-0'
                if override:h['Cloudflare-Workers-Version-Overrides']='aibank-dashboard="'+PINS['current']['version']+'"'
                try:
                    req=urllib.request.Request('https://'+HOST+path,headers=h,method='GET')
                    try:resp=opener.open(req,timeout=10)
                    except urllib.error.HTTPError as err:resp=err
                    with resp:
                        status=resp.status
                        location=urllib.parse.urlsplit(resp.headers.get('Location',''))
                        access_redirect=status==302 and location.scheme=='https' and location.hostname=='aibank-ai.cloudflareaccess.com'
                        valid_denial=access_redirect or status in (401,403)
                        r['anonymous_version_selector'].append({'route':'index' if path.startswith('/api/') else 'governance','override_current':override,'http':status,'access_redirect':access_redirect,'denial':valid_denial,'version_marker':bool(resp.headers.get('X-NPX-Worker-Version')),'range_header':bool(resp.headers.get('Content-Range'))})
                except Exception as err:r['anonymous_version_selector'].append({'route':'index' if path.startswith('/api/') else 'governance','override_current':override,'error':type(err).__name__,'denial':False})
    after,s=get(worker+'/deployments');r['deployments_after_http']=s;r['deployment_after']=summarize_deployment(after)
    r['current_pointer_unchanged']=bool(r['deployment_before'] and r['deployment_before']==r['deployment_after'])
    r['current_template_exact_hosted_module']=bool(r.get('current',{}).get('html_literal_digest_match') and r['current_pointer_unchanged'])
    print('NPX_INCUMBENT_MODULE_RECEIPT '+json.dumps(r,separators=(',',':'),sort_keys=True))
if __name__=='__main__':main()
