#!/usr/bin/env python3
"""Private GET-only exact compiled-module and A100/B0 -> A100 rollback evidence.

No upload, deployment, rollback action or Access/configuration change. A separately
reviewed manifest binds the locally reviewed candidate module bytes and retained
incumbent module digests. The actual provider response is compared in memory;
raw module contents, provider config/identity details and credentials are not
logged or written. Run only in the existing private exclusive release lease.
"""
import argparse
import base64
import datetime as dt
import hmac
import json
import os
from pathlib import Path, PurePosixPath
import re
import time
import urllib.error
import urllib.request

import npx_initial_wan_gate as g
import npx_zero_traffic_stage_gate as s
import private_role_bound_stage as role

MODERN = g.CF.replace('/workers/scripts/', '/workers/workers/') + '/versions/'
MAX_BODY = 6_000_000
MAX_MODULE_BYTES = 4_000_000  # bounded for this known ~1.45 MB single-worker slice
MAX_FILE = 65536
COMMIT = re.compile(r'[0-9a-f]{40}\Z')
NAME = re.compile(r'[A-Za-z0-9_.@/-]{1,200}\Z')
MIMES = {'application/javascript', 'application/javascript+module', 'text/javascript',
         'text/plain', 'application/wasm', 'application/octet-stream'}
SCHEMA = 1


class GateError(g.GateError):
    pass


def require(x, code):
    if not x:
        raise GateError(code)


def unique_object(pairs):
    out = {}
    for name, value in pairs:
        require(name not in out, 'DUPLICATE_JSON_KEY')
        out[name] = value
    return out


def decode(raw):
    return json.loads(raw, object_pairs_hook=unique_object)


def timestamp(text):
    t = dt.datetime.fromisoformat(text.replace('Z', '+00:00'))
    require(t.tzinfo is not None, 'MISSING_TIMEZONE')
    return t.astimezone(dt.timezone.utc)


def valid_sha(value):
    return isinstance(value, str) and bool(g.HEX.fullmatch(value))


def valid_id(value):
    return isinstance(value, str) and bool(g.VERSION.fullmatch(value))


def valid_name(n):
    return (isinstance(n, str) and NAME.fullmatch(n) is not None and
            not n.startswith('/') and all(p not in ('', '.', '..') for p in n.split('/')))


def manifest(raw, pin, incumbent, candidate):
    require(len(raw) <= MAX_FILE and valid_sha(pin) and hmac.compare_digest(g.sha(raw), pin),
            'APPROVED_MODULE_MANIFEST_SHA_MISMATCH')
    j = decode(raw)
    require(set(j) == {'schema', 'worker', 'scope_accession', 'index_sha256', 'incumbent', 'candidate'}
            and type(j['schema']) is int and j['schema'] == SCHEMA
            and j['worker'] == 'aibank-dashboard' and j['scope_accession'] == '0001903883-26-000002'
            and j['index_sha256'] == g.INDEX, 'WRONG_MODULE_MANIFEST_SCOPE')
    for label, version in (('incumbent', incumbent), ('candidate', candidate)):
        v = j[label]
        require(set(v) == {'version_id','source_commit','main_module','modules'}
                and v['version_id'] == version and valid_id(version)
                and isinstance(v['source_commit'], str) and COMMIT.fullmatch(v['source_commit'])
                and valid_name(v['main_module'])
                and isinstance(v['modules'], list) and 0 < len(v['modules']) <= 32,
                'INVALID_APPROVED_VERSION_PIN')
        names = set()
        total = 0
        for m in v['modules']:
            require(set(m) == {'name','content_type','bytes','sha256'}
                    and valid_name(m['name']) and m['name'] not in names
                    and m['content_type'] in MIMES
                    and type(m['bytes']) is int and 0 < m['bytes'] <= MAX_MODULE_BYTES
                    and valid_sha(m['sha256']), 'INVALID_APPROVED_MODULE_PIN')
            names.add(m['name'])
            total += m['bytes']
        require(v['main_module'] in names and total <= MAX_MODULE_BYTES, 'INVALID_MODULE_ROSTER')
    require(incumbent != candidate and
            {m['name']:m for m in j['incumbent']['modules']} !=
            {m['name']:m for m in j['candidate']['modules']},
            'CANDIDATE_NOT_DISTINCT')
    return j


def check_local_candidate(m, directory):
    """Physical candidate artifact, not a manifest copied from the provider response."""
    root = directory.resolve(strict=True)
    require(root.is_dir(), 'CANDIDATE_MODULE_DIRECTORY_REQUIRED')
    for p in m['candidate']['modules']:
        f = root.joinpath(*PurePosixPath(p['name']).parts)
        require(f.resolve(strict=True).is_relative_to(root) and f.is_file()
                and f.stat().st_size == p['bytes'], 'LOCAL_CANDIDATE_MODULE_SIZE_MISMATCH')
        with f.open('rb') as inp:
            raw = inp.read(p['bytes']+1)
        require(len(raw) == p['bytes'] and hmac.compare_digest(g.sha(raw),p['sha256']),
                'LOCAL_CANDIDATE_MODULE_DIGEST_MISMATCH')


class Transport(g.Transport):
    """Same preexisting no-proxy/no-redirect fixed GET, plus exact version lookup."""
    def get(self, url, headers, limit):
        if not url.startswith(MODERN):
            return super().get(url, headers, limit)
        require(re.fullmatch(g.VERSION.pattern.removesuffix(r'\Z') + r'\?include=modules',url[len(MODERN):])
                and set(headers) == {'Authorization','Accept'} and headers['Accept']=='application/json'
                and headers['Authorization'].startswith('Bearer ')
                and not any('\r' in v or '\n' in v for v in headers.values())
                and 0 < limit <= MAX_BODY, 'UNAPPROVED_MODULE_GET')
        started = time.monotonic()
        try:
            req = urllib.request.Request(url,method='GET',headers={'Accept-Encoding':'identity',**headers})
            try:
                response = self.opener.open(req,timeout=12)
            except urllib.error.HTTPError as exc:
                response = exc
            with response:
                raw = response.read(limit+1) if response.status == 200 else b''
                require(len(raw) <= limit, 'PROVIDER_MODULE_RESPONSE_TOO_LARGE')
                return g.Response(response.status,{},raw,(time.monotonic()-started)*1000)
        except GateError:
            raise
        except Exception:
            raise GateError('MODULE_GET_UNAVAILABLE') from None


def get(t,url,token,limit):
    r=t.get(url,{'Authorization':'Bearer '+token,'Accept':'application/json'},limit)
    require(r.status == 200 and len(r.data) <= limit, 'PROVIDER_GET_NOT_200')
    j=decode(r.data)
    require(j.get('success') is True and isinstance(j.get('result'),dict),'PROVIDER_RESULT_UNAVAILABLE')
    return j['result']


def module_pin(t,token,expected):
    v = get(t, MODERN + expected['version_id'] + '?include=modules',token,MAX_BODY)
    require(v.get('id') == expected['version_id'] and v.get('main_module') == expected['main_module']
            and v.get('urls') == [], 'PROVIDER_VERSION_OR_URL_ROSTER_MISMATCH')
    a = v.get('modules')
    exp = {m['name']:m for m in expected['modules']}
    require(isinstance(a,list) and len(a)==len(exp), 'PROVIDER_MODULE_ROSTER_MISMATCH')
    seen=set()
    total=0
    for mod in a:
        n = mod.get('name')
        require(n in exp and n not in seen and mod.get('content_type') == exp[n]['content_type']
                and isinstance(mod.get('content_base64'),str),'PROVIDER_MODULE_NAME_TYPE_MISMATCH')
        e=exp[n]
        encoded=mod['content_base64']
        require(len(encoded)==4*((e['bytes']+2)//3), 'PROVIDER_MODULE_SIZE_MISMATCH')
        raw=base64.b64decode(encoded,validate=True)
        require(len(raw)==e['bytes'] and hmac.compare_digest(g.sha(raw),e['sha256']),
                'PROVIDER_MODULE_DIGEST_MISMATCH')
        seen.add(n)
        total+=len(raw)
    require(seen==set(exp),'PROVIDER_MODULE_ROSTER_MISMATCH')
    # The full reviewed roster is bound through its canonical digest, no provider
    # module source, bindings, environment or arbitrary metadata retained.
    return {'version_id':expected['version_id'], 'source_commit':expected['source_commit'],
            'module_count':len(seen),'module_bytes':total,
            'approved_module_roster_sha256':g.sha(json.dumps(expected['modules'],sort_keys=True,
                              separators=(',',':')).encode()),'exact_provider_bytes_match':True,
            'version_urls_zero':True}


def two_modules(t, token, m):
    return {k:module_pin(t, token, m[k]) for k in ('incumbent','candidate')}


def deployment(t,token,incumbent,candidate,phase,stage_id=None,restore_id=None):
    ds=get(t,g.CF+'/deployments',token,2_000_000).get('deployments')
    require(isinstance(ds,list) and len(ds)>=(2 if phase=='rollback' else 1),'DEPLOYMENT_HISTORY_UNAVAILABLE')
    def row(x,expected):
        a=x['versions']
        require(valid_id(x.get('id')) and isinstance(a,list) and len(a)==len(expected)
                and all(type(i.get('percentage')) is int and valid_id(i.get('version_id')) for i in a)
                and {i['version_id']:i['percentage'] for i in a}==expected,'DEPLOYMENT_HISTORY_ROSTER_MISMATCH')
        return {'deployment_id':x['id'],'created_on':timestamp(x['created_on']).isoformat(),
                'version_percentages':expected}
    stage={incumbent:100,candidate:0}
    if phase=='stage':
        current=row(ds[0],stage)
        require(current['deployment_id']==stage_id,'STAGE_DEPLOYMENT_CHANGED')
        return {'current':current}
    current=row(ds[0],{incumbent:100})
    previous=row(ds[1],stage)
    require(current['deployment_id']==restore_id and previous['deployment_id']==stage_id
            and restore_id!=stage_id and timestamp(current['created_on'])>timestamp(previous['created_on']),
            'ROLLBACK_NOT_IMMEDIATE_EXACT_TRANSITION')
    return {'current':current,'previous':previous}


def read_file(path):
    require(path.is_file() and path.stat().st_size <= MAX_FILE,'RECEIPT_OR_MANIFEST_FILE_TOO_LARGE')
    return path.read_bytes()


def browser_evidence(stage_raw,browser_raw,incumbent,candidate):
    # Reuse the already reviewed strict distinct-role + fresh stage verifier.
    from host_browser_gate import verify_stage_receipt
    stage=decode(stage_raw)
    roster=verify_stage_receipt(stage,incumbent,candidate,g.INDEX)
    b=decode(browser_raw)
    require(b.get('source')=='actual-existing-protected-host-private-operator'
            and b.get('index_sha256')==g.INDEX
            and b.get('started_from_stage_receipt_sha256')==g.sha(stage_raw)
            and all(b.get(k) is True for k in ('hosted_browser_through_fixed_get_adapter',
                'roster_before_after_exact','strict_distinct_access_principals_rechecked',
                'exact_nonadmin_worker_denials_rechecked'))
            and b.get('production_write') is False and b.get('canonical_admission') is False,
            'HOST_BROWSER_RECEIPT_NOT_EXACT_STAGE')
    a=b.get('browser',{})
    require(all(type(a.get(k)) is int and a[k]==n for k,n in {'page_rows_exact':205,
                'full_export_rows_exact':205,'sql_cells_compared':15170,'additional_query_rows':5,
                'additional_sql_cells':148}.items()),'HOST_BROWSER_SQL_PARITY_MISSING')
    relay=b.get('relay',{})
    require(type(relay.get('requests')) is int and 0<relay['requests']<=100
            and type(relay.get('exact_responses')) is int and relay['exact_responses']==relay['requests']
            and relay.get('failed') is False,'HOST_BROWSER_RELAY_INCOMPLETE')
    return stage,roster


def inactive_selector(t,admin,candidate):
    selector={s.OVERRIDE:'aibank-dashboard="'+candidate+'"'}
    for path in (g.SITE,g.API+'serving-index.json'):
        h={**g.auth_headers(admin),**selector}
        if path.startswith(g.API):
            h['Range']='bytes=0-0'
        r=t.get(g.HOST+path,h,16384)
        require(r.status==404 and s.ID_HEADER not in r.headers and 'content-range' not in r.headers,
                'STALE_CANDIDATE_SELECTOR_NOT_INACTIVE')


def exact_anon(t,candidate):
    for path in (g.SITE,g.API+'serving-index.json'):
        for override in (False,True):
            h={}
            if override:h[s.OVERRIDE]='aibank-dashboard="'+candidate+'"'
            if path.startswith(g.API):h['Range']='bytes=0-0'
            r=t.get(g.HOST+path,h,16384)
            g.deny(r,'rollback anonymous')
            require(s.ID_HEADER not in r.headers,'VERSION_MARKER_LEAKED_ON_DENIAL')


def verify_record(raw,pin,prior_raw,incumbent,candidate,manifest_pin):
    require(valid_sha(pin) and hmac.compare_digest(g.sha(raw),pin),'PRIVATE_ROLLBACK_ACTION_PIN_MISMATCH')
    prior=decode(prior_raw)
    require(prior.get('schema')==SCHEMA and prior.get('phase')=='stage'
            and prior.get('exact_module_readback_complete') is True
            and prior.get('manifest_sha256')==manifest_pin
            and prior.get('production_writes') is False and prior.get('canonical_admission') is False
            and prior.get('distinct_roles_and_incumbent_root_rechecked') is True
            and prior.get('incumbent')==incumbent and prior.get('candidate')==candidate,
            'PRIOR_STAGE_MODULE_RECEIPT_MISMATCH')
    stage=prior['history']['current']
    require(stage['version_percentages']=={incumbent:100,candidate:0}
            and valid_id(stage['deployment_id']),'INVALID_PRIOR_STAGE_DEPLOYMENT')
    a=decode(raw)
    require(set(a)=={'schema','stage_module_receipt_sha256','previous_deployment_id',
                     'restored_deployment_id','action_completed_utc','separately_authorized_operator_record'}
            and type(a['schema']) is int and a['schema']==SCHEMA and a['separately_authorized_operator_record'] is True
            and a['stage_module_receipt_sha256']==g.sha(prior_raw)
            and a['previous_deployment_id']==stage['deployment_id']
            and valid_id(a['restored_deployment_id']) and a['restored_deployment_id']!=stage['deployment_id'],
            'ROLLBACK_ACTION_RECORD_NOT_BOUND')
    started=timestamp(prior['finished_utc'])
    end=timestamp(a['action_completed_utc'])
    now=dt.datetime.now(dt.timezone.utc)
    require(0 <= (end-started).total_seconds() <= 2700
            and 0 <= (now-end).total_seconds() <= 900,'ROLLBACK_ACTION_RECORD_STALE')
    return prior,a,stage


def run(t,phase,incumbent,candidate,html_sha,admin,nonadmin,token,role_pin,
        mraw,mpin,candidate_dir,*,stage_raw=None,browser_raw=None,prior_raw=None,
        prior_pin=None,action_raw=None,action_pin=None,env=None):
    receipt={'schema':SCHEMA,'phase':phase,'started_utc':g.now(),'index_sha256':g.INDEX,
             'exact_module_readback_complete':False,'actual_provider_rollback_transition_verified':False,
             'operator_action_performed_by_this_gate':False,'operator_authority_verified':False,
             'independent_release_approval':False,'cpu_quota_verified':False,
             'production_writes':False,'canonical_admission':False}
    try:
        role.preconditions('stage',incumbent,candidate,html_sha,admin,nonadmin,token,role_pin,
                           env=os.environ if env is None else env)
        require(phase in ('stage','rollback'),'INVALID_PHASE')
        m=manifest(mraw,mpin,incumbent,candidate)
        check_local_candidate(m,candidate_dir)
        if phase=='stage':
            stage,rs=browser_evidence(stage_raw,browser_raw,incumbent,candidate)
            require(stage['incumbent_html_sha256']==html_sha,'INCUMBENT_ROOT_PIN_CHANGED')
            stage_id=rs['deployment_id']
            restore_id=None
        else:
            require(valid_sha(prior_pin) and hmac.compare_digest(g.sha(prior_raw),prior_pin),
                    'PRIOR_MODULE_RECEIPT_PIN_MISMATCH')
            prior,a,old=verify_record(action_raw,action_pin,prior_raw,incumbent,candidate,mpin)
            require(prior['incumbent_html_sha256']==html_sha,'INCUMBENT_ROOT_PIN_CHANGED')
            stage_id=old['deployment_id']
            restore_id=a['restored_deployment_id']
        t=role.BoundedTransport(t)
        identities=role.pair(t,admin,nonadmin,role_pin)
        role.incumbent_root(t,admin,nonadmin,html_sha)
        role.inactive(t,admin)
        roster=s.roster(t,token,incumbent,candidate,phase)
        history=deployment(t,token,incumbent,candidate,phase,stage_id,restore_id)
        require(roster['deployment_id']==history['current']['deployment_id'],'PROVIDER_POINTER_CHANGED')
        before=two_modules(t,token,m)
        if phase=='rollback':
            require(before==prior['modules'] and history['previous']==old,
                    'PRE_ROLLBACK_MODULE_OR_STAGE_HISTORY_CHANGED')
            action_end=timestamp(a['action_completed_utc'])
            created=timestamp(history['current']['created_on'])
            require(timestamp(prior['finished_utc'])<=created<=action_end,
                    'ROLLBACK_PROVIDER_CLOCK_NOT_BOUND')
            inactive_selector(t,admin,candidate)
            exact_anon(t,candidate)
        require(role.pair(t,admin,nonadmin,role_pin)==identities,'ACCESS_IDENTITY_PAIR_CHANGED')
        role.incumbent_root(t,admin,nonadmin,html_sha)
        role.inactive(t,admin)
        if phase=='rollback':
            inactive_selector(t,admin,candidate)
        after=two_modules(t,token,m)
        require(before==after and roster==s.roster(t,token,incumbent,candidate,phase)
                and history==deployment(t,token,incumbent,candidate,phase,stage_id,restore_id),
                'MODULE_OR_DEPLOYMENT_DRIFT')
        receipt.update({'manifest_sha256':mpin,'incumbent':incumbent,'candidate':candidate,
                        'incumbent_html_sha256':html_sha,'modules':after,'history':history,
                        'exact_module_readback_complete':True,
                        'distinct_roles_and_incumbent_root_rechecked':True})
        if phase=='stage':
            receipt.update({'role_stage_receipt_sha256':g.sha(stage_raw),
                            'browser_receipt_sha256':g.sha(browser_raw)})
        else:
            receipt.update({'prior_stage_module_receipt_sha256':prior_pin,
                            'operator_action_record_sha256':action_pin,
                            'actual_provider_rollback_transition_verified':True,
                            'rollback_default_and_stale_selector_inactive':True,
                            'rollback_anonymous_denials':4})
    except GateError as e:
        receipt['blocked_reason']=str(e)
    except Exception:
        # Never propagate role/provider/identity body or module diagnostics.
        receipt['blocked_reason']='PRIVATE_MODULE_OR_ROLLBACK_GATE_NOT_SATISFIED'
    finally:
        receipt['finished_utc']=g.now()
    return receipt


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--private-operator-run',action='store_true',required=True)
    p.add_argument('--phase',choices=('stage','rollback'),required=True)
    for n in ('incumbent','candidate','incumbent-html-sha256','manifest-sha256'):
        p.add_argument('--'+n,required=True)
    for n in ('manifest','candidate-module-dir','out'):
        p.add_argument('--'+n,type=Path,required=True)
    for n in ('role-stage-receipt','browser-receipt','prior-module-receipt','action-record'):
        p.add_argument('--'+n,type=Path)
    p.add_argument('--prior-module-receipt-sha256')
    p.add_argument('--action-record-sha256')
    a=p.parse_args()
    if os.environ.get('GITHUB_ACTIONS') or os.environ.get('CI'):
        return 2
    admin=os.environ.pop('NPX_EXISTING_ACCESS_COOKIE','')
    nonadmin=os.environ.pop('NPX_EXISTING_NONADMIN_ACCESS_COOKIE','')
    token=os.environ.pop('CLOUDFLARE_API_TOKEN','')
    role_pin=os.environ.pop('NPX_EXISTING_ADMIN_EMAIL_SHA256','')
    try:
        r=run(Transport(),a.phase,a.incumbent,a.candidate,a.incumbent_html_sha256,
              admin,nonadmin,token,role_pin,read_file(a.manifest),a.manifest_sha256,a.candidate_module_dir,
              stage_raw=read_file(a.role_stage_receipt) if a.phase=='stage' else None,
              browser_raw=read_file(a.browser_receipt) if a.phase=='stage' else None,
              prior_raw=read_file(a.prior_module_receipt) if a.phase=='rollback' else None,
              prior_pin=a.prior_module_receipt_sha256,
              action_raw=read_file(a.action_record) if a.phase=='rollback' else None,
              action_pin=a.action_record_sha256)
        fd=os.open(a.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as f:
            json.dump(r,f,indent=2)
            f.write('\n')
    except Exception:
        return 2
    return 0 if r['exact_module_readback_complete'] and (a.phase=='stage' or
                   r['actual_provider_rollback_transition_verified']) else 2


if __name__=='__main__':
    raise SystemExit(main())
