#!/usr/bin/env python3
"""Chromium against a local actual compatibility-pinned workerd bridge.
All browser HTTP is loopback; the bridge supplies only generated test JWTs.
No live credentials, deployment, SEC or external browser navigation.
Independent Python frame decoding supplies expected source provenance.
"""
import argparse,csv,hashlib,io,json,re,sys,time
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
import npx_range_index as ix
sha=lambda b:hashlib.sha256(b).hexdigest()
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('origin','chrome','data','additional','out'):p.add_argument('--'+n,required=True)
    p.add_argument('--adoption');p.add_argument('--scopes');a=p.parse_args();d=Path(a.data);extra=Path(a.additional);origin=a.origin;u=urlsplit(origin);assert u.scheme=='http' and u.hostname=='127.0.0.1' and u.port
    idx_bytes=(d/'bootstrap/serving-index.json').read_bytes();idx=json.loads(idx_bytes);assert sha(idx_bytes)=='6d8afd854434b2449f12bb85ce6d950cf1d61718c37eab00448903a484646efc'
    pins={x['name']:x for r in idx['routes'] for x in r['assets']};stem='npx-range-proposals-security';root_bytes=(d/'bootstrap'/f'{stem}.root.json').read_bytes();root=ix.root_open(root_bytes,pins[stem+'.root.json']['sha256'])
    pieces={}
    for base,proof in ((d/'identity-ranges',d/'identity-exact-scope-proof.json'),(extra,extra/'additional-scope-proof.json')):
        j=json.loads(proof.read_text());assert j['serving_index_sha256']==sha(idx_bytes)
        for e in j['origin_ranges']:
            b=(base/f'{e["asset"]}.{e["offset"]}.{e["bytes"]}.range').read_bytes();assert len(b)==e['bytes'] and sha(b)==e['sha256'];pieces.setdefault(e['asset'],[]).append((e['offset'],b))
    def read(kind,off,n):
        name=stem+('.bin' if kind=='data' else '.directory.bin')
        for start,b in pieces.get(name,[]):
            if start<=off and off+n<=start+len(b):return b[off-start:off-start+n]
        raise ValueError(f'Unretained exact range {name} {off} {n}')
    period='2026-06-30';keys={'cusip:67066G104':19223,'cusip:57636Q104':12910,'cusip:88160R101':11187,'cusip:49271V100':4446,'cusip:037833100':16774,'cusip:78409V104':9521}
    def expected(key,offset=0,limit=100):return ix.query(root,period,key,read,limit,offset)
    kdp=[]
    for off in range(0,4446,1000):kdp.extend(expected('cusip:49271V100',off,1000)['rows'])
    assert len(kdp)==4446
    receipt={'scope':'Real local Chromium with actual bundled exact-date Worker handling each response through synthetic signed test identity; verified retained byte origin, no WAN/live Access/deployment claim','source_index_sha256':sha(idx_bytes),'source_commit':idx['source_commit'],'archive_commit':idx['archive_commit'],'browser_probes':{},'source_identity_conflict_groups':2};errors=[];console=[];external=[];responses=[]
    site=origin+'/CapitalSignal/corpgov/'
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chrome,headless=True,args=['--no-sandbox','--disable-background-networking','--disable-component-update','--no-default-browser-check']);receipt['chromium_version']=browser.version
        anon=browser.new_context(service_workers='block');page=anon.new_page();page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(origin+'/') else route.abort())
        assert page.goto(site).status==403;assert anon.request.get(origin+'/api/npx/v1/asset/serving-index.json',headers={'Range':'bytes=0-0'}).status==403
        anon.close();receipt['anonymous_browser_denials']=2
        ctx=browser.new_context(accept_downloads=True,viewport={'width':1440,'height':900},extra_http_headers={'x-npx-fixture-identity':'signed'},service_workers='block')
        def gate(route):
            if route.request.url.startswith(origin+'/'):route.continue_()
            else:external.append(route.request.url);route.abort()
        ctx.route('**/*',gate);page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda m:console.append({'type':m.type,'text':m.text}) if m.type=='error' else None)
        def response(r):
            if '/api/npx/v1/asset/' in r.url:
                responses.append({'asset':r.url.rsplit('/',1)[-1],'status':r.status,'range':r.headers.get('content-range'),'bytes':r.headers.get('content-length'),'cache':r.headers.get('cache-control'),'cors':r.headers.get('access-control-allow-origin')})
        page.on('response',response)
        r=page.goto(site);assert r.status==200
        csp=r.headers.get('content-security-policy','');assert "default-src 'none'" in csp and "script-src 'self'" in csp and "connect-src 'self'" in csp and "frame-ancestors 'none'" in csp
        assert r.headers.get('x-content-type-options')=='nosniff' and r.headers.get('x-frame-options')=='DENY' and r.headers.get('cache-control')=='private, no-store'
        # A real browser actively enforces the served policy. Do not loosen the policy for the test.
        page.evaluate("()=>{window.__npxInlineRan=false;const s=document.createElement('script');s.textContent='window.__npxInlineRan=true';document.head.append(s);s.remove()}");assert not page.evaluate('window.__npxInlineRan');receipt['csp_inline_script_blocked']=True
        receipt['security_headers']={k:r.headers[k] for k in ('content-security-policy','cache-control','x-content-type-options','x-frame-options','referrer-policy','cross-origin-resource-policy')}
        page.locator('#kind').select_option('proposals')
        def render(n):expect(page.locator('#status')).to_have_text(re.compile("^"+re.escape(f"{n:,} observed matching rows")),timeout=15000)
        def probe(prefix,key):
            page.locator('#security').fill(prefix);button=page.locator(f'#security-matches button[data-security-id="{key}"]');button.wait_for(timeout=15000);button.click();start=time.monotonic();page.locator('#search button[type=submit]').click();render(keys[key]);q=expected(key)
            assert q['total_observed_rows']==keys[key] and q['coverage']['held_error_accessions']==419
            assert page.locator('#results tbody tr').count()==100 and page.locator('#results a').first.get_attribute('href')==q['rows'][0]['source_url'];assert 'source holds 419' in page.locator('#coverage').inner_text()
            with page.expect_download(timeout=15000) as dl:page.locator('#csv').click()
            rows=list(csv.DictReader(io.StringIO(Path(dl.value.path()).read_text())));assert len(rows)==100 and all(x['CUSIP (as filed)']==key[6:] for x in rows)
            # The retained generation supplies no verified eligible-share denominator.
            # Check that every displayed/exported proposal preserves unknown participation
            # and eligible-not-voted rather than treating abstention or lending as zero.
            for i,(got,want) in enumerate(zip(rows,q['rows'])):
                assert want['participation_rate'] is None and want['eligible_not_voted'] is None
                assert got['Participation']==got['Eligible not voted']==''
                cells=page.locator('#results tbody tr').nth(i).locator('td')
                assert cells.nth(12).inner_text()=='Unavailable' and cells.nth(13).inner_text()=='Unavailable'
            if key in ('cusip:57636Q104','cusip:88160R101'):assert 'issuer link held' in page.locator('#status').inner_text() and all('issuer link held' in x['Security identity status'] for x in rows)
            receipt['browser_probes'][key]={'observed':keys[key],'page_rows':100,'unknown_participation_and_nonvoted_rows':100,'first_source_url':q['rows'][0]['source_url'],'page_csv_sha256':sha(Path(dl.value.path()).read_bytes()),'page_plus_csv_ms':round((time.monotonic()-start)*1000,2)}
        page.locator('#security').fill('NVIDIA');expect(page.locator('#security-matches button')).to_have_count(3,timeout=15000)
        assert {page.locator('#security-matches button').nth(i).get_attribute('data-security-id') for i in range(3)}==set(list(keys)[:3]);assert 'No cross-ID rollup' in page.locator('#security-matches').inner_text()
        for pre,key in [('NVIDIA','cusip:67066G104'),('NVIDIA','cusip:57636Q104'),('NVIDIA','cusip:88160R101'),('Keurig Dr Pepper','cusip:49271V100'),('Apple Inc','cusip:037833100'),('S&P Global','cusip:78409V104')]:probe(pre,key)
        # Browser pagination plus full KDP CSV; independently compare each row's exact source tuple in order.
        probe('Keurig Dr Pepper','cusip:49271V100');page.locator('#next').click();expect(page.locator('#pages')).to_have_text(re.compile(r"^Rows 101"),timeout=15000)
        start=time.monotonic()
        with page.expect_download(timeout=60000) as dl:page.locator('#full-csv').click()
        raw=Path(dl.value.path()).read_bytes();rows=list(csv.DictReader(io.StringIO(raw.decode('utf8'))));assert len(rows)==len(kdp)
        for got,want in zip(rows,kdp):
            assert (got['accession'],int(got['ordinal']),got['security_id'],got['source_url'],got['source_raw_sha256'])==(want['accession'],want['ordinal'],want['security_id'],want['source_url'],want['source_raw_sha256'])
            assert got['_source_commit']==idx['source_commit'] and got['_archive_commit']==idx['archive_commit'] and got['_security_filter']=='cusip:49271V100'
        receipt.update(KDP_full_export_rows=len(rows),KDP_full_export_sha256=sha(raw),KDP_source_tuple_rows_exact=len(rows),KDP_full_export_ms=round((time.monotonic()-start)*1000,2))
        if a.adoption:
            ad=json.loads((Path(a.adoption)/'adoption-proof.json').read_text());assert ad['serving_index_sha256']==sha(idx_bytes) and ad['unique_candidate']==12306
            row=ad['adoptions'][0]['candidate_ledger_row'];assert row['report_type']=='INSTITUTIONAL MANAGER NOTICE REPORT' and row['disposition']=='notice_no_ballot'
            page.locator('#kind').select_option('filings');page.locator('#period').fill(row['report_period']);page.locator('#investor').fill(row['reporting_investor_id'][4:]);page.locator('#search button[type=submit]').click();render(1)
            assert page.locator('#results tbody tr').count()==1
            assert row['filer_name'] in page.locator('#results tbody').inner_text() and 'notice no ballot' in page.locator('#results tbody').inner_text()
            assert page.locator('#results a').first.get_attribute('href')==row['source_url']
            with page.expect_download(timeout=15000) as dl:page.locator('#full-csv').click()
            file_bytes=Path(dl.value.path()).read_bytes();filing_csv=list(csv.DictReader(io.StringIO(file_bytes.decode('utf-8'))));assert len(filing_csv)==1
            for k in ('accession','reporting_investor_id','filing_date','report_period','report_type','disposition','source_url','source_raw_sha256'):assert filing_csv[0][k]==str(row[k])
            assert filing_csv[0]['as_filed_proposals']==filing_csv[0]['annual_proposals']=='0'
            receipt['prior_cycle_notice_browser']={'accession':row['accession'],'filing_date':row['filing_date'],'report_period':row['report_period'],'report_type':row['report_type'],'disposition':row['disposition'],'as_filed_proposals':0,'annual_proposals':0,'source_url':row['source_url'],'source_raw_sha256':row['source_raw_sha256'],'csv_sha256':sha(file_bytes),'note':'Notice has no ballot rows; no eligible or non-voted share quantity inferred.'}
        if a.scopes:
            proof=json.loads((Path(a.scopes)/'scopes-proof.json').read_text());assert proof['serving_index_sha256']==sha(idx_bytes)
            receipt['additional_scope_browser']=[]
            for q in proof['queries']:
                kind,scope,key=q['kind'],q['scope'],q['key']
                page.locator('#kind').select_option(kind);page.locator('#period').fill(period)
                # Clear stale disabled inputs without triggering unintended mixed scopes.
                for fid in ('security','investor','topic'):
                    page.locator('#'+fid).evaluate('(e)=>{e.value=""}')
                field={'security':'security','investor':'investor','topic':'topic'}[scope]
                page.locator('#'+field).fill(key.replace('cusip:','').replace('cik:',''))
                start=time.monotonic();page.locator('#search button[type=submit]').click();render(q['total'])
                assert page.locator('#results tbody tr').count()==q['page_rows']
                assert f"source holds {q['held_accessions']:,}" in page.locator('#coverage').inner_text()
                assert f"Verified CIK partitions {q['partition_count']} / {q['partition_count']}" in page.locator('#coverage').inner_text()
                if q['total']>10000:assert page.locator('#full-csv').is_disabled()
                if kind=='activism':
                    assert 'Historical dissent is not an activism risk score' in page.locator('main').inner_text()
                    assert all('not scored' in page.locator('#results tbody tr').nth(i).inner_text() for i in range(q['page_rows']))
                if kind in ('filings','classifications'):
                    links=page.locator('#results tbody a');assert links.count()==q['page_rows']
                    assert all(links.nth(i).get_attribute('href')==r['source_url'] for i,r in enumerate(q['rows']))
                if kind=='filings':
                    body=page.locator('#results tbody').inner_text()
                    assert 'N-PX/A' in body and all(r['annual_proposals']==0 for r in q['rows'])
                with page.expect_download(timeout=15000) as dl:page.locator('#csv').click()
                raw=Path(dl.value.path()).read_bytes();got=list(csv.DictReader(io.StringIO(raw.decode('utf-8'))));assert len(got)==q['page_rows']
                for row,want in zip(got,q['rows']):
                    if 'Against proposal' in row:
                        for col,field in [('Against proposal','against_proposal_rate'),('Against management','against_management_rate'),('Management alignment','management_alignment_rate')]:
                            assert (row[col]=='' if want[field] is None else abs(float(row[col])-want[field])<1e-12)
                    if 'CUSIP (as filed)' in row:assert row['CUSIP (as filed)']==want['security_id'][6:]
                    if 'SEC source' in row:assert row['SEC source']==want['source_url']
                    if kind=='activism':assert (row['Risk status'],row['Historical signal'])==(want['activism_risk_status'],want['signal_status'])
                    if kind=='classifications':assert row['Direction']==want['classification'] and row['Evidence']==want['evidence_kind']
                    if kind=='filings':assert row['Form']==want['form'] and row['Annual-gated rows']=='0' and row['Known amendment']=='1'
                full_sha=None
                if kind in ('investor','filings'):
                    with page.expect_download(timeout=15000) as dl:page.locator('#full-csv').click()
                    f=Path(dl.value.path()).read_bytes();full=list(csv.DictReader(io.StringIO(f.decode('utf-8'))));assert len(full)==len(q['rows'])
                    for row,want in zip(full,q['rows']):
                        assert row['_source_commit']==idx['source_commit'] and row['_archive_commit']==idx['archive_commit']
                        for field,value in want.items():
                            if value is None:assert row[field]==''
                            elif isinstance(value,(int,float)):assert abs(float(row[field])-value)<1e-8
                            else:assert row[field]==str(value)
                    full_sha=sha(f)
                receipt['additional_scope_browser'].append({'kind':kind,'scope':scope,'key':key,'observed':q['total'],'page_rows':q['page_rows'],'partition_count':q['partition_count'],'held_accessions':q['held_accessions'],'page_csv_sha256':sha(raw),'full_csv_sha256':full_sha,'page_and_csv_ms':round((time.monotonic()-start)*1000,2)})
        page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=window.innerWidth');receipt['mobile_no_overflow']=True
        assert not errors,errors
        # Chromium may log the intentional CSP denial only; no unexpected console errors.
        assert len(console)==1 and console[0]['type']=='error' and 'Executing inline script violates' in console[0]['text'] and "script-src 'self'" in console[0]['text'] and 'action has been blocked' in console[0]['text'],console
        assert not external,external
        assert responses and all(x['status']==206 and x['range'] and x['bytes'] and x['cors'] is None and 'private, no-store' in x['cache'] for x in responses),responses
        receipt.update(browser_errors=errors,intentional_csp_console_errors=console,blocked_unexpected_external_requests=external,range_responses=len(responses),range_bytes=sum(int(x['bytes']) for x in responses));ctx.close();browser.close()
    with Path(a.out).open('x') as f:json.dump(receipt,f,indent=2);f.write('\n')
if __name__=='__main__':main()
