#!/usr/bin/env python3
"""Bounded three issuer-published Taiwan BLF 2024-H1 disclosure PDFs.
Twelve distinct reported fund/scope ranked-weight tables are not additive. No
security/class identity, ordinary shares, trade date, native currency or market
ownership inferred. #75 owns canonical storage/release.
"""
from __future__ import annotations
import argparse, datetime as dt, html, json, pathlib, re, subprocess, time, unicodedata, xml.etree.ElementTree as ET
from decimal import Decimal
from international_ownership_stage import StageError, finalized_bundle, stable_id, sha256_bytes
SOURCE='tw_blf_ranked_domestic_equity'
LICENSE='https://www.blf.gov.tw/49487/49491/89561/post'
ASOF='2024-06-30'
PUBLISHED='2024-08-01'
ATTR='勞動部勞動基金運用局 / Taiwan Ministry of Labor, Bureau of Labor Funds'
COVERAGE='ranked_top_ten_equity_weights_not_full_portfolio'
DOCS={
  "retirement": {
    "index": "https://www.blf.gov.tw/49200/49255/49261/49269/49275/lpsimplelist",
    "url": "https://www.blf.gov.tw/media/vaql4omq/113%E5%B9%B4%E4%B8%8A%E5%8D%8A%E5%B9%B4-%E5%8B%9E%E5%B7%A5%E9%80%80%E4%BC%91%E5%9F%BA%E9%87%91.pdf?mediaDL=true",
    "record": "vaql4omq:2024-H1"
  },
  "insurance": {
    "index": "https://www.blf.gov.tw/49200/49255/49281/49285/49291/lpsimplelist",
    "url": "https://www.blf.gov.tw/media/0hbeqfqd/113%E5%B9%B4%E4%B8%8A%E5%8D%8A%E5%B9%B4-%E5%8B%9E%E5%B7%A5%E4%BF%9D%E9%9A%AA%E5%9F%BA%E9%87%91.pdf?mediaDL=true",
    "record": "0hbeqfqd:2024-H1"
  },
  "npif": {
    "index": "https://www.blf.gov.tw/49200/49255/49323/49327/49333/lpsimplelist",
    "url": "https://www.blf.gov.tw/media/rzokgoo0/113%E5%B9%B4%E4%B8%8A%E5%8D%8A%E5%B9%B4-%E5%9C%8B%E6%B0%91%E5%B9%B4%E9%87%91%E4%BF%9D%E9%9A%AA%E5%9F%BA%E9%87%91.pdf?mediaDL=true",
    "record": "rzokgoo0:2024-H1"
  }
}
HOLDERS={'new':'新制勞工退休基金','old':'舊制勞工退休基金','insurance':'勞工保險基金','npif':'國民年金保險基金'}
BASIS='占全部股票投資比率(%)'
# The independently opened official PDF preview supplies only a comparison
# guard. Emitted values are from acquired PDF bytes and verified page text.
N={
 'tsmc':'台灣積體電路製造股份有限公司','delta':'台達電子工業股份有限公司',
 'mediatek':'聯發科技股份有限公司','honhai':'鴻海精密工業股份有限公司',
 'ase':'日月光投資控股股份有限公司','fubon':'富邦金融控股股份有限公司',
 'cathay':'國泰金融控股股份有限公司','cht':'中華電信股份有限公司',
 'unimicron':'欣興電子股份有限公司','quanta':'廣達電腦股份有限公司',
 'emc':'台光電子材料股份有限公司','avc':'奇鋐科技股份有限公司',
 'chpt':'旺矽科技股份有限公司','accton':'智邦科技股份有限公司',
 'kingyuan':'京元電子股份有限公司','kingley':'川湖科技股份有限公司',
 'chroma':'致茂電子股份有限公司','gold':'金像電子股份有限公司',
 'ctbc':'中國信託金融控股股份有限公司','advantech':'研華股份有限公司',
 'jentech':"健策精密工業股份有限公司",
 'mega':"兆豐金融控股股份有限公司",
 'twmobile':"台灣大哥大股份有限公司",
 'unipresident':"統一企業股份有限公司",
 'esun':"玉山金融控股股份有限公司",
 'bizlink':"貿聯控股股份有限公司",
 'bizlinkalt':"貿聯控股(BizLink Holding Inc.)",
 'wiwynn':"緯穎科技服務股份有限公司",
 'wistron':"緯創資通股份有限公司",'chiah':'嘉澤端子工業股份有限公司','alchip':'世芯電子股份有限公司','asustek':'華碩電腦股份有限公司','largan':'大立光電股份有限公司','aspeed':'信驊科技股份有限公司','ememory':'力旺電子股份有限公司','asmedia':'祥碩科技股份有限公司'
}
def expected(s):
    return [(compact(N[k]),v) for k,v in (item.split(':') for item in s.split())]
# doc -> page (printed page, 1-indexed PDF page) -> holder, non-additive scope, heading, exact preview
TABLES={
  "retirement": [
    [
      1,
      "new",
      "all_reported_equity",
      "前十大持股及債券",
      "tsmc:29.07 honhai:6.27 mediatek:4.21 quanta:3.59 delta:3.43 fubon:2.55 avc:2.29 cathay:1.92 cht:1.85 ctbc:1.55"
    ],
    [
      2,
      "old",
      "all_reported_equity",
      "前十大持股及債券",
      "tsmc:36.60 delta:4.55 mediatek:3.64 cht:3.64 honhai:3.36 fubon:3.07 quanta:2.90 unipresident:2.68 mega:2.30 twmobile:1.99"
    ],
    [
      3,
      "new",
      "direct_managed_equity",
      "自營前十大持股及債券",
      "tsmc:46.88 honhai:7.19 delta:4.39 mediatek:3.97 fubon:3.72 cathay:3.71 cht:3.44 mega:1.93 twmobile:1.92 quanta:1.81"
    ],
    [
      4,
      "old",
      "direct_managed_equity",
      "自營前十大持股及債券",
      "tsmc:46.25 delta:5.39 cht:5.18 fubon:3.92 unipresident:3.35 mediatek:3.28 mega:3.14 quanta:2.88 twmobile:2.85 honhai:2.70"
    ],
    [
      5,
      "new",
      "outsourced_domestic_equity",
      "委外投資前十大持股",
      "tsmc:18.11 honhai:5.70 quanta:4.69 mediatek:4.36 avc:3.70 delta:2.84 fubon:1.84 emc:1.76 ctbc:1.75 jentech:1.33"
    ],
    [
      6,
      "old",
      "outsourced_domestic_equity",
      "委外投資十大持股",
      "tsmc:16.97 avc:5.47 honhai:4.69 quanta:4.64 mediatek:3.49 delta:3.35 jentech:2.73 aspeed:2.28 chiah:2.20 ememory:2.14"
    ]
  ],
  "insurance": [
    [
      1,
      "insurance",
      "all_reported_equity",
      "前十大持股及債券",
      "tsmc:42.11 honhai:6.59 delta:5.04 cht:4.43 fubon:3.60 cathay:3.30 quanta:2.54 mediatek:2.48 mega:1.89 twmobile:1.78"
    ],
    [
      2,
      "insurance",
      "direct_managed_equity",
      "自營前十大持股及債券",
      "tsmc:44.96 honhai:6.74 delta:5.27 cht:4.91 fubon:3.88 cathay:3.66 mediatek:2.30 quanta:2.23 mega:2.09 twmobile:1.98"
    ],
    [
      3,
      "insurance",
      "outsourced_domestic_equity",
      "委外投資之前十大持股",
      "tsmc:16.00 quanta:5.37 honhai:5.30 avc:4.37 mediatek:4.21 delta:2.99 emc:2.49 asmedia:1.84 largan:1.77 ememory:1.72"
    ]
  ],
  "npif": [
    [
      1,
      "npif",
      "all_reported_equity",
      "前十大持股及債券",
      "tsmc:32.95 honhai:6.63 delta:4.99 fubon:3.48 cht:3.39 cathay:3.29 quanta:3.16 mediatek:2.74 mega:1.79 twmobile:1.75"
    ],
    [
      2,
      "npif",
      "direct_managed_equity",
      "自營前十大持股及債券",
      "tsmc:38.25 honhai:8.05 delta:5.36 cht:4.33 fubon:4.17 cathay:4.14 quanta:2.58 mediatek:2.49 mega:2.24 twmobile:2.16"
    ],
    [
      7,
      "npif",
      "outsourced_domestic_equity",
      "國內委外投資之前十大持股",
      "tsmc:13.77 quanta:5.26 mediatek:3.67 delta:3.62 avc:2.92 unipresident:2.60 wistron:2.47 emc:2.35 wiwynn:2.09 kingley:2.03"
    ]
  ]
}
def writej(p,x):
    p.write_text(json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2)+'\n',encoding='utf-8')
def compact(t):
    return re.sub(r'\s+','',unicodedata.normalize('NFKC',t))
def clean_name(t):
    return ' '.join(t.split()) if 'BizLink' in t else re.sub(r'\s+','',t)
def parse_page(text,spec,equity_text=None):
    page,holder,scope,title,guard=spec
    cp=compact(text)
    combined=scope!='outsourced_domestic_equity'
    # Preserve entire raw-layout page as evidence. A separate, geometry-limited
    # extraction removes the adjacent bonds column in the 2024H1 edition only.
    basis_ok = BASIS in cp or (combined and '占全部股票' in cp and '占全部債券' in cp and '十大個股' in cp and '十大債券' in cp and cp.count('投資比率(%)')==2) or (not combined and '占全部股票十大個股投資比率(%)' in cp)
    if HOLDERS[holder] not in cp or compact(title) not in cp or '113年6月30日' not in cp or not basis_ok or '不含ETF' not in cp or '受益憑證' not in cp:
        raise StageError('page/holder/date/weight basis/exclusion mismatch '+str(page)+' '+repr(cp[:350]))
    if combined and ('十大債券' not in cp or '占全部債券' not in cp or equity_text is None):
        raise StageError('combined table requires separate verified left column')
    if scope=='all_reported_equity' and ('自營前十大持股' in cp or '委外投資' in cp):
        raise StageError('wrong total scope')
    if scope=='outsourced_domestic_equity' and '十大債券' in cp:
        raise StageError('unexpected combined table')
    body=equity_text if combined else text
    lines=[compact(line) for line in body.splitlines() if line.strip()]
    # Extract exactly ten numeric equity rows, never bond weights. The exact
    # public preview is a guard only. All emitted names/values come from
    # extracted source bytes. For split names, accept only immediately adjacent
    # source characters that reconstruct the previewed literal name.
    expected_rows=expected(guard)
    rows=[]
    seen=set()
    namechars=r'[\u3400-\u9fff\uf900-\ufaffA-Za-z().]+'
    for i,line in enumerate(lines):
        m=re.fullmatch('('+namechars+r')?(\d{1,3}\.\d{2})',line)
        if not m:
            # Date note, page titles and header aren't decimal equity rows.
            if re.search(r'\d{1,3}\.\d{2}(?!\d)',line) and '資料時間' not in line:
                raise StageError('unrecognized numeric equity layout '+repr(line)+' '+str(page))
            continue
        name,pct=m.groups(); name=name or ''
        if len(rows)>=10:raise StageError('extra equity row')
        target,_=expected_rows[len(rows)]
        if name!=target:
            # Adjacent fragments only, exact preview literal; both fragments
            # are observed PDF text rather than a reconstructed identifier.
            pre=lines[i-1] if i>0 and i-1 not in seen and re.fullmatch(namechars,lines[i-1]) else ''
            post=lines[i+1] if i+1<len(lines) and i+1 not in seen and re.fullmatch(namechars,lines[i+1]) else ''
            candidates=[(pre+name,[i-1]),(name+post,[i+1]),(pre+name+post,[i-1,i+1])]
            matching=[(n,idx) for n,idx in candidates if n==target and all(0<=k<len(lines) for k in idx)]
            if not matching:raise StageError('unmatched adjacent name '+repr((pre,name,post,pct)))
            name,idx=matching[0];seen.update(idx)
        if not Decimal(0)<Decimal(pct)<=100:raise StageError('bad reported weight')
        rows.append((name,pct));seen.add(i)
    if rows!=expected_rows:
        raise StageError('independent table preview mismatch '+str(page)+' '+repr(rows))
    return rows
def extract_equity(pdf,page):
    # Exactly twenty two-decimal words form two value columns. Derive a crop
    # bound from their PDF coordinates rather than assuming a paper midpoint
    # (retirement layouts overlap that midpoint; NPIF page 1 exceeds it).
    xml=subprocess.run(['pdftotext','-f',str(page),'-l',str(page),'-bbox',str(pdf),'-'],capture_output=True,check=True,timeout=30).stdout
    root=ET.fromstring(xml)
    ns={'n':'http://www.w3.org/1999/xhtml'}
    nodes=root.findall('.//n:word',ns)
    nums=sorted([(w.text,float(w.get('xMin')),float(w.get('xMax')),float(w.get('yMin'))) for w in nodes if re.fullmatch(r'\d{1,3}\.\d{2}',w.text or '')],key=lambda r:r[1])
    if len(nums)!=20:raise StageError('expected 20 equity and debt value cells')
    left,right=sorted(nums[:10],key=lambda x:x[3]),sorted(nums[10:],key=lambda x:x[3])
    if max(x[2] for x in left)+40>=min(x[1] for x in right) or max(x[1] for x in left)-min(x[1] for x in left)>15 or max(x[1] for x in right)-min(x[1] for x in right)>15 or any(abs(l[3]-r[3])>10 for l,r in zip(left,right)):
        raise StageError('equity/debt coordinate columns unverified')
    width=int(max(x[2] for x in left)+3)
    y=int(min(x[3] for x in left)-20)
    height=int(max(x[3] for x in left)-y+40)
    if not (100<=width<=1000 and y>=0 and 200<=height<=1000):raise StageError('page geometry out of bound')
    cropped=subprocess.run(['pdftotext','-f',str(page),'-l',str(page),'-layout','-r','72','-x','0','-y',str(y),'-W',str(width),'-H',str(height),'-enc','UTF-8',str(pdf),'-'],capture_output=True,text=True,encoding='utf-8',check=True,timeout=30).stdout
    if re.findall(r'(?<!\d)\d{1,3}\.\d{2}(?!\d)',cropped)!=[n[0] for n in left]:raise StageError('crop values differ from actual bounding boxes')
    return cropped
def acquire(root):
    root.mkdir(parents=True,exist_ok=True); lp=root/'requests.json'
    if lp.exists():
        log=json.loads(lp.read_text())
        if len(log)==4 and all((root/f'{d}.pdf').exists() and (root/f'{d}-facts.json').exists() and sha256_bytes((root/f'{d}.pdf').read_bytes())==json.loads((root/f'{d}-facts.json').read_text())['source_sha256'] for d in DOCS):
            return
        raise StageError('existing incomplete request ledger: preserve; no automatic repeated acquisition')
    log=[]; writej(lp,log)
    def fetch(uri,cap):
        if uri not in [LICENSE]+[d['url'] for d in DOCS.values()] or len(log)>=4:raise StageError('request budget/allowlist')
        entry=dict(url=uri,method='GET');log.append(entry);writej(lp,log)
        p=subprocess.run(['curl','--fail','--silent','--show-error','--connect-timeout','12','--max-time','45','--max-filesize',str(cap),'-A','CapitalSignal public-data acquisition (bounded)',uri],capture_output=True,check=False,timeout=50)
        entry.update(curl_exit=p.returncode,bytes=len(p.stdout),sha256=sha256_bytes(p.stdout));writej(lp,log)
        if p.returncode or not 0<len(p.stdout)<=cap:raise StageError('source GET failed or exceeded bound: '+p.stderr.decode(errors='replace')[:300])
        entry['http_status']=200;writej(lp,log);time.sleep(1);return p.stdout
    lic=fetch(LICENSE,1_000_000)
    lt=compact(html.unescape(re.sub(r'<[^>]+>',' ',lic.decode('utf-8','strict'))))
    if not all(x in lt for x in ('勞動基金運用局網站上刊載之所有資料與素材','政府資料開放授權條款-第1版','開發各種產品或服務','應註明出處')):
        raise StageError('publisher open-licence grant not confirmed')
    (root/'license.html').write_bytes(lic)
    for k,d in DOCS.items():
        raw=fetch(d['url'],12*1024*1024)
        if not raw.startswith(b'%PDF-'):raise StageError('not PDF; stop')
        (root/f'{k}.pdf').write_bytes(raw)
        writej(root/f'{k}-facts.json',dict(source_record_id=d['record'],source_url=d['url'],source_catalog_url=d['index'],source_sha256=sha256_bytes(raw),source_bytes=len(raw),license_page_sha256=sha256_bytes(lic),license_url=LICENSE,retrieved_at=dt.datetime.now(dt.timezone.utc).isoformat(),portfolio_as_of_date=ASOF,source_document_publication_date=PUBLISHED))
def stage(root):
    out=root/'staged';receipts=[]
    for key,d in DOCS.items():
        pdf=root/f'{key}.pdf'; f=json.loads((root/f'{key}-facts.json').read_text());raw=pdf.read_bytes();h=sha256_bytes(raw)
        obs=dt.datetime.fromisoformat(f['retrieved_at'])
        if f['source_sha256']!=h or f['source_bytes']!=len(raw) or f['source_url']!=d['url'] or f['source_catalog_url']!=d['index'] or f['source_record_id']!=d['record'] or f['license_url']!=LICENSE or f['portfolio_as_of_date']!=ASOF or f['source_document_publication_date']!=PUBLISHED or not obs.tzinfo or obs.date()<dt.date.fromisoformat(PUBLISHED):
            raise StageError('acquisition date/bytes/identity mismatch')
        observed=obs.astimezone(dt.timezone.utc).isoformat()
        did=stable_id('source',SOURCE,d['record'],h)
        common=dict(source_document_id=did,source=SOURCE,portfolio_as_of_date=ASOF,original_public_filing_date=None,
            source_document_publication_date=PUBLISHED,latest_position_specific_amendment_date=None,
            source_vintage_available_from=observed,source_vintage_availability_basis='observed exact PDF byte capture',frequency='semiannual')
        pos=[]; entities={}; secs=[];holds=[];sums={};counts={}
        for spec in TABLES[key]:
            page,holder,scope,title,_=spec
            text=subprocess.run(['pdftotext','-f',str(page),'-l',str(page),'-layout','-enc','UTF-8',str(pdf),'-'],capture_output=True,text=True,encoding='utf-8',check=True,timeout=30).stdout
            (root/f'{key}-page-{page}.txt').write_text(text,encoding='utf-8')
            left=extract_equity(pdf,page) if scope!='outsourced_domestic_equity' else None
            if left is not None: (root/f'{key}-page-{page}-equity.txt').write_text(left,encoding='utf-8')
            rows=parse_page(text,spec,left)
            hid=stable_id('reported-entity',SOURCE,holder)
            entities[hid]=dict(entity_observation_id=hid,reported_name=HOLDERS[holder],entity_type='institutional_asset_owner',source_document_id=did,canonical_entity_id=None,ultimate_parent_id=None,resolution_status='reported_fund_unreconciled')
            scopekey=holder+':'+scope
            sums[scopekey]=str(sum(Decimal(v) for _,v in rows));counts[scopekey]=len(rows)
            reason='missing_class_identifier_and_overlapping_scopes_unreconciled'
            exclusion='ETF, beneficiary certificates; preferred shares also expressly excluded only in old-fund all/direct tables' if holder=='old' and scope!='outsourced_domestic_equity' else 'ETF and beneficiary certificates'
            for rank,(name,pct) in enumerate(rows,1):
                sid=stable_id('reported-security',SOURCE,d['record'],h,page,rank)
                pid=stable_id('position',SOURCE,d['record'],h,page,rank)
                source_row=len(pos)+1
                secs.append(dict(security_id=sid,source_document_id=did,reported_security_name=name,reported_issuer_name=name,reported_isin=None,reported_ticker=None,reported_share_class=None,canonical_security_id=None,resolution_status=reason))
                pos.append(dict(**common,position_id=pid,source_record_id=d['record']+':'+str(page)+':'+str(rank),source_row=source_row,
                    source_pdf_page=page,source_rank=rank,reported_holder_name=HOLDERS[holder],holder_observation_id=hid,security_id=sid,
                    reported_security_name=name,reported_issuer_name=name,reported_isin=None,reported_ticker=None,reported_share_class=None,
                    portfolio_scope=scope,portfolio_scope_id=stable_id('scope',SOURCE,holder,scope),reported_scope_exclusions=exclusion,
                    reported_weight_denominator=BASIS,reported_asset_class_weight_pct=pct,reported_holding_pct=None,pct_portfolio=None,
                    reported_manager_observation_id=None,ultimate_parent_id=None,parent_rollup_status='unknown_not_inferred',shares=None,market_value=None,
                    market_value_currency=None,native_currency=None,native_currency_basis='not reported in weight tables',ownership_denominator_shares=None,
                    trade_date=None,effective_or_transaction_date=None,coverage_type=COVERAGE,aggregation_eligibility='withheld_pending_identity_scope_and_cross_source_reconciliation'))
                holds.append(dict(source_document_id=did,position_id=pid,security_id=sid,source_row=source_row,portfolio_scope=scope,reason=reason,disposition='hold_from_canonical_linkage_and_aggregation'))
        doc=dict(**common,source_url=d['url'],source_catalog_url=d['index'],source_catalog_sha256=None,
            source_catalog_verification_basis='independently opened official semiannual catalogue entry 113上半年.pdf, publication and last update both 2024-08-01; exact direct link inspected 2026-12-24',
            source_record_id=d['record'],source_sha256=h,source_bytes=len(raw),jurisdiction='TW',source_license_url=LICENSE,
            source_license_statement='Taiwan Open Government Data License v1.0; attribution, source exceptions and third-party rights; official publisher-owned ranked tables',
            license_page_sha256=f['license_page_sha256'],attribution=ATTR,retrieval_timestamp=observed,
            source_document_publication_date_basis='publisher semiannual list posting date, not exact first availability or trade date',
            coverage_type=COVERAGE,source_row_denominator=len(pos),source_scope_denominators=counts,marketwide_ownership_denominator=None,native_currency=None,
            source_payload_kind='licensed_original_pdf',limitations=['Ranked top ten per fund/scope only; ETF and beneficiary certificates excluded. All/direct/outsourced overlap and cannot be added.',
            'Old-fund overall and direct pages additionally exclude preferred shares. Distinct fund names not firm rollup. Names only, no class/security identifiers, shares, trade dates, money or ownership percentages.',
            'Combined equity/bond pages use only left equity columns; NPIF pages 1, 2, 7. Bond rows excluded. Other report pages incl bonds, trading fees, disposed stocks not staged; not 0 holdings or complete market census.'])
        b=finalized_bundle(out,SOURCE,raw,'.pdf',doc,pos,list(entities.values()),secs,holds,observed)
        m=json.loads((b/'manifest.json').read_text())
        payload={'source.pdf':(raw,None)}
        for fn,ls in [('source_documents.jsonl',[doc]),('positions.jsonl',pos),('entities.jsonl',list(entities.values())),('securities.jsonl',secs),('quarantine.jsonl',holds)]:
            payload[fn]=(''.join(json.dumps(x,ensure_ascii=False,sort_keys=True)+'\n' for x in ls).encode(),len(ls))
        if set(m['files'])!=set(payload) or m['source_sha256']!=h:raise StageError('manifest inventory mismatch')
        for fn,(p,c) in payload.items():
            z=m['files'][fn]
            if (b/fn).read_bytes()!=p or z['sha256']!=sha256_bytes(p) or z['bytes']!=len(p) or z['rows']!=c:raise StageError('immutable output digest/count mismatch '+fn)
        receipts.append(dict(source=SOURCE,source_record_id=d['record'],source_url=d['url'],
            source_sha256=h,source_bytes=len(raw),source_vintage_available_from=observed,source_document_publication_date=PUBLISHED,
            portfolio_as_of_date=ASOF,original_public_filing_date=None,latest_position_specific_amendment_date=None,
            manifest_path=str((b/'manifest.json').relative_to(root)),manifest_sha256=sha256_bytes((b/'manifest.json').read_bytes()),
            counts=m['counts'],source_scope_denominators=counts,source_scope_weight_sum_pct=sums,
            distinct_reported_names=len(set(compact(p['reported_security_name']) for p in pos)),canonical_eligible_rows=0))
    writej(root/'receipt.json',dict(source=SOURCE,source_requests=len(json.loads((root/'requests.json').read_text())),source_documents=receipts,
        source_rows=sum(r['counts']['positions'] for r in receipts),quarantine_entries=sum(r['counts']['quarantined'] for r in receipts),canonical_eligible_rows=0,canonical_merge_performed=False))
    print((root/'receipt.json').read_text())
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['acquire','stage']);p.add_argument('root',type=pathlib.Path);a=p.parse_args();(acquire if a.mode=='acquire' else stage)(a.root)
