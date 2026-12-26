#!/usr/bin/env python3
"""One offline manual indexed factual source stage; does NOT parse or recover original RNS HTML.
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
RECORD='5781704'
URL='https://data.fca.org.uk/artefacts/NSM/RNS/'+RECORD+'.html'
HOME='https://data.fca.org.uk/#/nsm/nationalstoragemechanism'
TERMS='https://data.fca.org.uk/artefacts/NSM_Terms_of_Use.pdf'
AUP='https://data.fca.org.uk/artefacts/NSM_General_AUP.pdf'
ASOF='2025-06-30'; PUB='2025-08-15'; RNS='4224V'; APPROVED='2025-08-14'; RESPONSIBILITY='2025-08-14'
MAX_BYTES=8*1024*1024
PRIOR_FAILED_RAW_SHA='d3f52c92aad1fdf99e895675d4a1963cccd71348deb91e9683cba8e5f5e25977'
PRIOR_FAILED_ARTIFACT=17891015888
SEC_TOTAL=1788727
NAV_TOTAL=1706077
SCOPE='full_disclosed_mixed_security_valuation_schedule'
SUBTOTALS={"top ten investments":(10,594207,"33.2"),"top twenty investments":(20,1004802,"56.2"),"top thirty investments":(30,1322911,"74.0"),"top forty investments":(40,1587946,"88.8"),"top fifty investments":(50,1765958,"98.7"),"total investments":(54,1788727,"100.0")}
# Independently indexed source factual tuples; all 54 rows.
ANCHORS=json.loads('''[["Philip Morris International","USA",85427,"4.8"],["Taiwan Semiconductor Manufacturing","Taiwan",74143,"4.1"],["Broadcom Corporation","USA",69403,"3.9"],["CME Group","USA",60309,"3.4"],["Aeroporto del Sureste","Mexico",60158,"3.4"],["Oversea-Chinese Bank","Singapore",50697,"2.8"],["AbbVie","USA",49021,"2.7"],["BE Semiconductor","Netherlands",48955,"2.7"],["Zurich Insurance","Switzerland",48284,"2.7"],["Cisco Systems","USA",47810,"2.7"],["TotalEnergies","France",44629,"2.5"],["Telus","Canada",44445,"2.5"],["Hong Kong Exchanges","Hong Kong",43993,"2.5"],["Singapore Telecommunications","Singapore",43660,"2.4"],["Enbridge","Canada",43121,"2.4"],["Verizon Communications","USA",40398,"2.3"],["Enel","Italy",40227,"2.3"],["British American Tobacco","UK",38071,"2.1"],["Tryg","Denmark",36628,"2.0"],["Unilever","UK & Netherlands",35423,"2.0"],["Merck","USA",34633,"1.9"],["Mercedes-Benz","Germany",34083,"1.9"],["Sanofi","France",33798,"1.9"],["Johnson & Johnson","USA",32634,"1.8"],["Samsung Electronics","Korea",32611,"1.8"],["Shell","UK",31153,"1.8"],["Bristol-Myers Squibb","USA",30395,"1.7"],["Walmart de Mexico","Mexico",29735,"1.7"],["Danone","France",29707,"1.7"],["Hon Hai Precision Industry","Taiwan",29360,"1.6"],["Diageo","UK",28144,"1.6"],["Telenor","Norway",28141,"1.6"],["Pernod-Ricard","France",27538,"1.5"],["Intesa Sanpaolo","Italy",27205,"1.5"],["Medtronic","USA",26720,"1.5"],["Coca-Cola","USA",26574,"1.5"],["Infosys","India",26262,"1.5"],["Siemens","Germany",26257,"1.5"],["BHP Group","Australia",24444,"1.3"],["Taylor Wimpey","UK",23750,"1.3"],["SCB X","Thailand",23637,"1.3"],["Ping An Insurance","China",23147,"1.3"],["Woodside Energy","Australia",19098,"1.1"],["Telefonica Brasil","Brazil",18868,"1.1"],["Vale do Rio Doce","Brazil",18846,"1.0"],["Telkom Indonesia","Indonesia",17619,"1.0"],["Rio Tinto","Australia",15919,"0.9"],["United Mexican States 5.75% 05/03/26","Mexico",15194,"0.8"],["Republic of South Africa 7% 28/02/31","South Africa",15113,"0.8"],["Petroleos Mexicanos 6.75% 21/09/47","Mexico",10571,"0.6"],["HDFC Bank 7.95% 21/09/26","India",6454,"0.4"],["Power Finance Corp 7.63% 14/08/26","India",6438,"0.4"],["Petroleos Mexicanos 5.5% 27/06/44","Mexico",5893,"0.3"],["Santander 10.375% Non Cum Pref","UK",3984,"0.2"]]''')
SUMMARY={'equities':(1725080,'101.1',1654770,'98.6'),'preference shares':(3984,'0.2',6907,'0.4'),'bonds':(59663,'3.5',103317,'6.1'),'total investments':(1788727,'104.8',1764994,'105.1'),'net assets':(1706077,'100.0',1678849,'100.0')}
def norm(s):return ' '.join(s.split()).replace('’',"'").replace('‘',"'")
def key(s):return norm(s).casefold()
def head(r):
    return [key(x).replace(' ','') for x in r]==['security','country',"£'000",'%']
def classification(name):
    if name in ('United Mexican States 5.75% 05/03/26','Republic of South Africa 7% 28/02/31','Petroleos Mexicanos 6.75% 21/09/47','HDFC Bank 7.95% 21/09/26','Power Finance Corp 7.63% 14/08/26','Petroleos Mexicanos 5.5% 27/06/44'):return 'reported_bond_label'
    if name=='Santander 10.375% Non Cum Pref':return 'reported_preference_share_label'
    return 'other_named_security_label_not_resolved'
def verify(f):
    rows=f['positions']
    actual=[(key(r['reported_security_name']),key(r['reported_country']),r['reported_value_gbp_thousands'],Decimal(r['reported_pct_investments'])) for r in rows]
    expected=[(key(a),key(b),c,Decimal(d)) for a,b,c,d in ANCHORS]
    if len(rows)!=54 or f['disclosed_row_count']!=54 or len(set(r['reported_security_name'] for r in rows))!=54 or actual!=expected:raise StageError('complete independently indexed tuple roster mismatch')
    unilever=[r for r in rows if r['reported_security_name']=='Unilever']
    if len(unilever)!=1 or unilever[0].get('reported_nonadditive_country_valuation_components_gbp_thousands')!={'UK':18581,'Netherlands':16842} or sum(unilever[0]['reported_nonadditive_country_valuation_components_gbp_thousands'].values())!=unilever[0]['reported_value_gbp_thousands']:raise StageError('Unilever footnote component reconciliation rejected')
    if sum(r['reported_value_gbp_thousands'] for r in rows)!=SEC_TOTAL or f['reported_securities_total_gbp_thousands']!=SEC_TOTAL or f['summary_total_investments_gbp_thousands']!=SEC_TOTAL or f['summary_nav_gbp_thousands']!=NAV_TOTAL:raise StageError('reported securities/summary mismatch')
    if f['reported_summary_of_net_assets']!={k:list(v) for k,v in SUMMARY.items()}:raise StageError('summary values mismatch')
    for label,(n,v,w) in SUBTOTALS.items():
        if sum(r['reported_value_gbp_thousands'] for r in rows[:n])!=v or f['reported_subtotals'][label]!={'rows':n,'value_gbp_thousands':v,'pct_investments':w}:raise StageError('printed subtotal mismatch')
        if sum(Decimal(r['reported_pct_investments']) for r in rows[:n])!=Decimal(w):raise StageError('printed rounded subtotal weight mismatch')
    for label,amt in [('reported_bond_label',59663),('reported_preference_share_label',3984),('other_named_security_label_not_resolved',1725080)]:
        if sum(r['reported_value_gbp_thousands'] for r in rows if r['reported_instrument_label_type']==label)!=amt:raise StageError('asset class summary does not reconcile')
    if any(abs(Decimal(r['reported_pct_investments'])-Decimal(r['reported_value_gbp_thousands'])*100/SEC_TOTAL)>Decimal('.11') or r['native_currency'] is not None or r['reported_security_scope']!=SCOPE or r['reported_instrument_label_type']!=classification(r['reported_security_name']) for r in rows):raise StageError('scope/row weight mismatch')
    if f['source_record_id']!=RECORD or f['reported_fund_lei']!=LEI or f['portfolio_as_of_date']!=ASOF or f['source_document_publication_date']!=PUB or f['source_report_board_approval_date']!=APPROVED or f['source_directors_responsibility_statement_date']!=RESPONSIBILITY:raise StageError('fund identity/date mismatch')
    return True
def stage(f,out):
    verify(f);n=len(f['positions']);payload=encode(f);digest=sha256_bytes(payload);retr=iso_timestamp(f['retrieved_at'],field='retrieved_at')
    sid=stable_id('source',SOURCE,RECORD,f['raw_source_sha256'],digest)
    holder=stable_id('entity-observation',SOURCE,FUND);cov='full_disclosed_named_securities_valuation_schedule'
    doc=dict(source_document_id=sid,source=SOURCE,jurisdiction='GB',source_url=URL,source_record_id=RECORD,
         source_sha256=digest,raw_source_sha256=f['raw_source_sha256'],raw_source_bytes=f['raw_source_bytes'],
         source_payload_kind='manual_indexed_factual_extract_only_no_raw_payload',source_validation_method=f['source_validation_method'],raw_text_parser_verified=False,raw_parser_recovered=False,official_indexed_pdf_record_id=f['official_indexed_pdf_record_id'],official_indexed_pdf_urls=f['official_indexed_pdf_urls'],failed_raw_transport_evidence=f['raw_html_failed_transport_evidence'],license_url=TERMS,acceptable_use_policy_url=AUP,public_source_home=HOME,
         license_status='public filed material lawful use including commercial subject to terms/AUP; facts only; no branding',
         frequency='semiannual_financial_results_report',coverage_type=cov,coverage_denominator={'disclosed_named_securities_rows':n,'total_reported_securities_value_gbp_thousands':SEC_TOTAL,'summary_reported_securities_value_gbp_thousands':SEC_TOTAL,'summary_nav_gbp_thousands':NAV_TOTAL,'printed_subtotals':f['reported_subtotals'],'summary_of_net_assets':f['reported_summary_of_net_assets'],'target_market_denominator':None},
         reported_valuation_currency='GBP',reported_valuation_unit='thousands',native_currency=None,portfolio_as_of_date=ASOF,reported_fund_lei=LEI,rns_number=RNS,
         source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,
         source_vintage_available_from=f['retrieved_at'],retrieved_at=retr,source_report_board_approval_date=APPROVED,source_directors_responsibility_statement_date=RESPONSIBILITY,
         coverage_limitations=['all 54 named mixed-security valuations in this interim source; report summary identifies equities, preference and bonds; no exposure or market-universe claim','reported percentages based on investment valuation, NOT ownership or NAV weights','all independently corroborated factual tuples; no source share counts or exact security identifiers; reported country is not security denomination, incorporation or listing location','Murray International Trust named portfolio only; no fund/firm/manager/parent rollup; current portfolio not inferred'])
    entities=[dict(entity_observation_id=holder,reported_name=FUND,reported_lei=LEI,entity_type='reported_investment_trust_fund',canonical_entity_id=None,ultimate_parent_id=None,source_document_id=sid)]
    positions=[];secs=[];q=[]
    for r in f['positions']:
        sec=stable_id('reported-security',SOURCE,RECORD,r['reported_security_scope'],r['reported_security_name'])
        pid=stable_id('position',sid,r['source_table'],r['source_row'])
        secs.append(dict(security_id=sec,source_document_id=sid,reported_security_name=r['reported_security_name'],reported_security_scope=r['reported_security_scope'],reported_issuer_name=None,reported_isin=None,reported_ticker=None,reported_exchange=None,canonical_security_id=None,resolution_status='reported_instrument_label_only_unreconciled'))
        positions.append(dict(r,position_id=pid,source_document_id=sid,source=SOURCE,source_record_id=RECORD,holder_observation_id=holder,
             source_validation_method=f['source_validation_method'],raw_parser_recovered=False,source_coordinates_basis=f['source_coordinates_basis'],reported_holder_name=FUND,reported_holder_lei=LEI,security_id=sec,reported_issuer_name=None,reported_isin=None,reported_ticker=None,reported_share_class=None,
             ultimate_parent_id=None,parent_rollup_status='unknown_not_inferred',portfolio_as_of_date=ASOF,source_document_publication_date=PUB,
             original_public_filing_date=None,latest_position_specific_amendment_date=None,source_vintage_available_from=f['retrieved_at'],source_report_board_approval_date=APPROVED,source_directors_responsibility_statement_date=RESPONSIBILITY,
             effective_or_transaction_date=None,trade_date=None,shares=None,market_value=None,ownership_pct=None,ownership_denominator_shares=None,
             reported_valuation_currency='GBP',reported_valuation_unit='thousands',reported_market_value_gbp=str(r['reported_value_gbp_thousands']*1000),
             pct_net_assets=None,pct_portfolio=None,reported_weight_basis='total_investments_fair_value',
             frequency=doc['frequency'],coverage_type=cov,aggregation_eligibility='withheld_75_share_class_and_fund_firm_reconciliation'))
        reasons=['manual_indexed_facts_raw_parser_not_recovered','reported_name_only_no_exact_security_identifier','no_source_share_count','unreconciled_fund_firm_and_class_overlap','reported_weight_not_ownership_pct','native_security_denomination_unknown','unreconciled_fund_class_or_parent']
        q.append(dict(source_document_id=sid,position_id=pid,security_id=sec,reasons=reasons,disposition='withhold_from_canonical_aggregation'))
    bundle=finalized_bundle(out,SOURCE,payload,'.json',doc,positions,entities,secs,q,retr)
    m=json.loads((bundle/'manifest.json').read_text())
    expected={'source.json':payload,'source_documents.jsonl':encode(doc),'positions.jsonl':b''.join(map(encode,positions)),'entities.jsonl':b''.join(map(encode,entities)),'securities.jsonl':b''.join(map(encode,secs)),'quarantine.jsonl':b''.join(map(encode,q))}
    for nm,raw in expected.items():
        if (bundle/nm).read_bytes()!=raw or m['files'][nm]['sha256']!=sha256_bytes(raw) or m['files'][nm]['bytes']!=len(raw):raise StageError('immutable stage mismatch')
    return dict(manifest_path=str((bundle/'manifest.json').relative_to(out)),manifest_sha256=sha256_bytes((bundle/'manifest.json').read_bytes()),counts=m['counts'],source_payload_sha256=digest)

def manual_acquire(capsule_path,out):
    f=json.loads(capsule_path.read_text())
    if f.get('raw_text_parser_verified') is not False or f.get('raw_parser_recovered') is not False or f.get('raw_source_sha256') is not None or f.get('raw_source_bytes') is not None:raise StageError('manual facts must never claim raw parser recovery')
    if any(f.get(k) is not None for k in ('original_public_filing_date','latest_position_specific_amendment_date','trade_date')):raise StageError('unknown lineage and trade dates must remain null')
    if f['source_validation_method']!='manual_full_facts_crosscheck_official_search_index_PDF_and_RNS' or f['official_indexed_pdf_record_id']!='NI-000127665':raise StageError('unexpected source validation basis')
    if len(f['official_indexed_pdf_urls'])!=5 or any(x['source_table']!=f"indexed_pdf_page_{x['indexed_pdf_page']}" or x['source_row']!=i or x['indexed_schedule_row_ordinal']!=i or x['indexed_pdf_page']!=(15 if i<=30 else 16) for i,x in enumerate(f['positions'],1)):
        raise StageError('indexed factual source coordinates rejected')
    r=stage(f,out/'staged');m=dict(source=SOURCE,source_record_id=RECORD,source_url=URL,source_documents=1,source_position_observations=54,position_observations=54,quarantine_entries=54,canonical_eligible=0,canonical_merge_performed=False,source_requests=0,raw_parser_recovered=False,raw_text_parser_verified=False,source_validation_method=f['source_validation_method'],source_fact_capsule_sha256=sha256_bytes(capsule_path.read_bytes()),staged=r,prior_failed_transports=[17891015888,17892624757],source_reconciliation='independently indexed official PDF RNS same report; one 54-row vintage not two docs; source as-of 2025-06-30; no target-date/fund-count increment; Unilever components nonadditive',raw_payload_redistributed=False)
    cp=out/'receipt.json'
    if cp.exists() and cp.read_bytes()!=encode(m):raise StageError('manual checkpoint mismatch')
    cp.write_bytes(encode(m));return m
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('capsule',type=Path);p.add_argument('output',type=Path);a=p.parse_args();print(json.dumps(manual_acquire(a.capsule,a.output),sort_keys=True))
