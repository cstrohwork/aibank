#!/usr/bin/env python3
"""Bounded FCA NSM Smithson listed equity schedule, second interim report.
Position values and weights only; never infer identifiers, currency or trade dates."""
import argparse, datetime as dt, json, re, subprocess, tempfile, time
from decimal import Decimal
from pathlib import Path
from international_ownership_stage import StageError, VisibleTextParser, sha256_bytes, stable_id, finalized_bundle, iso_timestamp
from stage_fca_investment_trust import TableRows, encode
from stage_fca_japan_trust import integer,pct
SOURCE='fca_nsm_investment_trust'
FUND='Smithson Investment Trust plc'
LEI='52990070BDK2OKX5TH79'
RECORD='075bffe2-65b1-4131-aec6-873422bc9fa8'
URL='https://data.fca.org.uk/artefacts/NSM/RNS/'+RECORD+'.html'
HOME='https://data.fca.org.uk/#/nsm/nationalstoragemechanism'
TERMS='https://data.fca.org.uk/artefacts/NSM_Terms_of_Use.pdf'
AUP='https://data.fca.org.uk/artefacts/NSM_General_AUP.pdf'
ASOF='2025-12-31'; PUB='2026-02-02'; RNS='1976R'; APPROVED='2026-01-30'
MAX_BYTES=8*1024*1024
SEC_TOTAL=1697977
NAV_TOTAL=1720475
SCOPE='listed_equity_valuation_schedule'
SUBTOTALS={'top 10 investments':(10,725235,'42.6'),'top 20 investments':(20,1253837,'73.8'),'total investments':(32,SEC_TOTAL,'100.0')}
# Exact factual tuple witness from independently indexed issued report and issuer PDF p16:
# https://www.smithson.co.uk/media/laslz1yj/report-for-the-year-ended-31-december-2025.pdf#page=16
ANCHORS=json.loads('''[["Moncler","Italy",99469,"5.8"],["Rational","Germany",80249,"4.7"],["Recordati","Italy",76589,"4.5"],["Spirax-Sarco Engineering","UK",75491,"4.4"],["MSCI","USA",71097,"4.2"],["Diploma","UK",68521,"4.0"],["Rollins","USA",65970,"3.9"],["Qualys","USA",63950,"3.8"],["Paycom Software","USA",61985,"3.7"],["Oddity","Israel",61914,"3.6"],["Catalyst Pharmaceuticals","USA",58320,"3.4"],["Napco Security Technologies","USA",55193,"3.3"],["Doximity","USA",54307,"3.2"],["Monotaro","Japan",54283,"3.2"],["Nutanix","USA",52924,"3.1"],["Reply Spa","Italy",52275,"3.1"],["HMS Networks AB","Sweden",50825,"3.0"],["Halma","UK",50713,"3.0"],["Ambu","Denmark",50210,"3.0"],["Fisher & Paykel Healthcare","New Zealand",49552,"2.9"],["Vertiv","USA",49473,"2.9"],["Verisign","USA",48869,"2.9"],["Clorox","USA",45995,"2.7"],["Nemetschek","Germany",45601,"2.7"],["Manhattan Associates","USA",37122,"2.2"],["Graco","USA",35291,"2.1"],["Medpace","USA",34461,"2.0"],["Inficon","Switzerland",32487,"1.9"],["Croda","UK",32417,"1.9"],["Melexis","Belgium",32180,"1.9"],["ADMA Biologics","USA",28506,"1.7"],["Sabre","USA",21738,"1.3"]]''')
def norm(s):return ' '.join(s.split()).replace('’',"'").replace('‘',"'")
def key(s):return norm(s).casefold()
def head(r):
    a=[key(x).replace(' ','') for x in r]
    return a==['security','countryofincorporation',"fairvalue£'000",'%ofinvestments']
def verify(f):
    rows=f['positions']
    actual=[(key(r['reported_security_name']),key(r['reported_country_of_incorporation']),r['reported_value_gbp_thousands'],Decimal(r['reported_pct_investments'])) for r in rows]
    expected=[(key(a),key(b),c,Decimal(d)) for a,b,c,d in ANCHORS]
    if len(rows)!=32 or f['disclosed_row_count']!=32 or len(set(r['reported_security_name'] for r in rows))!=32 or actual!=expected:raise StageError('complete independently indexed tuple roster mismatch')
    if sum(r['reported_value_gbp_thousands'] for r in rows)!=SEC_TOTAL or f['reported_securities_total_gbp_thousands']!=SEC_TOTAL or f['balance_sheet_securities_gbp_thousands']!=SEC_TOTAL or f['balance_sheet_nav_gbp_thousands']!=NAV_TOTAL:raise StageError('reported securities/balance sheet mismatch')
    for label,(n,v,w) in SUBTOTALS.items():
        if sum(r['reported_value_gbp_thousands'] for r in rows[:n])!=v or f['reported_subtotals'][label]!={'rows':n,'value_gbp_thousands':v,'pct_investments':w}:raise StageError('printed subtotal mismatch')
        # Rounded source weight and derived amount must not be interpreted as issuer ownership.
        if sum(Decimal(r['reported_pct_investments']) for r in rows[:n])!=Decimal(w):raise StageError('printed rounded subtotal weight mismatch')
    if any(abs(Decimal(r['reported_pct_investments'])-Decimal(r['reported_value_gbp_thousands'])*100/SEC_TOTAL)>Decimal('.11') or r['native_currency'] is not None or r['reported_security_scope']!=SCOPE for r in rows):raise StageError('scope/row weight mismatch')
    if f['source_record_id']!=RECORD or f['reported_fund_lei']!=LEI or f['portfolio_as_of_date']!=ASOF or f['source_document_publication_date']!=PUB or f['source_report_board_approval_date']!=APPROVED:raise StageError('fund identity/date mismatch')
    return True
def parse(raw,retrieved):
    if not raw or len(raw)>MAX_BYTES:raise StageError('source budget exceeded')
    text=raw.decode('utf-8','strict');vis=VisibleTextParser();vis.feed(text)
    header=' '.join(vis.values[:100]);alltext=norm(' '.join(vis.values))
    if len(re.findall(r'RNS Number\s*:\s*1976R\s+Smithson Investment Trust PLC\s+0?2 February 2026',header,re.I))!=1 or LEI not in header or 'INTERIM RESULTS ANNOUNCEMENT' not in header:raise StageError('publication header or LEI rejected')
    if not re.search(r'investments held as at\s+31 December 2025',alltext,re.I) or not re.search(r'approved by the Board(?: of Directors)? on 30 January 2026',alltext,re.I) or not re.search(r'all investments are listed',alltext,re.I) or not re.search(r'condensed statement of financial position\s*\(unaudited\)',alltext,re.I):raise StageError('portfolio dates/listing/status rejected')
    t=TableRows();t.feed(text); records=t.rows
    starts=[i for i,(_,_,r) in enumerate(records) if head(r)]
    ends=[i for i,(_,_,r) in enumerate(records) if len(r)==4 and key(r[0])=='total investments' and r[2].replace(',','')==str(SEC_TOTAL)]
    if len(starts)!=1 or len(ends)!=1 or not 0<ends[0]-starts[0]<60:raise StageError('portfolio boundaries rejected')
    rows=[]; subs={}
    for ti,ri,r in records[starts[0]+1:ends[0]+1]:
        if not any(r) or head(r):continue
        if len(r)!=4 or not r[0]:raise StageError('unexpected schedule row')
        label=key(r[0]);v=integer(r[2]);w=pct(r[3])
        if label in SUBTOTALS:
            n,sv,sw=SUBTOTALS[label]
            if r[1] or (len(rows),v,w)!=(n,sv,sw) or label in subs:raise StageError('printed subtotal disagreement')
            subs[label]=dict(rows=n,value_gbp_thousands=v,pct_investments=w);continue
        if not r[1]:raise StageError('blank printed country')
        rows.append(dict(reported_security_name=norm(r[0]),reported_country_of_incorporation=norm(r[1]),reported_security_scope=SCOPE,reported_value_gbp_thousands=v,reported_pct_investments=w,native_currency=None,source_table=ti,source_row=ri))
    bs=[r for _,_,r in records if len(r)==4 and key(r[0])=='investments held at fair value through profit or loss' and r[2].replace(',','')==str(SEC_TOTAL) and r[3].replace(',','')=='2127041']
    nv=[r for _,_,r in records if len(r)==4 and key(r[0])=='total equity' and r[2].replace(',','')==str(NAV_TOTAL) and r[3].replace(',','')=='2129897']
    if len(bs)!=1 or len(nv)!=1 or set(subs)!=set(SUBTOTALS):raise StageError('financial statement reconciliation rejected')
    f=dict(source_record_id=RECORD,source_url=URL,reported_fund_name=FUND,reported_fund_lei=LEI,raw_source_sha256=sha256_bytes(raw),raw_source_bytes=len(raw),retrieved_at=retrieved,portfolio_as_of_date=ASOF,source_document_publication_date=PUB,source_report_board_approval_date=APPROVED,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,rns_number=RNS,reported_securities_total_gbp_thousands=SEC_TOTAL,balance_sheet_securities_gbp_thousands=SEC_TOTAL,balance_sheet_nav_gbp_thousands=NAV_TOTAL,reported_subtotals=subs,disclosed_row_count=len(rows),positions=rows)
    verify(f);return f
def stage(f,out):
    verify(f);n=len(f['positions']);payload=encode(f);digest=sha256_bytes(payload);retr=iso_timestamp(f['retrieved_at'],field='retrieved_at')
    sid=stable_id('source',SOURCE,RECORD,f['raw_source_sha256'],digest)
    holder=stable_id('entity-observation',SOURCE,FUND);cov='full_disclosed_named_securities_valuation_schedule'
    doc=dict(source_document_id=sid,source=SOURCE,jurisdiction='GB',source_url=URL,source_record_id=RECORD,
         source_sha256=digest,raw_source_sha256=f['raw_source_sha256'],raw_source_bytes=f['raw_source_bytes'],
         source_payload_kind='factual_extract_only_no_raw_html',license_url=TERMS,acceptable_use_policy_url=AUP,public_source_home=HOME,
         license_status='public filed material lawful use including commercial subject to terms/AUP; facts only; no branding',
         frequency='irregular_second_interim_financial_results_report',coverage_type=cov,coverage_denominator={'disclosed_named_securities_rows':n,'total_reported_securities_value_gbp_thousands':SEC_TOTAL,'balance_sheet_reported_securities_value_gbp_thousands':SEC_TOTAL,'balance_sheet_nav_gbp_thousands':NAV_TOTAL,'printed_subtotals':f['reported_subtotals'],'target_market_denominator':None},
         reported_valuation_currency='GBP',reported_valuation_unit='thousands',native_currency=None,portfolio_as_of_date=ASOF,reported_fund_lei=LEI,rns_number=RNS,
         source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,
         source_vintage_available_from=f['retrieved_at'],retrieved_at=retr,source_report_board_approval_date=APPROVED,
         coverage_limitations=['all 32 named listed equity holdings in this interim source, no asset-class/exposure or market-universe claim','reported percentages based on investment valuation, NOT ownership or NAV weights','all independently corroborated factual tuples; no source share counts or exact security identifiers; country of incorporation is not security denomination or listing location','historical Smithson Investment Trust only; no implied transfer/successor, manager or parent rollup following proposed restructuring; current portfolio not inferred'])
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
             pct_net_assets=None,pct_portfolio=None,reported_weight_basis='total_investments_fair_value',
             frequency=doc['frequency'],coverage_type=cov,aggregation_eligibility='withheld_75_share_class_and_fund_firm_reconciliation'))
        reasons=['reported_name_only_no_exact_security_identifier','no_source_share_count','unreconciled_fund_firm_and_class_overlap','reported_weight_not_ownership_pct','native_security_denomination_unknown','historical_fund_no_successor_rollup']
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
        path=Path(td)/'source.html';t0=time.monotonic();p=subprocess.run(['curl','--silent','--show-error','--max-time','45','--max-filesize',str(MAX_BYTES),'--write-out','%{http_code}','--output',str(path),URL],capture_output=True,text=True,timeout=55)
        raw=path.read_bytes() if path.exists() else b''
        res.update(source_get_count=1,source_elapsed_seconds=round(time.monotonic()-t0,3),http_status=p.stdout.strip(),raw_source_bytes=len(raw),raw_source_sha256=sha256_bytes(raw),retrieved_at=dt.datetime.now(dt.timezone.utc).isoformat())
        if p.returncode or p.stdout.strip()!='200':res['error']='source request rejected; no alternate'
        else:
            try:
                f=parse(raw,res['retrieved_at']);res['staged']=stage(f,out/'staged')
                res['reported_securities_total_gbp_thousands']=SEC_TOTAL;res['balance_sheet_securities_gbp_thousands']=SEC_TOTAL;res['balance_sheet_nav_gbp_thousands']=NAV_TOTAL
                res['indexed_factual_anchor_rows']=len(ANCHORS)
            except (StageError,ValueError,UnicodeError) as exc:
                res['error']=str(exc) if isinstance(exc,StageError) else 'source parsing rejected'
                # Only structural diagnostic: row counts and safe predefined labels,
                # never original source, business prose or any free-form contact data.
                d=TableRows();d.feed(raw.decode('utf-8','replace'));res['diagnostic']={'candidate_headers':sum(head(r) for _,_,r in d.rows),'recognized_subtotals':{g:sum(bool(r and key(r[0])==g) for _,_,r in d.rows) for g in SUBTOTALS}}
    res['position_observations']=res['staged']['counts']['positions'] if res['staged'] else 0
    res['quarantine_rows']=res['position_observations'];receipt.write_bytes(encode(res));return res
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=acquire(a.output);print(json.dumps(r,indent=2,sort_keys=True))
    if not r['staged']:raise SystemExit('No validated observations; diagnostic retained')

