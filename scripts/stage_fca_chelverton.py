#!/usr/bin/env python3
"""Bounded lawful NSM annual fund portfolio PDF -> immutable factual stage.
Original PDF held in temporary scratch only. No source PDF or report prose distributed.
"""
import argparse, datetime as dt, hashlib, json, re, subprocess, tempfile
from decimal import Decimal
from pathlib import Path
from international_ownership_stage import StageError, sha256_bytes, stable_id, finalized_bundle, iso_timestamp

SOURCE='fca_nsm_investment_trust'
FUND='Chelverton UK Dividend Trust PLC'
RECORD='NI-000147655'
URL='https://data.fca.org.uk/artefacts/NSM/DirectUpload/'+RECORD+'/'+RECORD+'.pdf'
HOME='https://data.fca.org.uk/#/nsm/nationalstoragemechanism'
TERMS='https://data.fca.org.uk/artefacts/NSM_Terms_of_Use.pdf'
AUP='https://data.fca.org.uk/artefacts/NSM_General_AUP.pdf'
ALTERNATE='NI-000149457' # distinct iXBRL representation of same annual report, never additive
RELATED_RNS='64b6698f-2bb9-4de6-8b77-f5b8a9ea8985' # results announcement, not PDF timestamp
ASOF='2026-04-30'
MAX_BYTES=8*1024*1024
EXPECTED_TOTAL=31660
EXPECTED_ROW_SUM=31659
EXPECTED_COUNT=70
EXPECTED_WEIGHT=Decimal('100.00')
# Independent indexed PDF pages printed 9/10 and the complete annual iXBRL table:
# normalized security name (casefold, footnote removed), sector, GBP000, bp weight, in printed order.
INDEX_FINGERPRINT='5e1b1f9c95410dbe4310e3accb7c8e4917ce90789e8ba573635709b421a777c4'
SECTORS=('Banks','Chemicals','Construction & Materials','Consumer Products And Services','Energy',
'Financial Services','Food, Beverage & Tobacco','Health Care','Industrial Goods & Services',
'Insurance','Media','Real Estate','Retail','Support Services','Technology','Telecommunications','Travel & Leisure')
SECTOR_RE='|'.join(re.escape(x) for x in sorted(SECTORS,key=len,reverse=True))
ROW=re.compile(r'^\s*(?P<name>.+?)\s{2,}(?P<sector>'+SECTOR_RE+r')\s{2,}(?P<value>[0-9,]+|[–—-])\s{2,}(?P<weight>[0-9]+(?:\.[0-9]+)?)\s*$',re.I)
TOTAL=re.compile(r'^\s*Total Portfolio\s+([0-9,]+)\s+([0-9]+(?:\.[0-9]+)?)\s*$',re.I)
def encode(x):return (json.dumps(x,sort_keys=True,ensure_ascii=False)+'\n').encode()
def normalized(x):return ' '.join(x.split())
def value(x):return 0 if x in ('–','—','-') else int(x.replace(',',''))
def fingerprint(rows):
    cells=[[normalized(r['reported_security_name']).rstrip('*').strip().casefold(),
            normalized(r['reported_sector']).casefold(),r['reported_value_gbp_thousands'],
            int(Decimal(r['reported_pct_portfolio'])*100)] for r in rows]
    return hashlib.sha256(json.dumps(cells,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()

def parse_layout(layout,raw_sha,raw_size,retrieved):
    pages=layout.split('\f')
    if not any(re.search(r'Chelverton UK Dividend Trust PLC',t,re.I) for t in pages[:5]):raise StageError('issuer identity absent from front matter')
    selected=[(i+1,p) for i,p in enumerate(pages) if re.search(r'^\s*Portfolio Statement\s*$',p,re.M|re.I) and re.search(r'30 April 2026',p,re.I) and re.search(r'Stock Name\s+Sector',p,re.I)]
    if len(selected)!=2 or selected[1][0]!=selected[0][0]+1:raise StageError('portfolio two-page scope mismatch')
    rows=[];paper_totals=[];page_counts=[]
    for pidx,page in selected:
        if not re.search(r'£\s*[’\'‘]?\s*000',page) or not re.search(r'portfolio',page,re.I):raise StageError('valuation unit/header mismatch')
        count=0
        for line_no,line in enumerate(page.splitlines(),1):
            total=TOTAL.fullmatch(line)
            if total:
                paper_totals.append({'value_gbp_thousands':value(total[1]),'weight_pct':str(Decimal(total[2])),'source_page':pidx})
                continue
            m=ROW.fullmatch(line)
            if not m:continue
            name=normalized(m['name'])
            rows.append({'reported_security_name':name,'reported_sector':normalized(m['sector']),
                         'reported_instrument_group':'reported_equity_portfolio',
                         'reported_value_gbp_thousands':value(m['value']),'reported_value_literal':m['value'],
                         'reported_pct_portfolio':str(Decimal(m['weight'])),
                         'reported_zero_valuation':m['value'] in ('–','—','-'),
                         'source_page':pidx,'source_line':line_no,'source_row':len(rows)+1})
            count+=1
        page_counts.append(count)
    footnote=selected[1][1].casefold()
    if not ('chamberlin' in footnote and 'the revel collective' in footnote and 'written down to nil' in normalized(footnote)):
        raise StageError('zero valuation source explanation absent')
    f=dict(source_record_id=RECORD,portfolio_as_of_date=ASOF,source_url=URL,positions=rows,
           paper_totals=paper_totals,page_counts=page_counts,
           raw_source_sha256=raw_sha,raw_source_bytes=raw_size,retrieved_at=retrieved,
           source_document_publication_date=None,original_public_filing_date=None,
           latest_position_specific_amendment_date=None,related_results_announcement_date='2026-06-29',
           related_results_announcement_record=RELATED_RNS,related_same_report_ixbrl_record=ALTERNATE)
    verify(f)
    return f

def verify(f):
    if (f['source_record_id'],f['source_url'],f['portfolio_as_of_date'])!=(RECORD,URL,ASOF):raise StageError('source/date mismatch')
    if any(f[k] is not None for k in ('source_document_publication_date','original_public_filing_date','latest_position_specific_amendment_date')):raise StageError('unverified document lineage')
    rows=f['positions']; t=f['paper_totals']
    if len(rows)!=EXPECTED_COUNT or f['page_counts']!=[47,23] or len({r['reported_security_name'].casefold() for r in rows})!=EXPECTED_COUNT:
        raise StageError('disclosed roster cardinality mismatch')
    if len(t)!=1 or t[0]['value_gbp_thousands']!=EXPECTED_TOTAL or Decimal(t[0]['weight_pct'])!=EXPECTED_WEIGHT:raise StageError('printed total mismatch')
    if sum(r['reported_value_gbp_thousands'] for r in rows)!=EXPECTED_ROW_SUM or sum(Decimal(r['reported_pct_portfolio']) for r in rows)!=EXPECTED_WEIGHT:
        raise StageError('display-cell total mismatch')
    if any(not isinstance(r['reported_value_gbp_thousands'],int) or r['reported_value_gbp_thousands']<0 or not 0<=Decimal(r['reported_pct_portfolio'])<=100 for r in rows):
        raise StageError('invalid row value')
    nil={r['reported_security_name'].rstrip('*').strip().casefold() for r in rows if r['reported_value_gbp_thousands']==0}
    if nil!={'chamberlin','the revel collective'} or any(r['reported_zero_valuation']!=(r['reported_value_gbp_thousands']==0) for r in rows):raise StageError('nil valuation not independently established')
    if fingerprint(rows)!=INDEX_FINGERPRINT:raise StageError('independent indexed factual roster digest mismatch')
    return True

def stage(f,out):
    verify(f);payload=encode(f); digest=sha256_bytes(payload);retr=iso_timestamp(f['retrieved_at'],field='retrieved_at')
    sid=stable_id('source',SOURCE,RECORD,f['raw_source_sha256'],digest)
    holder=stable_id('entity-observation',SOURCE,FUND)
    cov='full_disclosed_fund_holdings_investments_only'
    doc=dict(source_document_id=sid,source=SOURCE,jurisdiction='GB',source_url=URL,source_record_id=RECORD,
             source_sha256=digest,raw_source_sha256=f['raw_source_sha256'],raw_source_bytes=f['raw_source_bytes'],
             source_payload_kind='factual_extract_only_no_raw_pdf',license_url=TERMS,acceptable_use_policy_url=AUP,public_source_home=HOME,
             license_status='public filed material lawful use including commercial subject to terms/AUP; facts only; no branding',
             independent_same_annual_report_representation=ALTERNATE,frequency='annual_financial_report',coverage_type=cov,
             coverage_denominator={'disclosed_investment_rows':70,'nil_write_down_rows':2,'positive_value_rows':68,
                                   'total_disclosed_investments_value_gbp_thousands':EXPECTED_TOTAL,
                                   'displayed_row_sum_gbp_thousands':EXPECTED_ROW_SUM,'unallocated_display_total_difference_gbp_thousands':EXPECTED_TOTAL-EXPECTED_ROW_SUM,
                                   'portfolio_weight_pct':'100.00','target_market_denominator':None},
             reported_valuation_currency='GBP',reported_valuation_unit='thousands',native_currency=None,portfolio_as_of_date=ASOF,
             source_document_publication_date=None,original_public_filing_date=None,
             latest_position_specific_amendment_date=None,source_vintage_available_from=f['retrieved_at'],retrieved_at=retr,
             related_results_announcement_date=f['related_results_announcement_date'],related_results_announcement_record=f['related_results_announcement_record'],
             coverage_limitations=['complete disclosed investment valuation table, not full NAV','printed total differs by GBP1000 from rounded displayed rows; no residual imputed','two nil-valued retained rows not zero shares',
              'no position shares or native denomination/ISIN','not registrar or beneficial ownership below reported asset owner','not UK market census','no manager/parent rollup inferred','same report iXBRL distinct representation not additive'])
    entities=[dict(entity_observation_id=holder,reported_name=FUND,entity_type='reported_investment_trust_fund',canonical_entity_id=None,ultimate_parent_id=None,source_document_id=sid)]
    positions=[];secs=[];q=[]
    for r in f['positions']:
        sec=stable_id('reported-security',SOURCE,r['reported_security_name'],r['reported_instrument_group'])
        pid=stable_id('position',sid,r['source_page'],r['source_line'])
        secs.append(dict(security_id=sec,source_document_id=sid,reported_security_name=r['reported_security_name'],
                         reported_issuer_name=None,reported_isin=None,reported_ticker=None,canonical_security_id=None,
                         resolution_status='reported_instrument_label_only_unreconciled'))
        positions.append(dict(r,position_id=pid,source_document_id=sid,source=SOURCE,source_record_id=RECORD,holder_observation_id=holder,
                 reported_holder_name=FUND,security_id=sec,reported_issuer_name=None,reported_isin=None,reported_ticker=None,
                 reported_share_class=None,ultimate_parent_id=None,parent_rollup_status='unknown_not_inferred',
                 portfolio_as_of_date=ASOF,source_document_publication_date=None,
                 original_public_filing_date=None,latest_position_specific_amendment_date=None,source_vintage_available_from=f['retrieved_at'],
                 effective_or_transaction_date=None,trade_date=None,shares=None,market_value=None,native_currency=None,
                 reported_valuation_currency='GBP',reported_valuation_unit='thousands',
                 pct_portfolio=r['reported_pct_portfolio'],frequency=doc['frequency'],coverage_type=cov,
                 aggregation_eligibility='withheld_75_share_class_and_fund_firm_reconciliation'))
        reasons=['no_reported_security_identity','no_reported_shares','unreconciled_fund_firm_and_class_overlap']
        if r['reported_zero_valuation']:reasons.append('explicit_nil_write_down_not_zero_shares')
        q.append(dict(source_document_id=sid,position_id=pid,security_id=sec,reasons=reasons,disposition='withhold_from_canonical_aggregation'))
    bundle=finalized_bundle(out,SOURCE,payload,'.json',doc,positions,entities,secs,q,retr)
    m=json.loads((bundle/'manifest.json').read_text())
    expected={'source.json':payload,'source_documents.jsonl':encode(doc),'positions.jsonl':b''.join(map(encode,positions)),
              'entities.jsonl':b''.join(map(encode,entities)),'securities.jsonl':b''.join(map(encode,secs)),'quarantine.jsonl':b''.join(map(encode,q))}
    for n,b in expected.items():
        if (bundle/n).read_bytes()!=b or m['files'][n]['sha256']!=sha256_bytes(b) or m['files'][n]['bytes']!=len(b):raise StageError('immutable stage mismatch')
    return dict(manifest_path=str((bundle/'manifest.json').relative_to(out)),manifest_sha256=sha256_bytes((bundle/'manifest.json').read_bytes()),counts=m['counts'])

def acquire(out):
    out.mkdir(parents=True,exist_ok=True);receipt=out/'receipt.json'
    if receipt.exists():
        res=json.loads(receipt.read_text())
        if res.get('staged'):
            b=(out/'staged'/res['staged']['manifest_path']).parent
            if stage(json.loads((b/'source.json').read_text()),out/'staged')!=res['staged']:raise StageError('replay mismatch')
        return res
    if any(out.iterdir()):raise StageError('incomplete prior batch; do not overwrite')
    res=dict(source=SOURCE,source_url=URL,source_record_id=RECORD,selection_denominator=1,attempted_records=1,
             raw_payload_redistributed=False,canonical_merge_performed=False,canonical_eligible_rows=0,staged=None)
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/'source.pdf'
        p=subprocess.run(['curl','--silent','--show-error','--max-time','45','--max-filesize',str(MAX_BYTES),'--write-out','%{http_code}','--output',str(path),URL],capture_output=True,text=True,timeout=55)
        raw=path.read_bytes() if path.exists() else b''
        res.update(http_status=p.stdout.strip(),raw_source_bytes=len(raw),raw_source_sha256=sha256_bytes(raw),retrieved_at=dt.datetime.now(dt.timezone.utc).isoformat())
        if p.returncode or p.stdout.strip()!='200' or not raw.startswith(b'%PDF'):res['error']='source request rejected or invalid PDF, stop; no alternate'
        else:
            try:
                proc=subprocess.run(['pdftotext','-layout',str(path),'-'],capture_output=True,check=True,timeout=30)
                layout=proc.stdout.decode('utf-8')
                res['staged']=stage(parse_layout(layout,res['raw_source_sha256'],len(raw),res['retrieved_at']),out/'staged')
            except (StageError,ValueError,UnicodeError,subprocess.SubprocessError) as e:
                res['error']=str(e) if isinstance(e,StageError) else 'source parsing rejected'
                # Facts only: bounded table row lines (no prose, no unrelated pages).
                if 'layout' in locals():
                    tables=[]
                    for pi,pg in enumerate(layout.split('\f'),1):
                        if re.search(r'^\s*Portfolio Statement\s*$',pg,re.M|re.I) and re.search(r'30 April 2026',pg,re.I):
                            lines=[(i+1,l) for i,l in enumerate(pg.splitlines()) if (re.search(r'\s[0-9]+\.[0-9]+\s*$',l) or re.search(r'Stock Name\s+Sector',l,re.I) or re.search(r'^\s*Portfolio Statement\s*$',l,re.I) or re.search(r'30 April 2026',l) or re.search(r'£\s*[’\'‘]?\s*000',l)) and len(l)<220]
                            tables.append({'source_page':pi,'lines':lines[:85],'nil_write_down_footnote_confirmed':'written down to nil' in normalized(pg.casefold())})
                    if len(tables)<=2:(out/'factual_table_cells.json').write_bytes(encode({'source_record_id':RECORD,'raw_source_sha256':res['raw_source_sha256'],'tables':tables}))
    receipt.write_bytes(encode(res));return res
def main():
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=acquire(a.output);print(json.dumps(r,indent=2,sort_keys=True))
    if not r['staged']:raise SystemExit('No validated source observations; diagnostic retained')
if __name__=='__main__':main()
