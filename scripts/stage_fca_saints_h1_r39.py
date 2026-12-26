#!/usr/bin/env python3
"""Bounded FCA NSM SAINTS named investment securities: global equity,
infrastructure equity and bonds, excluding direct property and liquidity.
No inferred identifier, share quantity, ownership denominator or trade date."""
import argparse, datetime as dt, json, re, subprocess, tempfile
from decimal import Decimal
from pathlib import Path
from international_ownership_stage import StageError, VisibleTextParser, sha256_bytes, stable_id, finalized_bundle, iso_timestamp
from stage_fca_investment_trust import TableRows, encode
from stage_fca_japan_trust import integer,pct
SOURCE='fca_nsm_investment_trust'
FUND='The Scottish American Investment Company P.L.C.'
LEI='549300NF03XVC5IFB447'
RECORD='a97110e7-cffd-40e3-8975-6e402d8be298'
URL='https://data.fca.org.uk/artefacts/NSM/RNS/'+RECORD+'.html'
HOME='https://data.fca.org.uk/#/nsm/nationalstoragemechanism'
TERMS='https://data.fca.org.uk/artefacts/NSM_Terms_of_Use.pdf'
AUP='https://data.fca.org.uk/artefacts/NSM_General_AUP.pdf'
ASOF='2026-06-30';PUB='2026-07-30';RNS='4485O';APPROVED='2026-07-29'
MAX_BYTES=8*1024*1024
SEC_TOTAL=832243
SCOPE_TOTALS={'global_equities':(779635,'84.4'),'infrastructure_equities':(32501,'3.5'),'bonds':(20107,'2.2')}
PROPERTY=88250; INVESTMENTS=920493; ASSETS=923143; LIQUID=2650
GROUPS={'global equities':'global_equities','infrastructure equities':'infrastructure_equities','bonds':'bonds'}
TOTAL_LABELS={'total global equities':'global_equities','total infrastructure equities':'infrastructure_equities','total bonds':'bonds'}
DENOMS={'mexican peso denominated':'MXN','euro denominated':'EUR','sterling denominated':'GBP','brazilian real denominated':'BRL'}
# Full 69-name factual position roster corroborated by RNS mirror (AIC) and
# accent-bearing syndicated same RNS; no business prose retained.
ANCHORS=json.loads('''{"global_equities":[["Taiwan Semiconductor Manufacturing",43376,"4.7"],["Apple",32243,"3.5"],["Atlas Copco",26001,"2.8"],["Coca-Cola",24627,"2.7"],["Alphabet",24591,"2.7"],["Procter & Gamble",23614,"2.6"],["Microsoft",22579,"2.4"],["Analog Devices",22530,"2.4"],["Roche",21713,"2.4"],["Watsco",20755,"2.2"],["Schneider Electric",20422,"2.2"],["Cisco Systems",19985,"2.2"],["Fastenal",17171,"1.9"],["Midea Group",17169,"1.9"],["L'Oréal",16766,"1.8"],["Admiral",16706,"1.8"],["NetEase",16412,"1.8"],["USS",16401,"1.8"],["Epiroc",15962,"1.7"],["Deutsche Boerse",15783,"1.7"],["Novo Nordisk",15711,"1.7"],["PepsiCo",15326,"1.7"],["Texas Instruments",15284,"1.6"],["United Overseas Bank",15002,"1.6"],["Amadeus IT Group",14450,"1.6"],["Edenred",14069,"1.5"],["Nestlé",14032,"1.5"],["Anta Sports",13985,"1.5"],["McDonald's",13818,"1.5"],["MediaTek",13353,"1.4"],["Partners Group",13054,"1.4"],["Cullen/Frost Bankers",12851,"1.4"],["Jack Henry & Associates",12749,"1.4"],["Carsales.com",11634,"1.3"],["Starbucks",11250,"1.2"],["B3 S.A.",10680,"1.2"],["Home Depot",10069,"1.1"],["Albemarle",9584,"1.0"],["AVI",9431,"1.0"],["EOG Resources",9425,"1.0"],["Hong Kong Exchanges and Clearing",9294,"1.0"],["Experian",9101,"1.0"],["Accenture",8190,"0.9"],["Valmet",7694,"0.8"],["MSCI",7435,"0.8"],["Diageo",7061,"0.8"],["Paychex",6952,"0.7"],["Intuit",6068,"0.7"],["Arthur J. Gallagher",5800,"0.6"],["Wolters Kluwer",5530,"0.6"],["Coloplast",4877,"0.5"],["Fevertree Drinks",4014,"0.4"],["Medtronic",3711,"0.4"],["SAP",3345,"0.4"]],"infrastructure_equities":[["Greencoat UK Wind",9204,"1.00"],["Terna",8595,"0.90"],["Transurban Group",6999,"0.80"],["Jiangsu Expressway",3892,"0.40"],["Primary Health Properties REIT",3811,"0.40"]],"bonds":[["Brazil CPI Linked 15/05/2045",2525,"0.3"],["Tesco Corp Treasury Services 5.5% 2035",2041,"0.3"],["Mexico 7.75% 13/11/2042",2019,"0.2"],["Nestlé Finance Intl 5.125% 2038",2003,"0.2"],["United Utilities 5.875% 2039",1980,"0.2"],["Brazil 10% 01/01/2035",1972,"0.2"],["Severn Trent 2% 2040",1957,"0.2"],["Haleon UK Capital 3.375% 2038",1955,"0.2"],["Heathrow Funding 5.875% 2041",1939,"0.2"],["Ivory Coast 6.625% 2048",1716,"0.2"]]}''')
BOND_DENOMS=json.loads('''{"Brazil CPI Linked 15/05/2045":"Brazilian real denominated","Tesco Corp Treasury Services 5.5% 2035":"Sterling denominated","Mexico 7.75% 13/11/2042":"Mexican peso denominated","Nestlé Finance Intl 5.125% 2038":"Sterling denominated","United Utilities 5.875% 2039":"Sterling denominated","Brazil 10% 01/01/2035":"Brazilian real denominated","Severn Trent 2% 2040":"Sterling denominated","Haleon UK Capital 3.375% 2038":"Sterling denominated","Heathrow Funding 5.875% 2041":"Sterling denominated","Ivory Coast 6.625% 2048":"Euro denominated"}''')

def norm(s):return ' '.join(s.split()).replace('’',"'").replace('‘',"'")
def key(s):return norm(s).casefold()
def head(r):
    a=[key(x).replace(' ','') for x in r]
    return len(a)==4 and a[0] in ('name','issue') and a[1] in ('business','currency') and a[2]=="30june2026value£'000" and a[3]=='30june2026%oftotalassets'
def tr_tuple(r):return (key(r['reported_security_name']),r['reported_value_gbp_thousands'],Decimal(r['reported_pct_total_assets']))
def value_row(r,label,v,w=None):
    return bool(len(r)==4 and key(r[0])==label and integer(r[2])==v and (w is None or pct(r[3])==w))
def parse(raw,retrieved):
    if not raw or len(raw)>MAX_BYTES:raise StageError('source budget exceeded')
    text=raw.decode('utf-8','strict');vis=VisibleTextParser();vis.feed(text)
    header=' '.join(vis.values[:100]);alltext=' '.join(vis.values)
    if len(re.findall(r'RNS Number\s*:\s*4485O\s+Scottish American Investment Co PLC\s+30 July 2026',header,re.I))!=1 or LEI not in header:raise StageError('publication header or LEI rejected')
    if not re.search(r'list of investments\s+as at 30 june 2026',alltext,re.I) or 'approved by the Board on 29 July 2026' not in alltext:raise StageError('portfolio title/date rejected')
    t=TableRows();t.feed(text);records=t.rows
    starts=[i for i,(_,_,r) in enumerate(records) if head(r) and key(r[0])=='name']
    ends=[i for i,(_,_,r) in enumerate(records) if len(r)==4 and key(r[0])=='total assets (before deduction of borrowings)' and value_row(r,'total assets (before deduction of borrowings)',ASSETS,'100.0')]
    if len(starts)!=1 or len(ends)!=1 or not 0<ends[0]-starts[0]<180:raise StageError('portfolio scope boundaries rejected')
    s,e=starts[0],ends[0]; rows=[]; subtotals={};group=None; witness={}
    for ti,ri,r in records[s+1:e+1]:
        if not any(r) or head(r):continue
        label=key(r[0])
        if label in GROUPS and not any(r[1:]):
            if group is not None:raise StageError('unclosed investment scope')
            group=GROUPS[label];continue
        if label in TOTAL_LABELS:
            g=TOTAL_LABELS[label]
            if group!=g or g in subtotals or not value_row(r,label,*SCOPE_TOTALS[g]):raise StageError('scope subtotal mismatch')
            subtotals[g]=dict(value_gbp_thousands=integer(r[2]),pct_total_assets=pct(r[3]));group=None;continue
        if label in ('direct property','total investments','net liquid assets','total assets (before deduction of borrowings)'):
            expected={'direct property':(PROPERTY,'9.6'),'total investments':(INVESTMENTS,'99.7'),'net liquid assets':(LIQUID,'0.3'),'total assets (before deduction of borrowings)':(ASSETS,'100.0')}[label]
            if group is not None or label in witness or not value_row(r,label,*expected):raise StageError('portfolio reconciliation witness rejected')
            witness[label]=dict(value_gbp_thousands=integer(r[2]),pct_total_assets=pct(r[3]));continue
        if group is None or len(r)!=4 or not r[0] or not r[1]:raise StageError('unexpected scoped investment row')
        name=norm(r[0]); v=integer(r[2]);w=pct(r[3]);denom=None;native=None
        if group=='bonds':
            denom=norm(r[1]);native=DENOMS.get(key(denom))
            if native is None or key(BOND_DENOMS.get(name,''))!=key(denom):raise StageError('unrecognized or independently inconsistent source denomination')
        rows.append(dict(reported_security_name=name,reported_security_scope=group,reported_value_gbp_thousands=v,reported_pct_total_assets=w,
                         reported_native_denomination=denom,native_currency=native,source_table=ti,source_row=ri))
    bs=[r for _,_,r in records if r and key(r[0])=='investments - securities' and any(x.replace(',','')==str(SEC_TOTAL) for x in r[1:])]
    if len(bs)!=1 or group is not None or set(subtotals)!=set(SCOPE_TOTALS) or len(witness)!=4:raise StageError('incomplete portfolio reconciliation')
    f=dict(source_record_id=RECORD,source_url=URL,reported_fund_name=FUND,reported_fund_lei=LEI,raw_source_sha256=sha256_bytes(raw),raw_source_bytes=len(raw),source_report_board_approval_date=APPROVED,
        retrieved_at=retrieved,portfolio_as_of_date=ASOF,source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,rns_number=RNS,
        reported_securities_total_gbp_thousands=SEC_TOTAL,scope_totals=subtotals,portfolio_reconciliation=witness,disclosed_row_count=len(rows),positions=rows)
    verify(f);return f
def verify(f):
    rows=f['positions'];n=len(rows)
    if n!=69 or n!=f['disclosed_row_count'] or len(set((r['reported_security_scope'],key(r['reported_security_name'])) for r in rows))!=n:raise StageError('source row count or identity mismatch')
    if sum(r['reported_value_gbp_thousands'] for r in rows)!=SEC_TOTAL or f['reported_securities_total_gbp_thousands']!=SEC_TOTAL:raise StageError('total named securities value mismatch')
    for g,(value,weight) in SCOPE_TOTALS.items():
        rr=[r for r in rows if r['reported_security_scope']==g]
        total=f['scope_totals'][g]
        if sum(r['reported_value_gbp_thousands'] for r in rr)!=value or total!={'value_gbp_thousands':value,'pct_total_assets':weight}:raise StageError('named scope subtotal mismatch')
        if abs(sum(Decimal(r['reported_pct_total_assets']) for r in rr)-Decimal(weight))>Decimal(len(rr)+1)*Decimal('.05'):raise StageError('scope rounded weight mismatch')
        expected=[(key(a),b,Decimal(c)) for a,b,c in ANCHORS[g]]
        actual=[tr_tuple(r) for r in rr]
        if actual!=expected:raise StageError('independently indexed tuple mismatch')
    if any(abs(Decimal(r['reported_pct_total_assets'])-Decimal(r['reported_value_gbp_thousands'])*100/ASSETS)>Decimal('.1001') for r in rows):raise StageError('value and total-assets weight mismatch')
    if any(((r['native_currency']!=DENOMS.get(key(r['reported_native_denomination'] or '')) or key(r['reported_native_denomination'] or '')!=key(BOND_DENOMS.get(r['reported_security_name'],'')))) if r['reported_security_scope']=='bonds' else (r['native_currency'] is not None or r['reported_native_denomination'] is not None) for r in rows):raise StageError('source denomination mismatch')
    if f['source_record_id']!=RECORD or f['reported_fund_lei']!=LEI or f['portfolio_as_of_date']!=ASOF or f['source_document_publication_date']!=PUB or f.get('source_report_board_approval_date')!=APPROVED:raise StageError('fund identity/date mismatch')
    return True
def stage(f,out):
    verify(f);n=len(f['positions']);payload=encode(f);digest=sha256_bytes(payload);retr=iso_timestamp(f['retrieved_at'],field='retrieved_at')
    sid=stable_id('source',SOURCE,RECORD,f['raw_source_sha256'],digest)
    holder=stable_id('entity-observation',SOURCE,FUND);cov='full_disclosed_named_securities_valuation_schedule'
    doc=dict(source_document_id=sid,source=SOURCE,jurisdiction='GB',source_url=URL,source_record_id=RECORD,
         source_sha256=digest,raw_source_sha256=f['raw_source_sha256'],raw_source_bytes=f['raw_source_bytes'],
         source_payload_kind='factual_extract_only_no_raw_html',license_url=TERMS,acceptable_use_policy_url=AUP,public_source_home=HOME,
         license_status='public filed material lawful use including commercial subject to terms/AUP; facts only; no branding',
         frequency='semiannual_financial_results_report',coverage_type=cov,coverage_denominator={'disclosed_named_securities_rows':n,'total_reported_securities_value_gbp_thousands':SEC_TOTAL,
         'scope_totals':f['scope_totals'],'portfolio_reconciliation':f['portfolio_reconciliation'],'target_market_denominator':None},
         reported_valuation_currency='GBP',reported_valuation_unit='thousands',native_currency=None,portfolio_as_of_date=ASOF,reported_fund_lei=LEI,rns_number=RNS,
         source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,
         source_vintage_available_from=f['retrieved_at'],retrieved_at=retr,source_report_board_approval_date=APPROVED,
         coverage_limitations=['all disclosed named global equity, infrastructure equity and debt securities; direct property and net liquid assets excluded from securities rows',
              'reported percentages based on total assets before deduction of borrowings, not ownership or portfolio-only weights',
              '69 independently indexed factual tuples independently corroborated in same RNS AIC mirror; no share counts or source security identifiers',
              'bond denominations only where explicit; equity denomination unknown; no beneficial or parent inference'])
    entities=[dict(entity_observation_id=holder,reported_name=FUND,reported_lei=LEI,entity_type='reported_investment_trust_fund',canonical_entity_id=None,ultimate_parent_id=None,source_document_id=sid)]
    positions=[];secs=[];q=[]
    for r in f['positions']:
        sec=stable_id('reported-security',SOURCE,RECORD,r['reported_security_scope'],r['reported_security_name'])
        pid=stable_id('position',sid,r['source_table'],r['source_row'])
        secs.append(dict(security_id=sec,source_document_id=sid,reported_security_name=r['reported_security_name'],reported_security_scope=r['reported_security_scope'],reported_issuer_name=None,reported_isin=None,reported_ticker=None,reported_exchange=None,canonical_security_id=None,resolution_status='reported_instrument_label_only_unreconciled'))
        positions.append(dict(r,position_id=pid,source_document_id=sid,source=SOURCE,source_record_id=RECORD,holder_observation_id=holder,
             reported_holder_name=FUND,reported_holder_lei=LEI,security_id=sec,reported_issuer_name=None,reported_isin=None,reported_ticker=None,reported_share_class=None,
             ultimate_parent_id=None,parent_rollup_status='unknown_not_inferred',portfolio_as_of_date=ASOF,source_document_publication_date=PUB,
             original_public_filing_date=None,latest_position_specific_amendment_date=None,source_vintage_available_from=f['retrieved_at'],source_report_board_approval_date=APPROVED,
             effective_or_transaction_date=None,trade_date=None,shares=None,market_value=None,ownership_pct=None,ownership_denominator_shares=None,
             reported_valuation_currency='GBP',reported_valuation_unit='thousands',reported_market_value_gbp=str(r['reported_value_gbp_thousands']*1000),
             pct_net_assets=None,pct_portfolio=None,reported_weight_basis='total_assets_before_deduction_of_borrowings',
             frequency=doc['frequency'],coverage_type=cov,aggregation_eligibility='withheld_75_share_class_and_fund_firm_reconciliation'))
        reasons=['reported_name_only_no_exact_security_identifier','no_source_share_count','unreconciled_fund_firm_and_class_overlap','reported_weight_not_ownership_pct']
        reasons+=['debt_security_not_ordinary_equity'] if r['reported_security_scope']=='bonds' else ['native_security_denomination_unknown']
        q.append(dict(source_document_id=sid,position_id=pid,security_id=sec,reasons=reasons,disposition='withhold_from_canonical_aggregation'))
    bundle=finalized_bundle(out,SOURCE,payload,'.json',doc,positions,entities,secs,q,retr)
    m=json.loads((bundle/'manifest.json').read_text())
    expected={'source.json':payload,'source_documents.jsonl':encode(doc),'positions.jsonl':b''.join(map(encode,positions)),'entities.jsonl':b''.join(map(encode,entities)),'securities.jsonl':b''.join(map(encode,secs)),'quarantine.jsonl':b''.join(map(encode,q))}
    for nm,raw in expected.items():
        if (bundle/nm).read_bytes()!=raw or m['files'][nm]['sha256']!=sha256_bytes(raw) or m['files'][nm]['bytes']!=len(raw):raise StageError('immutable stage mismatch')
    return dict(manifest_path=str((bundle/'manifest.json').relative_to(out)),manifest_sha256=sha256_bytes((bundle/'manifest.json').read_bytes()),counts=m['counts'],source_payload_sha256=digest)
def acquire(out):
    out.mkdir(parents=True,exist_ok=True);receipt=out/'receipt.json'
    if receipt.exists():
        res=json.loads(receipt.read_text())
        if res.get('staged'):
            b=(out/'staged'/res['staged']['manifest_path']).parent
            if stage(json.loads((b/'source.json').read_text()),out/'staged')!=res['staged']:raise StageError('replay mismatch')
        return res
    if any(out.iterdir()):raise StageError('incomplete prior batch; do not overwrite')
    res=dict(source=SOURCE,source_url=URL,source_record_id=RECORD,selection_denominator=1,attempted_records=1,raw_payload_redistributed=False,canonical_merge_performed=False,canonical_eligible_rows=0,staged=None)
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/'source.html';p=subprocess.run(['curl','--silent','--show-error','--max-time','45','--max-filesize',str(MAX_BYTES),'--write-out','%{http_code}','--output',str(path),URL],capture_output=True,text=True,timeout=55)
        raw=path.read_bytes() if path.exists() else b''
        res.update(http_status=p.stdout.strip(),raw_source_bytes=len(raw),raw_source_sha256=sha256_bytes(raw),retrieved_at=dt.datetime.now(dt.timezone.utc).isoformat())
        if p.returncode or p.stdout.strip()!='200':res['error']='source request rejected; no alternate'
        else:
            try:
                f=parse(raw,res['retrieved_at']);res['staged']=stage(f,out/'staged')
                res['source_scope_counts']={g:sum(r['reported_security_scope']==g for r in f['positions']) for g in SCOPE_TOTALS}
                res['source_scope_totals']=f['scope_totals']
                res['reported_securities_total_gbp_thousands']=SEC_TOTAL
                res['indexed_factual_anchor_rows']=sum(map(len,ANCHORS.values()))
            except (StageError,ValueError,UnicodeError) as exc:
                res['error']=str(exc) if isinstance(exc,StageError) else 'source parsing rejected'
                # Only structural diagnostic: row counts and safe predefined labels,
                # never original source, business prose or any free-form contact data.
                d=TableRows();d.feed(raw.decode('utf-8','replace'));res['diagnostic']={'candidate_headers':sum(head(r) for _,_,r in d.rows),'recognized_scope_labels':{g:sum(bool(r and key(r[0])==g) for _,_,r in d.rows) for g in GROUPS},'recognized_total_labels':{g:sum(bool(r and key(r[0])==g) for _,_,r in d.rows) for g in TOTAL_LABELS},'recognized_asset_total':sum(bool(r and key(r[0])=='total assets (before deduction of borrowings)') for _,_,r in d.rows)}
    res['position_observations']=res['staged']['counts']['positions'] if res['staged'] else 0
    res['quarantine_rows']=res['position_observations'];receipt.write_bytes(encode(res));return res
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=acquire(a.output);print(json.dumps(r,indent=2,sort_keys=True))
    if not r['staged']:raise SystemExit('No validated observations; diagnostic retained')

