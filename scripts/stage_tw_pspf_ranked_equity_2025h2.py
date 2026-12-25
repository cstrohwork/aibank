#!/usr/bin/env python3
"""Taiwan PSPF 2025 H2 official disclosure: three non-additive top-ten weight tables.
This adapter never computes shares, ownership percentages, money or trading dates
from weights. Every security/holding remains quarantined for #53/#75 reconciliation.
"""
from __future__ import annotations
import argparse, datetime as dt, html, json, pathlib, re, subprocess, time
from decimal import Decimal
from international_ownership_stage import StageError, finalized_bundle, stable_id, sha256_bytes

SOURCE='tw_pspf_ranked_domestic_equity'
INDEX='https://www.fund.gov.tw/News.aspx?n=660&sms=11736'
LICENSE='https://www.fund.gov.tw/cp.aspx?n=1820'
PDF="https://ws.fund.gov.tw/Download.ashx?icon=.pdf&n=MTE05bm0Ny0xMuaciOWfuumHkemBi%2BeUqOaDheW9oi5wZGY%3D&u=LzAwMS9VcGxvYWQvOC9yZWxmaWxlLzExNzM2LzIxMDU5L2NmNDFiMjQ4LTRmZDEtNDg0Yi04MTgzLTUyM2FkN2Q4MmZkMi5wZGY%3D"
TITLE='114年7-12月基金運用情形'
ASOF='2025-12-31'
PUBLISHED='2026-02-02'
RECORD='21059:2025-H2'
HOLDER='公務人員退休撫卹基金 (Public Service Pension Fund, Taiwan)'
ATTR='公務人員退休撫卹基金管理局 / Public Service Pension Fund Management Bureau'
COVERAGE='ranked_top_ten_domestic_equity_weights_not_full_portfolio'
# Independent source preview checked before acquisition; this is a verification
# guard, never the origin of output values. New vintages need separately reviewed IDs.
SCOPES={
  'all_reported_domestic_equities':(1,'退撫基金持有前10大國內個股及債券比例','占整體股票投資比例(%)',
   [('台積電','47.23'),('台達電','4.02'),('鴻海','3.61'),('聯發科','2.00'),('日月光投控','1.82'),('奇鋐','1.67'),('中信金','1.54'),('貿聯-KY','1.48'),('金像電','1.45'),('台光電','1.38')]),
  'direct_managed_domestic_equity':(3,'退撫基金自營國內股票持有前10大個股','占自行經營股票投資比例(%)',
   [('台積電','59.72'),('鴻海','3.65'),('台達電','3.49'),('聯發科','2.58'),('中華電','2.02'),('日月光','1.93'),('富邦金','1.49'),('台灣大','1.37'),('第一金','1.31'),('廣達','1.25')]),
  'externally_managed_domestic_equity':(18,'退撫基金國內委託投資之前10大持股','占委託經營股票投資比例(%)',
   [('台積電','35.25'),('台達電','4.54'),('鴻海','3.57'),('奇鋐','3.28'),('貿聯-KY','2.91'),('金像電','2.85'),('台光電','2.70'),('智邦','2.14'),('中信金','1.88'),('旺矽','1.77')]),
}
MAX=6_000_000

def writej(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+'\n',encoding='utf-8')

def compact(t):
    return re.sub(r'\s+','', t).replace('（','(').replace('）',')').replace('％','%')

def plain(b):
    return compact(html.unescape(re.sub(r'<[^>]+>',' ',b.decode('utf-8','strict'))))

def acquire(root):
    root.mkdir(parents=True,exist_ok=True)
    p=root/'facts.json'; f=root/'source.pdf'; logp=root/'requests.json'
    if p.exists() or f.exists() or logp.exists():
        if p.exists() and f.exists() and json.loads(p.read_text())['source_sha256']==sha256_bytes(f.read_bytes()):
            return
        raise StageError('incomplete acquisition; hold; no automatic re-request')
    # Catalog exact report URL/date verified independently via official indexed report list.
    log=[{'url':LICENSE,'method':'GET','prior_run_id':51860935406,'curl_exit':35,'status':None,'bytes':None,'sha256':None,'transport_result':'TLS handshake failed; no retained response; never retried'}]
    writej(logp,log)
    def fetch(uri,cap):
        if uri != PDF or len(log)>=2: raise StageError('request budget or unapproved URL')
        log.append({'url':uri,'method':'GET'});writej(logp,log)
        # No redirects, retries, cookies, credentials or broad crawling.
        r=subprocess.run(['curl','--fail','--silent','--show-error','--connect-timeout','15','--max-time','45',
          '--max-filesize',str(cap),'-A','CapitalSignal public-data acquisition (bounded)',uri],
          capture_output=True,check=True,timeout=50)
        b=r.stdout
        if not 0<len(b)<=cap: raise StageError('response byte cap')
        log[-1].update(status=200,bytes=len(b),sha256=sha256_bytes(b));writej(logp,log)
        time.sleep(1)
        return b
    # Separate same-day public official indexed license review confirms the grant;
    # prior source-stage r28 retained successful HTTP200 license digest, not current bytes.
    raw=fetch(PDF,MAX)
    if not raw.startswith(b'%PDF-'):raise StageError('not official PDF bytes; stop')
    f.write_bytes(raw)
    obs=dt.datetime.now(dt.timezone.utc).isoformat()
    writej(p,{'source_url':PDF,'source_sha256':sha256_bytes(raw),'source_bytes':len(raw),'source_record_id':RECORD,
      'index_url':INDEX,'index_verification_basis':'official public semiannual list independently viewed 2026-12-25; exact report direct link and posting date; catalog bytes not downloaded by runner','license_url':LICENSE,'license_sha256':None,'license_verification_basis':'publisher official /cp.aspx?n=1820 independently opened 2026-12-25: commercial derivative products/services allowed with attribution, exceptions preserved; r28 prior raw license success 5753a29549f2492340832e5c5e92d5e875c2f2defc35d7b60df1075be1350b8a; current runner TLS failure, no repeat GET',
      'source_title':TITLE,'portfolio_as_of_date':ASOF,'publication_date':PUBLISHED,
      'license_statement':'Taiwan Open Government Data License v1.0; attribution required; source exceptions apply',
      'retrieved_at':obs,'request_count':len(log)})

def parse_page(text,scope):
    page,title,weight_label,expected=SCOPES[scope]
    cp=compact(text)
    basis_verified=(weight_label in cp or page==1 and '占整體股票' in cp and '投資比例(%)' in cp and '占整體債券' in cp and cp.count('投資比例(%)')>=2 or page in (3,18) and weight_label.split('投資比例')[0] in cp and '投資比例(%)' in cp)
    if title not in cp or '114年12月31日' not in cp or not basis_verified:
        raise StageError('table title, date or weight basis mismatch: '+scope)
    # First table has the bond column pair too; second and third are equity only.
    # A separate lexical count and exact primary-value cross-check prevents
    # accidentally interpreting bond weights or table text as equity facts.
    name=r'([\u3400-\u9fff][\u3400-\u9fffA-Za-z0-9\- \t]*?)'
    val=r'(\d{1,3}\.\d{2})'
    if page==1: pattern=r'^\s*'+name+r'\s+'+val+r'\s+([\u3400-\u9fff][\u3400-\u9fff \t]*?)\s+'+val+r'\s*$'
    elif page==18:pattern=r'^\s*([0-9]{1,2})\s+'+name+r'\s+'+val+r'\s*$'
    else:pattern=r'^\s*'+name+r'\s+'+val+r'\s*$'
    rows=[]
    for line in text.splitlines():
        m=re.fullmatch(pattern,line)
        if not m:continue
        a=m.groups()
        if page==18:
            if int(a[0])!=len(rows)+1:raise StageError('rank mismatch')
            security,pct=compact(a[1]),a[2]
        else:security,pct=compact(a[0]),a[1]
        if not Decimal('0')<Decimal(pct)<=100:raise StageError('bad weight')
        rows.append((security,pct))
    if rows!=expected:raise StageError('source verification failed for '+scope+': '+repr(rows))
    return rows

def extract(root,pdf):
    result={}
    for scope,(page,*_) in SCOPES.items():
        p=subprocess.run(['pdftotext','-f',str(page),'-l',str(page),'-layout','-enc','UTF-8',str(pdf),'-'],
                         capture_output=True,text=True,encoding='utf-8',check=True,timeout=30)
        (root/f'page-{page}.txt').write_text(p.stdout,encoding='utf-8')
        result[scope]=parse_page(p.stdout,scope)
    return result

def stage(root):
    f=json.loads((root/'facts.json').read_text());raw=(root/'source.pdf').read_bytes()
    h=sha256_bytes(raw);obs=dt.datetime.fromisoformat(f['retrieved_at'])
    if not obs.tzinfo or f['source_sha256']!=h or f['source_bytes']!=len(raw) or f['source_record_id']!=RECORD or f['source_url']!=PDF or f['index_url']!=INDEX or f['license_url']!=LICENSE or f['portfolio_as_of_date']!=ASOF or f['publication_date']!=PUBLISHED or f['request_count']!=2 or obs.date()<dt.date.fromisoformat(PUBLISHED):
        raise StageError('acquisition facts/date mismatch')
    observed=obs.astimezone(dt.timezone.utc).isoformat()
    groups=extract(root,root/'source.pdf')
    did=stable_id('source',SOURCE,RECORD,h)
    hid=stable_id('reported-entity',SOURCE,'public-service-pension-fund')
    common=dict(source_document_id=did,source=SOURCE,portfolio_as_of_date=ASOF,
                original_public_filing_date=None,source_document_publication_date=PUBLISHED,latest_position_specific_amendment_date=None,
                source_vintage_available_from=observed,source_vintage_availability_basis='observed exact PDF byte capture',
                frequency='semiannual')
    doc=dict(**common,source_url=PDF,source_catalog_url=INDEX,source_catalog_sha256=None,source_catalog_verification_basis=f['index_verification_basis'],
             source_record_id=RECORD,source_sha256=h,source_bytes=len(raw),jurisdiction='TW',source_license_url=LICENSE,
             source_license_statement=f['license_statement'],license_page_sha256=f['license_sha256'],source_license_verification_basis=f['license_verification_basis'],attribution=ATTR,
             retrieval_timestamp=observed,source_document_publication_date_basis='publisher official semiannual report list posting date, not trade or exact byte availability',
             coverage_type=COVERAGE,source_row_denominator=30,source_coverage_denominator_basis='three top-ten tables, three overlapping scopes, 10 rows each; nonadditive',
             source_scope_denominators={k:10 for k in groups},marketwide_ownership_denominator=None,
             native_currency=None,source_payload_kind='licensed_original_pdf',
             limitations=['Only domestic top-ten weights; not a census. All-fund, direct and externally managed scopes overlap; never sum or roll up.',
             'Names only; no share class or ticker/ISIN supplied, no canonical identity or holdings calculation. No bonds, disposals or management fees staged.'])
    ent=[dict(entity_observation_id=hid,reported_name=HOLDER,entity_type='institutional_asset_owner',
              source_document_id=did,canonical_entity_id=None,ultimate_parent_id=None,resolution_status='reported_fund_unreconciled')]
    securities=[];positions=[];holds=[]
    for scope,rows in groups.items():
        page,title,basis,_=SCOPES[scope]
        for rank,(name,pct) in enumerate(rows,1):
            sid=stable_id('reported-security',SOURCE,RECORD,h,scope,rank)
            pid=stable_id('position',SOURCE,RECORD,h,scope,rank)
            reason='missing_class_identifier_and_overlapping_portfolio_scope_unreconciled'
            security=dict(security_id=sid,source_document_id=did,reported_security_name=name,reported_issuer_name=name,
                          reported_isin=None,reported_ticker=None,reported_share_class=None,canonical_security_id=None,resolution_status=reason)
            securities.append(security)
            row=rank+(0 if page==1 else 10 if page==3 else 20)
            positions.append(dict(**common,position_id=pid,source_record_id=RECORD+':'+str(page)+':'+str(rank),source_row=row,
             source_pdf_page=page,source_rank=rank,reported_holder_name=HOLDER,holder_observation_id=hid,security_id=sid,
             reported_security_name=name,reported_issuer_name=name,reported_isin=None,reported_ticker=None,reported_share_class=None,
             portfolio_scope=scope,portfolio_scope_id=stable_id('scope',SOURCE,scope),reported_weight_denominator=basis,
             reported_asset_class_weight_pct=pct,reported_holding_pct=None,pct_portfolio=None,reported_manager_observation_id=None,
             ultimate_parent_id=None,parent_rollup_status='unknown_not_inferred',shares=None,market_value=None,market_value_currency=None,
             native_currency=None,native_currency_basis='not reported in weight tables',ownership_denominator_shares=None,trade_date=None,
             effective_or_transaction_date=None,coverage_type=COVERAGE,aggregation_eligibility='withheld_pending_identity_scope_and_cross_source_reconciliation'))
            holds.append(dict(source_document_id=did,position_id=pid,security_id=sid,source_row=row,portfolio_scope=scope,reason=reason,
                              disposition='hold_from_canonical_linkage_and_aggregation'))
    out=root/'staged';b=finalized_bundle(out,SOURCE,raw,'.pdf',doc,positions,ent,securities,holds,observed)
    m=json.loads((b/'manifest.json').read_text())
    expected={'source.pdf':(raw,None)}
    for name,rows in [('source_documents.jsonl',[doc]),('positions.jsonl',positions),('entities.jsonl',ent),('securities.jsonl',securities),('quarantine.jsonl',holds)]:
        expected[name]=(''.join(json.dumps(x,ensure_ascii=False,sort_keys=True)+'\n' for x in rows).encode(),len(rows))
    if set(m['files'])!=set(expected) or m['source_sha256']!=h:raise StageError('manifest inventory mismatch')
    for name,(payload,count) in expected.items():
        a=m['files'][name]
        if (b/name).read_bytes()!=payload or a['sha256']!=sha256_bytes(payload) or a['bytes']!=len(payload) or a['rows']!=count:
            raise StageError('immutable output digest/count mismatch '+name)
    receipt=dict(source=SOURCE,source_sha256=h,source_bytes=len(raw),portfolio_as_of_date=ASOF,original_public_filing_date=None,source_document_publication_date=PUBLISHED,
     latest_position_specific_amendment_date=None,source_vintage_available_from=observed,source_requests=2,source_rows=30,
     source_scope_denominators={k:10 for k in groups},distinct_reported_names=len(set(n for rows in groups.values() for n,_ in rows)),
     source_scope_weight_sum_pct={k:format(sum(Decimal(p) for _,p in rows),'f') for k,rows in groups.items()},
     counts=m['counts'],canonical_eligible_rows=0,canonical_merge_performed=False,manifest_path=str((b/'manifest.json').relative_to(out)),
     manifest_sha256=sha256_bytes((b/'manifest.json').read_bytes()))
    writej(root/'receipt.json',receipt)
    print(json.dumps(receipt,ensure_ascii=False,sort_keys=True))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('acquire','stage'));p.add_argument('root',type=pathlib.Path)
    a=p.parse_args()
    (acquire if a.mode=='acquire' else stage)(a.root)

