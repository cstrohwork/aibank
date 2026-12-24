#!/usr/bin/env python3
"""One bounded GEPS public-data vintage, top-ten domestic securities only.
Use the official anonymous file button; reject changed date/license/scope.
All positions are source-held; no ownership/share-class or trading dates inferred.
"""
from __future__ import annotations
import argparse, collections, csv, datetime as dt, hashlib, io, json, pathlib, re, time
import subprocess
import urllib.request as req
import urllib.parse as url
from decimal import Decimal, InvalidOperation
from international_ownership_stage import StageError, finalized_bundle, stable_id, sha256_bytes

SOURCE='kr_geps_top_domestic_equity'
HOLDER='공무원연금공단 (Government Employees Pension Service)'
HOLDER_ID='reported-institution:kr-geps'
HOST='https://www.data.go.kr'
ID='15049692'
CAT=HOST+'/data/'+ID+'/fileData.do'
LIC=HOST+'/ugs/selectPortalPolicyView.do'
TITLE='공무원연금공단_국내 주식 투자 정보_20251231'
ASOF='2025-12-31'
LICENSE='이용허락범위 제한 없음'
COLS=['번호','종목명','평가액(억원)','자산군내비중(퍼센트)','시장비중(퍼센트)']
COVERAGE='top_ten_domestic_named_equities_by_reported_valuation_excluding_etfs_not_portfolio_census'
CAP=400000

def exact_timestamp(v):
    t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
    if t.tzinfo is None:
        raise StageError('timezone required')
    return t.astimezone(dt.timezone.utc).isoformat()

def write_json(path, value):
    path.write_text(json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2)+'\n')

def compact(s):
    return re.sub(r'[\s_]+','',s)

def parse_catalog(raw):
    s=raw.decode('utf-8')
    matches=re.findall(r'<script\s+type="application/ld\+json">\s*(\{.*?\})\s*</script>',s,re.S)
    objs=[json.loads(x) for x in matches]
    vals=[x for x in objs if x.get('identifier')==ID and x.get('@type')=='Dataset']
    if len(vals)!=1:
        raise StageError('one matching source catalogue descriptor required')
    c=vals[0]
    if (c.get('alternateName')!=TITLE or c.get('url')!=CAT or
        c.get('license',{}).get('name')!=LICENSE or c.get('license',{}).get('url')!=LIC or
        not c.get('isAccessibleForFree') or c.get('encodingFormat')!='CSV' or
        c.get('creator',{}).get('name')!='공무원연금공단' or
        '10개 제공' not in c.get('description','') or '제외되었습니다' not in c.get('description','') or
        not any(x.get('name')=='업데이트 주기' and x.get('value')=='연간' for x in c.get('additionalProperty',[])) or
        [compact(x.get('name','')) for x in c.get('variableMeasured',[])]!=COLS):
        raise StageError('catalogue scope, license, identity, columns or original file date changed')
    rows=re.findall(r'<strong class="key">전체 행</strong>\s*<div class="value">([0-9,]+)</div>',s)
    if not rows or int(rows[0].replace(',',''))!=10:
        raise StageError('top-ten published row count not confirmed')
    m=re.findall(r"fn_fileDataDown\('15049692',\s*'(uddi:[0-9a-f-]{36})',\s*'([^']*)',\s*'([0-9]+)',\s*'([0-9]+)'\)",s)
    if len(set(m))!=1:
        raise StageError('exact official file button not located')
    detail,attach,serial,hist=m[0]
    if attach or serial!='1' or not hist.isdigit():
        raise StageError('unexpected public download metadata shape')
    return {'catalog_url':CAT,'dataset_id':ID,'portfolio_as_of_date':ASOF,'source_catalog_title':TITLE,
            'portal_registered_date':c['dateCreated'],'portal_modified_date':c['dateModified'],
            'portal_publication_date':c['datePublished'],'license_url':LIC,'license_statement':LICENSE,
            'expected_rows':10,'catalog_sha256':sha256_bytes(raw),'catalog_bytes':len(raw),
            'public_data_detail_pk':detail,'public_data_hist_sn':hist,'file_detail_sn':serial}

class SameHost(req.HTTPRedirectHandler):
    def redirect_request(self,request,fp,code,msg,headers,newurl):
        if url.urlsplit(newurl).netloc != 'www.data.go.kr' or not newurl.startswith('https://'):
            raise StageError('unexpected redirect; stop')
        return super().redirect_request(request,fp,code,msg,headers,newurl)

def acquire(root):
    root.mkdir(parents=True,exist_ok=True)
    p=root/'facts.json'; f=root/'source.csv'
    if p.exists() or f.exists():
        if p.exists() and f.exists():
            fact=json.loads(p.read_text())
            if fact['source_sha256']==sha256_bytes(f.read_bytes()):
                return fact
        raise StageError('partial checkpoint held; offline recovery only')
    log=[]
    opener=req.build_opener(SameHost())
    def fetch(uri,data=None,cap=CAP,referer=None):
        if not uri.startswith(HOST+'/'): raise StageError('outside official host')
        if len(log)>=4: raise StageError('source request budget')
        h={'User-Agent':'CapitalSignal public-data acquisition (bounded)'}
        if referer: h.update({'Referer':referer,'X-Requested-With':'XMLHttpRequest'})
        log.append({'url':uri,'method':'POST' if data else 'GET'})
        write_json(root/'requests.json',log)
        with opener.open(req.Request(uri,data=data,headers=h),timeout=35) as r:
            b=r.read(cap+1)
            if len(b)>cap:raise StageError('response byte cap')
            headers={'status':r.status,'content_type':r.headers.get('Content-Type'),'content_disposition':r.headers.get('Content-Disposition'),'final_url':r.geturl()}
        log[-1].update(status=headers['status'],bytes=len(b),sha256=sha256_bytes(b))
        write_json(root/'requests.json',log)
        time.sleep(1)
        return b,headers
    # First catalog GET timed out before receiving bytes in #254. One isolated
    # retry of that exact URL with curl (used by prior verified NPS catalog).
    # No redirects, no further retry, no successful source rerequest.
    log.append({'url':CAT,'method':'GET','recovery_of_failed_catalog_job':159291812836})
    write_json(root/'requests.json',log)
    response=subprocess.run(['curl','--fail','--silent','--show-error','--connect-timeout','15','--max-time','45','--max-filesize','1000000',
        '-A','CapitalSignal public-data acquisition (bounded)',CAT],capture_output=True,check=True,timeout=50)
    raw=response.stdout
    if not 0<len(raw)<=1000000: raise StageError('catalog byte cap')
    log[-1].update(status=200,bytes=len(raw),sha256=sha256_bytes(raw))
    write_json(root/'requests.json',log)
    time.sleep(1)
    # Preserve exact factual catalogue diagnostics even on schema failure,
    # not whole HTML nor contact names/phone strings.
    html=raw.decode('utf-8')
    ds=[]
    for m in re.findall(r'<script\s+type="application/ld\+json">\s*(\{.*?\})\s*</script>',html,re.S):
        c=json.loads(m)
        ds.append({k:c.get(k) for k in ('identifier','alternateName','url','license','isAccessibleForFree','encodingFormat','dateCreated','dateModified','datePublished','variableMeasured','additionalProperty')})
    write_json(root/'catalog-diagnostics.json',{'catalog_sha256':sha256_bytes(raw),'catalog_bytes':len(raw),'descriptors':ds,'row_count_labels':re.findall(r'<strong class="key">전체 행</strong>\s*<div class="value">([0-9,]+)</div>',html),'public_button_calls':re.findall(r"fn_fileDataDown\([^)]{1,200}\)",html)})
    fact=parse_catalog(raw); write_json(root/'catalog-facts.json',fact)
    js,_=fetch(HOST+'/js/biz/datset/script_fileDetail.js',cap=800000)
    s=js.decode('utf-8')
    fragment=s[s.index('fn_fileDataDown: function'):s.index('fn_fileDataDownCb: function')]
    if '/tcs/dss/selectFileDataDownload.do' not in fragment:
        raise StageError('official file button route changed')
    params={'publicDataPk':ID,'publicDataDetailPk':fact['public_data_detail_pk'],'atchFileId':'',
            'fileDetailSn':fact['file_detail_sn'],'publicDataHistSn':fact['public_data_hist_sn'],'publicDataTyCode':'PR0051'}
    uri=HOST+'/tcs/dss/selectFileDataDownload.do'
    meta,_=fetch(uri,url.urlencode(params).encode(),cap=1000000,referer=CAT)
    j=json.loads(meta)
    obj=j.get('fileDataRegistVO',j)
    if 'data' in j and isinstance(j['data'],str):obj=json.loads(j['data'])
    if isinstance(obj,str):obj=json.loads(obj)
    if 'fileDataRegistVO' in obj:obj=obj['fileDataRegistVO']
    aid=obj.get('atchFileId');serial=obj.get('fileDetailSn')
    di=obj.get('dataSetFileDetailInfo') or {}
    name=di.get('dataNm') or di.get('publicDataSj') or obj.get('dataNm')
    if not isinstance(aid,str) or not re.fullmatch(r'FILE_[0-9]+',aid) or str(serial)!='1' or not isinstance(name,str) or '20251231' not in name:
        raise StageError('official button metadata does not establish exact vintage')
    download=HOST+'/cmm/cmm/fileDownload.do?'+url.urlencode({'atchFileId':aid,'fileDetailSn':serial,'dataNm':name})
    raw,headers=fetch(download,referer=CAT)
    if 'text/html' in (headers['content_type'] or '').lower() or not headers['content_disposition']:
        raise StageError('not public downloadable CSV; stop')
    f.write_bytes(raw)
    fact.update(source_url=download,source_bytes=len(raw),source_sha256=sha256_bytes(raw),download_name=name,
                retrieved_at=dt.datetime.now(dt.timezone.utc).isoformat(),requests_count=len(log),
                public_metadata_sha256=sha256_bytes(meta),public_script_sha256=sha256_bytes(js),
                response_content_type=headers['content_type'])
    write_json(p,fact)
    return fact

def numeric(s,maximum=None):
    try:
        n=Decimal(s.strip().replace(',',''))
    except InvalidOperation as e: raise StageError('bad number') from e
    if not n.is_finite() or n<0 or maximum is not None and n>maximum:
        raise StageError('invalid range')
    return n

def parse_csv(raw):
    if not 0<len(raw)<=CAP:raise StageError('byte cap')
    for enc in ('utf-8-sig','cp949'):
        try: content=raw.decode(enc); break
        except UnicodeDecodeError:pass
    else: raise StageError('unrecognized encoding')
    reader=csv.reader(io.StringIO(content,newline=''),strict=True)
    try: header=next(reader)
    except StopIteration as e:raise StageError('empty CSV') from e
    if [compact(x) for x in header]!=COLS:raise StageError('CSV header mismatch: '+repr(header))
    rows=[]
    for line,row in enumerate(reader,2):
        if not row or not any(x.strip() for x in row):continue
        if len(row)!=5 or not row[0].strip().isdigit() or int(row[0].strip())!=len(rows)+1 or not row[1].strip():
            raise StageError('invalid rank or row shape')
        value=numeric(row[2]); classweight=numeric(row[3],100); marketweight=numeric(row[4],100)
        rows.append(dict(rank=int(row[0]),source_csv_line=line,name=row[1],raw_value=row[2],
                         reported_value_krw=format(value*Decimal(100000000),'f'),
                         reported_asset_class_pct=format(classweight,'f'),raw_asset_class_pct=row[3],
                         reported_market_pct=format(marketweight,'f'),raw_market_pct=row[4]))
    if len(rows)!=10:raise StageError('expected 10 source rows')
    if any(Decimal(a['reported_value_krw'])<Decimal(b['reported_value_krw']) for a,b in zip(rows,rows[1:])):
        raise StageError('top-ten rank not in value descending order')
    return rows

def stage(root,output):
    f=json.loads((root/'facts.json').read_text())
    raw=(root/'source.csv').read_bytes(); rows=parse_csv(raw)
    h=sha256_bytes(raw); observed=exact_timestamp(f['retrieved_at'])
    if (f['source_sha256']!=h or f['source_bytes']!=len(raw) or f['portfolio_as_of_date']!=ASOF or
        f['dataset_id']!=ID or f['license_statement']!=LICENSE or f['license_url']!=LIC or
        f['catalog_url']!=CAT or f['expected_rows']!=len(rows) or f['requests_count']!=4 or
        f['source_catalog_title']!=TITLE or not f['source_url'].startswith(HOST+'/cmm/cmm/fileDownload.do?') or
        not ASOF<=f['portal_registered_date']<=f['portal_modified_date']<=observed[:10] or
        f['portal_publication_date']!=f['portal_registered_date']):
        raise StageError('vintage descriptor mismatch')
    did=stable_id('source',SOURCE,ID,ASOF,h)
    common=dict(source_document_id=did,source=SOURCE,portfolio_as_of_date=ASOF,frequency='annual',
                source_vintage_available_from=observed,source_vintage_availability_basis='exact observed CSV byte capture',
                original_public_filing_date=None,latest_position_specific_amendment_date=None)
    doc=dict(**common,source_url=f['source_url'],source_catalog_url=CAT,source_record_id=ID+':'+ASOF,
             raw_source_sha256=h,raw_source_bytes=len(raw),source_sha256=h,source_bytes=len(raw),jurisdiction='KR',
             source_license_url=LIC,source_license_statement=LICENSE,attribution='Government Employees Pension Service / Korea Public Data Portal',
             retrieval_timestamp=observed,portal_registered_date=f['portal_registered_date'],portal_modified_date=f['portal_modified_date'],
             portal_publication_date=f['portal_publication_date'],portal_date_basis='catalog metadata, not exact byte availability or row amendment',
             coverage_type=COVERAGE,source_row_denominator=len(rows),source_coverage_denominator_basis='published ranked rows only',
             marketwide_ownership_denominator=None,source_catalog_sha256=f['catalog_sha256'],
             source_payload_kind='licensed_original_csv',native_currency=None,reported_valuation_currency='KRW')
    holder=dict(entity_observation_id=HOLDER_ID,reported_name=HOLDER,entity_type='institutional_asset_owner',
                source_document_id=did,canonical_entity_id=None,ultimate_parent_id=None,resolution_status='reported_fund_unreconciled')
    secs=[];pos=[];hold=[]; repeated=collections.Counter(x['name'].strip().casefold() for x in rows)
    for r in rows:
        k=r['rank'];sid=stable_id('reported-security',SOURCE,ID,h,k);pid=stable_id('position',SOURCE,ID,h,k)
        reason='reported_name_duplicate_no_class_reconciliation' if repeated[r['name'].strip().casefold()]>1 else 'missing_security_identifier_class_and_scope_reconciliation'
        secs.append(dict(security_id=sid,source_document_id=did,reported_security_name=r['name'],reported_issuer_name=r['name'],
                         reported_isin=None,reported_ticker=None,reported_share_class=None,canonical_security_id=None,resolution_status=reason))
        pos.append(dict(**common,position_id=pid,holder_observation_id=HOLDER_ID,reported_holder_name=HOLDER,
                        reported_manager_observation_id=None,ultimate_parent_id=None,parent_rollup_status='unknown_not_inferred',
                        security_id=sid,reported_security_name=r['name'],reported_issuer_name=r['name'],
                        reported_isin=None,reported_ticker=None,reported_share_class=None,
                        source_row=k,source_csv_line=r['source_csv_line'],shares=None,market_value=r['reported_value_krw'],
                        market_value_currency='KRW',native_currency=None,native_currency_basis='reported KRW valuation only',
                        raw_market_value_hundred_million_krw=r['raw_value'],
                        reported_asset_class_weight_pct=r['reported_asset_class_pct'],reported_asset_class_weight_raw=r['raw_asset_class_pct'],
                        reported_market_weight_pct=r['reported_market_pct'],reported_market_weight_raw=r['raw_market_pct'],
                        reported_holding_pct=None,ownership_denominator_shares=None,pct_portfolio=None,
                        trade_date=None,effective_or_transaction_date=None,coverage_type=COVERAGE,
                        aggregation_eligibility='withheld_pending_identity_scope_and_cross_source_reconciliation'))
        hold.append(dict(source_document_id=did,position_id=pid,security_id=sid,source_row=k,
                         reason=reason,disposition='hold_from_canonical_linkage_and_aggregation'))
    b=finalized_bundle(output,SOURCE,raw,'.csv',doc,pos,[holder],secs,hold,observed)
    m=json.loads((b/'manifest.json').read_text())
    expected={'source.csv':(raw,None)}
    for name,rs in [('source_documents.jsonl',[doc]),('positions.jsonl',pos),('entities.jsonl',[holder]),('securities.jsonl',secs),('quarantine.jsonl',hold)]:
        expected[name]=(''.join(json.dumps(x,ensure_ascii=False,sort_keys=True)+'\n' for x in rs).encode(),len(rs))
    if set(m['files'])!=set(expected) or m['source_sha256']!=h:raise StageError('manifest identity')
    for name,(payload,count) in expected.items():
        a=m['files'][name]
        if (b/name).read_bytes()!=payload or a['sha256']!=sha256_bytes(payload) or a['bytes']!=len(payload) or a['rows']!=count:
            raise StageError('immutable checksum/count mismatch '+name)
    return dict(source=SOURCE,source_sha256=h,source_rows=len(rows),portfolio_as_of_date=ASOF,
                source_vintage_available_from=observed,source_requests=f['requests_count'],source_rows_denominator=10,
                source_valuation_sum_krw=format(sum(Decimal(r['reported_value_krw']) for r in rows),'f'),
                reported_asset_class_weight_sum_pct=format(sum(Decimal(r['reported_asset_class_pct']) for r in rows),'f'),
                canonical_eligible_rows=0,canonical_merge_performed=False,
                counts=m['counts'],manifest_path=str((b/'manifest.json').relative_to(output)),
                manifest_sha256=sha256_bytes((b/'manifest.json').read_bytes()))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=['acquire','stage']);p.add_argument('root',type=pathlib.Path)
    a=p.parse_args()
    if a.mode=='acquire':acquire(a.root)
    else:write_json(a.root/'receipt.json',stage(a.root,a.root/'staged'))
if __name__=='__main__':main()
