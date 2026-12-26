#!/usr/bin/env python3
"""One exact disjoint North American Income Trust FCA RNS annual schedule; source-only factual extraction."""
import datetime as dt,json,subprocess,tempfile,sys,time,re
from pathlib import Path
from decimal import Decimal
from html.parser import HTMLParser
from stage_fca_tr1_sample import Tables,TERMS,AUP,HOME
from international_ownership_stage import StageError,sha256_bytes,stable_id,finalized_bundle
SRC='fca_nsm_investment_trust';RID='d4b767ad-d578-41ec-88ae-6b6b20178fed';URL='https://data.fca.org.uk/artefacts/NSM/RNS/'+RID+'.html'
FUND='The North American Income Trust plc'; LEI='5493007GCUW7G2BKY360'; ASOF='2026-01-31'; PUB='2026-04-24'; BOARD='2026-04-23'
EXPECTED=[["Chevron",22578,"4.5"],["Philip Morris",19622,"4.0"],["Johnson & Johnson",18223,"3.7"],["CVS Health",16307,"3.3"],["PNC Financial Services",16284,"3.3"],["Morgan Stanley",15993,"3.2"],["Lamar Advertising",14957,"3.0"],["Enbridge",14231,"2.9"],["Goldman Sachs",13636,"2.8"],["Xcel Energy",13299,"2.7"],["Gaming & Leisure Properties",13038,"2.6"],["CMS Energy",13019,"2.6"],["Verizon Communications",12974,"2.6"],["Citigroup",12647,"2.6"],["Progressive",12123,"2.4"],["Medtronic",11259,"2.3"],["CME Group",10532,"2.1"],["The Walt Disney Company",10281,"2.1"],["Union Pacific",10275,"2.1"],["Eaton",10247,"2.1"],["RTX",10247,"2.1"],["Texas Instruments",10214,"2.1"],["Bristol-Myers Squibb",10027,"2.0"],["Restaurant Brands International",9765,"2.0"],["Home Depot",9554,"1.9"],["OneMain",9546,"1.9"],["Lam Research",9357,"1.9"],["Broadcom",9057,"1.8"],["Bank of New York Mellon",8740,"1.8"],["Alphabet",8386,"1.7"],["U.S. Bancorp",8178,"1.7"],["Abbott Laboratories",7966,"1.6"],["Nike",7886,"1.6"],["Amphenol",7871,"1.6"],["Zoetis",7730,"1.6"],["American Express",7703,"1.6"],["Trane Technologies",7655,"1.5"],["Coca-Cola",7634,"1.5"],["Royal Caribbean Cruises",7106,"1.4"],["Emerson Electric",6964,"1.4"],["AbbVie",6500,"1.3"],["Intuit",5453,"1.1"],["Accenture",4802,"1.0"],["Microsoft",4704,"1.0"],["Dell Technologies",4587,"0.9"],["Comcast",4339,"0.9"],["Garmin",2207,"0.4"],["Versant Media",190,"0.0"]]
SUBTOTALS={'Ten largest investments':165130,'Twenty largest investments':281525,'Thirty largest investments':376418,'Forty largest investments':453111}
def encode(d):return (json.dumps(d,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode()
def dec(x):return Decimal(x.replace(',','').replace('%','').strip())
class Plain(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[]
    def handle_data(self,data):self.parts.append(data)
def parse(raw,retrieved):
    if not 0<len(raw)<=2*1024*1024:raise StageError('source budget')
    tx=raw.decode('utf-8','strict');t=Tables();t.feed(tx);p=Plain();p.feed(tx);plain=' '.join(' '.join(p.parts).split()).casefold()
    if any(v not in plain for v in ('7395b',FUND.casefold(),LEI.casefold(),'24 april 2026','23 april 2026','investment portfolio as at 31 january 2026')):raise StageError('identity or header date mismatch')
    hs=[i for i,r in enumerate(t.rows) if len(r)==4 and r[0]=='Company' and r[1]=='Industry classification' and r[2].replace('’',"'")=="£'000" and r[3]=='portfolio']
    if len(hs)!=1:raise StageError('ambiguous full schedule header')
    actual=[];seen=set();total=False
    for r in t.rows[hs[0]+1:hs[0]+70]:
        if not any(r):continue
        if len(r)!=4:raise StageError('unexpected schedule shape')
        if r[0] in SUBTOTALS:
            if dec(r[2])!=SUBTOTALS[r[0]] or sum(z['value_gbp_thousands'] for z in actual)!=SUBTOTALS[r[0]]:raise StageError('subtotal reconciliation')
            seen.add(r[0]);continue
        if r[0]=='Total investments':
            if dec(r[2])!=485893 or dec(r[3])!=Decimal('98.2'):raise StageError('investment total')
            total=True;break
        if len(actual)>=len(EXPECTED):raise StageError('too many rows')
        e=EXPECTED[len(actual)]
        if (r[0],dec(r[2]),dec(r[3]))!=(e[0],e[1],Decimal(e[2])):raise StageError('independently indexed factual tuple mismatch')
        actual.append(dict(name=r[0],industry_reported=r[1],value_gbp_thousands=e[1],weight_total_assets_pct=e[2]))
    if not total or seen!=set(SUBTOTALS) or len(actual)!=48 or sum(r['value_gbp_thousands'] for r in actual)!=485893:raise StageError('full scope count or amount mismatch')
    if not any(r and r[0]=='Total assets' and '494721' in [v.replace(',','').strip() for v in r] for r in t.rows):raise StageError('portfolio total assets absent')
    if not any(r and r[0].startswith('Investments held at fair value through profit or loss') and '485893' in [v.replace(',','').strip() for v in r] for r in t.rows):raise StageError('balance sheet investments absent')
    return dict(source_record_id=RID,source_url=URL,source_html_bytes=len(raw),raw_source_sha256=sha256_bytes(raw),retrieved_at=retrieved,portfolio_as_of_date=ASOF,board_approval_date=BOARD,source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,source_frequency='annual_financial_report',fund=FUND,reported_fund_lei=LEI,rns_number='7395B',investment_total_gbp_thousands=485893,total_assets_gbp_thousands=494721,scope='complete named investment portfolio schedule; 98.2% of reported total assets; no lookthrough',rows=actual)
def stage(f,out):
    if f['source_record_id']!=RID or f['fund']!=FUND or f['portfolio_as_of_date']!=ASOF or f['source_document_publication_date']!=PUB or len(f['rows'])!=48 or [list(r[k] for k in ('name','value_gbp_thousands','weight_total_assets_pct')) for r in f['rows']]!=EXPECTED:raise StageError('replay mismatch')
    payload=encode(f);s=sha256_bytes(payload);docid=stable_id('source',SRC,RID,s);holder=stable_id('entity-observation',SRC,FUND)
    doc=dict(source_document_id=docid,source=SRC,source_url=URL,source_record_id=RID,source_sha256=s,raw_source_sha256=f['raw_source_sha256'],raw_source_bytes=f['source_html_bytes'],retrieved_at=f['retrieved_at'],portfolio_as_of_date=ASOF,source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,board_approval_date=BOARD,source_payload_kind='redacted_source_factual_extract',coverage_type='complete_named_investment_portfolio_schedule',frequency='annual_financial_report',source_vintage_available_from=f['retrieved_at'],license_url=TERMS,acceptable_use_policy_url=AUP,public_source_home=HOME)
    ent=[dict(entity_observation_id=holder,reported_name=FUND,reported_lei=LEI,entity_type='investment_trust',ultimate_parent_id=None)]
    sec=[];pos=[];qu=[]
    for r in f['rows']:
        sid=stable_id('security-observation',SRC,r['name']);pid=stable_id('position',docid,sid)
        sec.append(dict(security_id=sid,reported_name=r['name'],reported_isin=None,reported_share_class=None,identity_resolution_status='unresolved_name_only'))
        pos.append(dict(position_id=pid,holder_observation_id=holder,security_id=sid,source_document_id=docid,source=SRC,reported_holder_name=FUND,reported_security_name=r['name'],portfolio_as_of_date=ASOF,source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,shares=None,native_currency=None,valuation_currency='GBP',market_value=str(r['value_gbp_thousands']*1000),reported_value_gbp_thousands=r['value_gbp_thousands'],reported_total_assets_weight_pct=r['weight_total_assets_pct'],reported_industry=r['industry_reported'],reported_isin=None,reported_share_class=None,parent_rollup_status='unknown_not_inferred',ultimate_parent_id=None,aggregation_eligibility='withheld_75_security_class_lineage',frequency='annual_financial_report',coverage_type='complete_named_investment_portfolio_schedule',source_vintage_available_from=f['retrieved_at']))
        qu.append(dict(position_id=pid,source_document_id=docid,reason='name_only_security_class_and_lineage_unresolved',source=SRC))
    b=finalized_bundle(out,SRC,payload,'.json',doc,pos,ent,sec,qu,f['retrieved_at']);mp=b/'manifest.json';return dict(counts=json.loads(mp.read_text())['counts'],manifest_path=str(mp.relative_to(out)),manifest_sha256=sha256_bytes(mp.read_bytes()),source_payload_sha256=s)
def acquire(out):
    out.mkdir(parents=True,exist_ok=True);rp=out/'receipt.json'
    if rp.exists():
        r=json.loads(rp.read_text());e=r['staged'];f=json.loads(((out/'staged'/e['manifest_path']).parent/'source.json').read_text());assert stage(f,out/'staged')==e;return r
    if any(out.iterdir()):raise StageError('incomplete output; do not retry')
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'raw';start=time.monotonic();c=subprocess.run(['curl','--silent','--show-error','--max-time','45','--max-filesize','2097152','--write-out','%{http_code}','--output',str(p),URL],capture_output=True,text=True,timeout=55)
        raw=p.read_bytes() if p.exists() else b'';r=dict(source=SRC,source_record_id=RID,source_url=URL,http_status=c.stdout.strip(),source_get_count=1,raw_source_bytes=len(raw),raw_source_sha256=sha256_bytes(raw),source_elapsed_seconds=time.monotonic()-start,selection_denominator=1,attempted_records=1,canonical_eligible_rows=0,canonical_merge_performed=False,raw_payload_redistributed=False)
        try:
            if c.returncode or c.stdout.strip()!='200':raise StageError('source GET failed; stop')
            f=parse(raw,dt.datetime.now(dt.timezone.utc).isoformat());r.update(staged=stage(f,out/'staged'),position_observations=48,quarantine_rows=48,reported_value_gbp_thousands=485893,reported_total_assets_gbp_thousands=494721,source_document_publication_date=PUB)
        except Exception as e:
            r.update(position_observations=0,quarantine_rows=0,error=type(e).__name__+': '+str(e)[:130])
        rp.write_bytes(encode(r))
    return r
if __name__=='__main__':
    r=acquire(Path(sys.argv[1]));print(json.dumps(r,indent=2));assert r['position_observations']==48
