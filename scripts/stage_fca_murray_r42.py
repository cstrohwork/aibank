#!/usr/bin/env python3
"""One bounded FCA NSM Murray International half-year investment valuation schedule.
Printed GBP valuations and source weights only; unidentified native currency and dates remain null."""
import argparse, datetime as dt, json, re, subprocess, tempfile, time
from decimal import Decimal
from pathlib import Path
from international_ownership_stage import StageError, VisibleTextParser, sha256_bytes, stable_id, finalized_bundle, iso_timestamp
from stage_fca_investment_trust import TableRows, encode
from stage_fca_japan_trust import integer,pct
SOURCE='fca_nsm_investment_trust'
FUND='Murray International Trust PLC'
LEI='549300BP77JO5Y8LM553'
RECORD='9c7cbbbf-5b0a-48c8-9e28-54154675bff3'
URL='https://data.fca.org.uk/artefacts/NSM/RNS/'+RECORD+'.html'
HOME='https://data.fca.org.uk/#/nsm/nationalstoragemechanism'
TERMS='https://data.fca.org.uk/artefacts/NSM_Terms_of_Use.pdf'
AUP='https://data.fca.org.uk/artefacts/NSM_General_AUP.pdf'
ASOF='2026-06-30'; PUB='2026-08-07'; RNS='7480P'; APPROVED=None
MAX_BYTES=8*1024*1024
SEC_TOTAL=2162779
NAV_TOTAL=2094665
SCOPE='full_disclosed_mixed_security_valuation_schedule'
SUBTOTALS={'top ten investments':(10,665024,'30.7'),'top twenty investments':(20,1142971,'52.8'),'top thirty investments':(30,1508983,'69.8'),'top forty investments':(40,1811735,'83.8'),'top fifty investments':(50,2064435,'95.5'),'total investments':(58,SEC_TOTAL,'100.0')}
# Independently indexed source factual tuples; all 58 rows.
ANCHORS=json.loads('''[["AbbVie","US",80816,"3.7"],["Philip Morris International","US",76297,"3.5"],["Merck & Co","US",72550,"3.4"],["Johnson & Johnson","US",70808,"3.3"],["Coca-Cola","US",70076,"3.2"],["DBS","Singapore",68563,"3.2"],["Cisco Systems","US",62781,"2.9"],["Bristol-Myers Squibb","US",56938,"2.6"],["Enbridge","Canada",53470,"2.5"],["TotalEnergies","France",52725,"2.4"],["Grupo Asur","Mexico",51738,"2.4"],["British American Tobacco","UK",51447,"2.4"],["Enel","Italy",50481,"2.3"],["Zurich Insurance","Switzerland",50288,"2.3"],["CME Group","US",49876,"2.3"],["Intesa Sanpaolo","Italy",47841,"2.2"],["Veolia Environnement","France",45465,"2.1"],["Taiwan Semiconductor Manufacturing","Taiwan",44459,"2.1"],["Hon Hai Precision Industry","Taiwan",43336,"2.0"],["Medtronic","US",43016,"2.0"],["Verizon Communications","US",40804,"1.9"],["Hong Kong Exchanges","Hong Kong",39410,"1.8"],["Singapore Telecommunications","Singapore",38533,"1.8"],["Tryg","Denmark",38214,"1.8"],["Grupo Financiero Banorte","Mexico",38011,"1.8"],["Sanofi","France",36217,"1.7"],["Unilever","UK & Netherlands",35439,"1.6"],["Union Pacific","US",33785,"1.6"],["Industria de Diseno Textil","Spain",33224,"1.5"],["Lowe's Companies","US",32375,"1.5"],["Shell","UK",32252,"1.5"],["ONEOK","US",31507,"1.4"],["Danone","France",30898,"1.4"],["Rio Tinto","UK",30269,"1.4"],["Telenor","Norway",30231,"1.4"],["Vale do Rio Doce","Brazil",30190,"1.4"],["SCB X","Thailand",30108,"1.4"],["Broadcom Corporation","US",29544,"1.4"],["Ping An Insurance","China",29428,"1.4"],["Siemens","Germany",28325,"1.3"],["Blackstone","US",27973,"1.3"],["Walmart de Mexico","Mexico",27407,"1.3"],["Diageo","UK",27405,"1.3"],["KONE","Finland",26784,"1.2"],["Woodside Energy","Australia",24806,"1.2"],["Pernod-Ricard","France",24754,"1.1"],["Taylor Wimpey","UK",24204,"1.1"],["Fastenal","US",23517,"1.1"],["Samsung Electronics","Korea",23360,"1.1"],["Telefonica Brasil","Brazil",22490,"1.0"],["Pfizer","US",21753,"1.0"],["BHP Group","Australia",21714,"1.0"],["Infosys","India",18788,"0.8"],["Republic of South Africa 7% 28/02/31","South Africa",17757,"0.8"],["HDFC Bank 7.95% 21/09/26","India",5964,"0.3"],["Power Finance Corp 7.63% 14/08/26","India",5958,"0.3"],["Santander 10.375% Non Cum Pref","UK",3744,"0.2"],["Telkom Indonesia","Indonesia",2666,"0.1"]]''')
SUMMARY={'equities':(2129356,'101.7',1942912,'101.1'),'preference shares':(3744,'0.2',3850,'0.2'),'bonds':(29679,'1.4',46450,'2.4'),'total investments':(2162779,'103.3',1993212,'103.7'),'net assets':(2094665,'100.0',1920974,'100.0')}
def norm(s):return ' '.join(s.split()).replace('’',"'").replace('‘',"'")
def key(s):return norm(s).casefold()
def head(r):
    return [key(x).replace(' ','') for x in r]==['security','country',"£'000",'%']
def classification(name):
    if name in ('Republic of South Africa 7% 28/02/31','HDFC Bank 7.95% 21/09/26','Power Finance Corp 7.63% 14/08/26'):return 'reported_bond_label'
    if name=='Santander 10.375% Non Cum Pref':return 'reported_preference_share_label'
    return 'other_named_security_label_not_resolved'
def verify(f):
    rows=f['positions']
    actual=[(key(r['reported_security_name']),key(r['reported_country']),r['reported_value_gbp_thousands'],Decimal(r['reported_pct_investments'])) for r in rows]
    expected=[(key(a),key(b),c,Decimal(d)) for a,b,c,d in ANCHORS]
    if len(rows)!=58 or f['disclosed_row_count']!=58 or len(set(r['reported_security_name'] for r in rows))!=58 or actual!=expected:raise StageError('complete independently indexed tuple roster mismatch')
    if sum(r['reported_value_gbp_thousands'] for r in rows)!=SEC_TOTAL or f['reported_securities_total_gbp_thousands']!=SEC_TOTAL or f['summary_total_investments_gbp_thousands']!=SEC_TOTAL or f['summary_nav_gbp_thousands']!=NAV_TOTAL:raise StageError('reported securities/summary mismatch')
    if f['reported_summary_of_net_assets']!={k:list(v) for k,v in SUMMARY.items()}:raise StageError('summary values mismatch')
    for label,(n,v,w) in SUBTOTALS.items():
        if sum(r['reported_value_gbp_thousands'] for r in rows[:n])!=v or f['reported_subtotals'][label]!={'rows':n,'value_gbp_thousands':v,'pct_investments':w}:raise StageError('printed subtotal mismatch')
        if sum(Decimal(r['reported_pct_investments']) for r in rows[:n])!=Decimal(w):raise StageError('printed rounded subtotal weight mismatch')
    for label,amt in [('reported_bond_label',29679),('reported_preference_share_label',3744),('other_named_security_label_not_resolved',2129356)]:
        if sum(r['reported_value_gbp_thousands'] for r in rows if r['reported_instrument_label_type']==label)!=amt:raise StageError('asset class summary does not reconcile')
    if any(abs(Decimal(r['reported_pct_investments'])-Decimal(r['reported_value_gbp_thousands'])*100/SEC_TOTAL)>Decimal('.11') or r['native_currency'] is not None or r['reported_security_scope']!=SCOPE or r['reported_instrument_label_type']!=classification(r['reported_security_name']) for r in rows):raise StageError('scope/row weight mismatch')
    if f['source_record_id']!=RECORD or f['reported_fund_lei']!=LEI or f['portfolio_as_of_date']!=ASOF or f['source_document_publication_date']!=PUB or f['source_report_board_approval_date']!=APPROVED:raise StageError('fund identity/date mismatch')
    return True
def parse(raw,retrieved):
    if not raw or len(raw)>MAX_BYTES:raise StageError('source budget exceeded')
    text=raw.decode('utf-8','strict');vis=VisibleTextParser();vis.feed(text)
    header=' '.join(vis.values[:100]);alltext=norm(' '.join(vis.values))
    if len(re.findall(r'RNS Number\s*:\s*7480P\s+Murray International Trust PLC\s+0?7 August 2026',header,re.I))!=1 or LEI not in header or not re.search(r'HALF-YEARLY REPORT FOR THE SIX MONTHS ENDED 30 JUNE 2026',header,re.I):raise StageError('publication header or LEI rejected')
    if not re.search(r'Investment Portfolio\s+As at 30 June 2026',alltext,re.I):raise StageError('portfolio title/date rejected')
    t=TableRows();t.feed(text);records=t.rows
    starts=[i for i,(_,_,r) in enumerate(records) if head(r)]
    ends=[i for i,(_,_,r) in enumerate(records) if len(r)==4 and key(r[0])=='total investments' and r[2].replace(',','')==str(SEC_TOTAL)]
    if len(starts)!=1 or len(ends)!=1 or not 0<ends[0]-starts[0]<80:raise StageError('portfolio boundaries rejected')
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
        name=norm(r[0]);parsed=re.sub(r'^Unilever\s*A$','Unilever',name,flags=re.I)
        rows.append(dict(reported_security_name=parsed,reported_security_label=name,reported_country=norm(r[1]),reported_instrument_label_type=classification(parsed),reported_security_scope=SCOPE,reported_value_gbp_thousands=v,reported_pct_investments=w,native_currency=None,source_table=ti,source_row=ri))
    summary={}
    for _,_,r in records:
        if len(r)==5 and key(r[0]) in SUMMARY:
            k=key(r[0]);v=SUMMARY[k]
            if [x.replace(',','') for x in r[1:]]==[str(x) for x in v]:
                if k in summary:raise StageError('ambiguous summary')
                summary[k]=list(v)
    if set(summary)!=set(SUMMARY) or set(subs)!=set(SUBTOTALS):raise StageError('financial summary reconciliation rejected')
    f=dict(source_record_id=RECORD,source_url=URL,reported_fund_name=FUND,reported_fund_lei=LEI,raw_source_sha256=sha256_bytes(raw),raw_source_bytes=len(raw),retrieved_at=retrieved,portfolio_as_of_date=ASOF,source_document_publication_date=PUB,source_report_board_approval_date=APPROVED,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,rns_number=RNS,reported_securities_total_gbp_thousands=SEC_TOTAL,summary_total_investments_gbp_thousands=SEC_TOTAL,summary_nav_gbp_thousands=NAV_TOTAL,reported_summary_of_net_assets=summary,reported_subtotals=subs,disclosed_row_count=len(rows),positions=rows)
    verify(f);return f
def stage(f,out):
    verify(f);n=len(f['positions']);payload=encode(f);digest=sha256_bytes(payload);retr=iso_timestamp(f['retrieved_at'],field='retrieved_at')
    sid=stable_id('source',SOURCE,RECORD,f['raw_source_sha256'],digest)
    holder=stable_id('entity-observation',SOURCE,FUND);cov='full_disclosed_named_securities_valuation_schedule'
    doc=dict(source_document_id=sid,source=SOURCE,jurisdiction='GB',source_url=URL,source_record_id=RECORD,
         source_sha256=digest,raw_source_sha256=f['raw_source_sha256'],raw_source_bytes=f['raw_source_bytes'],
         source_payload_kind='factual_extract_only_no_raw_html',license_url=TERMS,acceptable_use_policy_url=AUP,public_source_home=HOME,
         license_status='public filed material lawful use including commercial subject to terms/AUP; facts only; no branding',
         frequency='semiannual_financial_results_report',coverage_type=cov,coverage_denominator={'disclosed_named_securities_rows':n,'total_reported_securities_value_gbp_thousands':SEC_TOTAL,'summary_reported_securities_value_gbp_thousands':SEC_TOTAL,'summary_nav_gbp_thousands':NAV_TOTAL,'printed_subtotals':f['reported_subtotals'],'summary_of_net_assets':f['reported_summary_of_net_assets'],'target_market_denominator':None},
         reported_valuation_currency='GBP',reported_valuation_unit='thousands',native_currency=None,portfolio_as_of_date=ASOF,reported_fund_lei=LEI,rns_number=RNS,
         source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,
         source_vintage_available_from=f['retrieved_at'],retrieved_at=retr,source_report_board_approval_date=APPROVED,
         coverage_limitations=['all 58 named mixed-security valuations in this interim source; report summary identifies equities, preference and bonds; no exposure or market-universe claim','reported percentages based on investment valuation, NOT ownership or NAV weights','all independently corroborated factual tuples; no source share counts or exact security identifiers; reported country is not security denomination, incorporation or listing location','Murray International Trust named portfolio only; no fund/firm/manager/parent rollup; current portfolio not inferred'])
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
        reasons=['reported_name_only_no_exact_security_identifier','no_source_share_count','unreconciled_fund_firm_and_class_overlap','reported_weight_not_ownership_pct','native_security_denomination_unknown','unreconciled_fund_class_or_parent']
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
                res['reported_securities_total_gbp_thousands']=SEC_TOTAL;res['summary_total_investments_gbp_thousands']=SEC_TOTAL;res['summary_nav_gbp_thousands']=NAV_TOTAL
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

