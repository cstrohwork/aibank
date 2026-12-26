#!/usr/bin/env python3
"""Exactly one new NZSF direct-equity workbook (2025H1); source-only and fail closed.

No account or redirects, no old source retrieval, no canonical writes.
First direct terms and index validation, then one anonymous workbook request.
Only a factual extract (no GICS classifications or original workbook) is retained.
"""
from __future__ import annotations
import argparse,json,re,time,urllib.request,urllib.error,hashlib,tempfile
from pathlib import Path
from datetime import datetime,timezone
from html.parser import HTMLParser
from stage_nzsf_r41 import (INDEX,TERMS,MAX_WORKBOOK_BYTES,StageError,
    check_workbook,read_xlsx_rows,parse_tables,stage,sha256_bytes)

ASOF='2025-06-30'
UPLOADED='2025-10-22'
HOST='https://www.nzsuperfund.nz'
PATH='/assets/Disclosures/Portfolio-Disclosures/June-25-Portfolio-Disclosures_for-Web.xlsx'
URL=HOST+PATH
MAX_PAGE=2*1024*1024
BUDGET=3
def now(): return datetime.now(timezone.utc).isoformat()
def emit(path,obj): path.write_text(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
class Text(HTMLParser):
    def __init__(self): super().__init__();self.parts=[];self.href=None;self.uploads=[]
    def handle_starttag(self,tag,attrs):
        if tag=='a' and dict(attrs).get('href')==PATH and 'download' in dict(attrs):
            self.href=PATH; self.parts=[]
    def handle_endtag(self,tag):
        if tag=='a' and self.href:
            t=' '.join(self.parts);self.uploads.extend(re.findall(r'Uploaded:\s*(\d{1,2} [A-Za-z]+ \d{4})',t))
            self.href=None
    def handle_data(self,data):
        self.parts.append(data)
def check_license(raw):
    p=Text();p.feed(raw.decode('utf-8'))
    s=' '.join(' '.join(p.parts).split()).casefold()
    # Terms are a prerequisite, not an inferred override of third-party rights.
    for x in ('reproduce this copyright material free of charge without further permission',
              'reproduce the material accurately','derogatory manner or a misleading context',
              'acknowledge the source and copyright status','copyright of a third party'):
        if x not in s: raise StageError('publisher terms grant absent or changed')
def check_index(raw):
    p=Text();p.feed(raw.decode('utf-8'))
    if len(p.uploads)!=1 or datetime.strptime(p.uploads[0],'%d %B %Y').date().isoformat()!=UPLOADED:
        raise StageError('unique exact dated index download not verified')
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None
def get(url,cap,receipt):
    if url not in (INDEX,TERMS,URL) or len(receipt['requests'])>=BUDGET:
        raise StageError('source budget or URL denied')
    q={'url':url,'requested_at':now(),'http_status':None,'bytes':0}
    receipt['requests'].append(q)
    try:
        req=urllib.request.Request(url,headers={'User-Agent':'CapitalSignal public-source verification/1.0 (single historical workbook)'})
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=30) as r:
            q['http_status']=r.status
            if r.status!=200:raise StageError('unexpected HTTP status')
            b=r.read(cap+1)
        if not b or len(b)>cap: raise StageError('source bytes absent or exceeding limit')
        q.update(bytes=len(b),sha256=sha256_bytes(b),retrieved_at=now())
        return b
    except urllib.error.HTTPError as ex:q['http_status']=ex.code;raise
def run(out):
    out.mkdir(parents=True,exist_ok=True)
    receipt={'source':'nz_super_fund_direct_equities','portfolio_as_of_date':ASOF,'reported_index_upload_date':UPLOADED,
       'source_url':URL,'source_license_url':TERMS,'source_index_url':INDEX,'source_requests':0,'max_source_requests':BUDGET,
       'requests':[],'canonical_eligible':0,'canonical_merge_performed':False,'marketwide_ownership_denominator':None,
       'source_documents':0,'position_observations':0,'raw_payload_redistributed':False,'status':'failure','started_at':now()}
    started=time.monotonic()
    try:
        terms=get(TERMS,MAX_PAGE,receipt);check_license(terms)
        idx=get(INDEX,MAX_PAGE,receipt);check_index(idx)
        time.sleep(2)
        raw=get(URL,MAX_WORKBOOK_BYTES,receipt)
        with tempfile.TemporaryDirectory() as scratch:
            root=Path(scratch);path=root/'workbook.xlsx';path.write_bytes(raw)
            _,modified=check_workbook(path)
            descriptor={'portfolio_as_of_date':ASOF,'source_url':URL,'original_workbook_sha256':sha256_bytes(raw),
                'original_workbook_bytes':len(raw),'retrieved_at':receipt['requests'][-1]['retrieved_at'],
                'source_index_sha256':sha256_bytes(idx),'source_license_sha256':sha256_bytes(terms),
                'reported_index_upload_date':UPLOADED}
            records=list(read_xlsx_rows(path))
            # Preserve only approved factual fields; no actual classification column,
            # source workbook metadata (except mtime), logos, or unrelated worksheets.
            redacted=[]
            for sheet,row,v in records:
                if sheet=='Global Equities':
                    x=(v+['']*6)[:5];x.append('GICSIndustry Descr' if row==6 and len(v)>5 and v[5]=='GICSIndustry Descr' else '')
                    redacted.append([sheet,row,x])
                if sheet=='NZ Equities':redacted.append([sheet,row,(v+['']*7)[:7]])
            # Selected table and term metadata for exact same-raw diagnosis; public
            # position facts only, no other workbook tabs or private author data.
            emit(out/'redacted_table_capture.json',{'descriptor':descriptor,'workbook_metadata_modified_at':modified,'cells':redacted})
            t=parse_tables(records,ASOF)
            descriptor.update(expected_global_rows=len(t['global_rows']),expected_nz_subset_rows=len(t['nz_subset_rows']),
               expected_global_total_nzd=t['global_grand_total']['value_nzd'])
            emit(out/'descriptor.json',descriptor)
            _,r=stage(path,out/'staged',descriptor)
            _,r2=stage(path,root/'replay',descriptor)
            if r!=r2:raise StageError('fresh replay receipt changed')
            fs=[f for f in (out/'staged').rglob('*') if f.is_file()]
            if not fs or any(f.read_bytes()!=(root/'replay'/f.relative_to(out/'staged')).read_bytes() for f in fs):
                raise StageError('fresh replay bytes changed')
            _,r3=stage(path,out/'staged',descriptor)
            if r3!=r:raise StageError('same-root replay receipt changed')
            receipt.update(status='verified_source_factual_stage_only',source_documents=1,
                position_observations=r['source_global_row_denominator'],source_manifest_checks=len(fs)-1,
                independent_raw_replay_files=len(fs),result=r,valuation_currency='NZD',native_currency=None,
                source_denominator_scope='global direct listed-equity rows in this one actual dated workbook',
                issuer_test_missing_is_unavailable_not_zero=True)
    except Exception as e:
        receipt['error_type']=type(e).__name__
        receipt['error']=str(e)[:250]
    finally:
        receipt['completed_at']=now();receipt['source_requests']=len(receipt['requests'])
        receipt['elapsed_seconds']=round(time.monotonic()-started,3)
        emit(out/'receipt.json',receipt)
        print(json.dumps(receipt,ensure_ascii=False,sort_keys=True))
    if receipt['status']=='failure':raise SystemExit(2)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);run(p.parse_args().output)
