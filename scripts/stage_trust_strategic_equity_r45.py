#!/usr/bin/env python3
"""One exact disjoint Strategic Equity Capital FCA PRN report, full listed-equity schedule only."""
import datetime as dt,json,subprocess,tempfile,sys,time
from pathlib import Path
from decimal import Decimal
from stage_fca_tr1_sample import Tables,TERMS,AUP,HOME
from international_ownership_stage import StageError,sha256_bytes,stable_id,finalized_bundle
SRC='fca_nsm_investment_trust';RID='3917916e-d100-40ee-855b-682ec7489fce';URL='https://data.fca.org.uk/artefacts/NSM/PRN/'+RID+'.html'
FUND='Strategic Equity Capital plc'; ASOF='2026-06-30'; BOARD='2026-09-22'
EXPECTED=[('TruFin',7805,16562,'13.6','12.9'),('Netcall',11284,13002,'10.7','10.1'),('Diaceutics',10482,11534,'9.5','8.9'),('Brooks Macdonald',16341,11050,'9.1','8.6'),('Costain Group',4037,9065,'7.4','7.0'),('ActiveOps',6274,9001,'7.4','7.0'),('Everplay Group',8481,8952,'7.3','6.9'),('Tribal Group',9617,8361,'6.9','6.5'),('Fintel',7716,7157,'5.9','5.6'),('XPS Pensions Group',3030,6508,'5.3','5.0'),('Next 15 Group',8218,6284,'5.2','4.9'),('Watkin Jones',6034,3920,'3.2','3.0'),('Iomart Group',26451,3509,'2.9','2.7'),('Elixirr International',3528,3203,'2.6','2.5'),('Eagle Eye Solutions',2297,2486,'2.0','1.9'),('Ten Lifestyle Group',1292,1270,'1.0','1.0')]
def encode(d):return (json.dumps(d,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode()
def dec(x):return Decimal(x.replace(',','').replace('%','').strip())
def parse(raw,retrieved):
    if not 0<len(raw)<=2*1024*1024:raise StageError('source budget')
    tx=raw.decode('utf-8','strict');t=Tables();t.feed(tx)
    hs=[i for i,r in enumerate(t.rows) if len(r)==8 and r[0]=='Company' and 'Date of first Investment' in r[2] and '30 June 2026' in r[5]]
    if len(hs)!=1:raise StageError('ambiguous full equity roster header')
    i=hs[0];rs=t.rows[i+1:i+17]
    if len(rs)!=16:raise StageError('source count')
    actual=[]
    for r,e in zip(rs,EXPECTED):
        if len(r)!=8 or (r[0],dec(r[3]),dec(r[4]),dec(r[5]),dec(r[7]))!=(e[0],e[1],e[2],Decimal(e[3]),Decimal(e[4])):raise StageError('independent source tuple mismatch')
        actual.append(dict(name=r[0],sector=r[1],first_investment_month_reported=r[2],cost_gbp_thousands=e[1],value_gbp_thousands=e[2],weight_invested_portfolio_pct=e[3],weight_nav_pct=e[4]))
    total=t.rows[i+17]
    if total[0]!='Total investments' or '121864' not in [x.replace(',','').strip() for x in total]:raise StageError('schedule total')
    if sum(r['value_gbp_thousands'] for r in actual)!=121864:raise StageError('total sum')
    if not any(r and r[0].startswith('Investments held at fair value through profit or loss') and any(x.replace(',','').strip()=='121864' for x in r) for r in t.rows):raise StageError('balance sheet total')
    if not any(r and r[0]=='Net assets' and any(x.replace(',','').strip()=='128941' for x in r) for r in t.rows):raise StageError('balance sheet NAV')
    return dict(source_record_id=RID,source_url=URL,source_html_bytes=len(raw),raw_source_sha256=sha256_bytes(raw),retrieved_at=retrieved,portfolio_as_of_date=ASOF,board_approval_date=BOARD,source_document_publication_date=None,original_public_filing_date=None,latest_position_specific_amendment_date=None,source_frequency='annual_financial_report',fund=FUND,investment_total_gbp_thousands=121864,nav_gbp_thousands=128941,scope='complete named quoted-equity investments schedule; cash and liquidity excluded; no portfolio lookthrough',rows=actual)
def stage(f,out):
    if f['source_record_id']!=RID or f['fund']!=FUND or f['portfolio_as_of_date']!=ASOF or len(f['rows'])!=16 or [tuple(r[k] for k in ('name','cost_gbp_thousands','value_gbp_thousands','weight_invested_portfolio_pct','weight_nav_pct')) for r in f['rows']]!=EXPECTED:raise StageError('replay mismatch')
    payload=encode(f);s=sha256_bytes(payload);docid=stable_id('source',SRC,RID,s);holder=stable_id('entity-observation',SRC,FUND)
    doc=dict(source_document_id=docid,source=SRC,source_url=URL,source_record_id=RID,source_sha256=s,raw_source_sha256=f['raw_source_sha256'],raw_source_bytes=f['source_html_bytes'],retrieved_at=f['retrieved_at'],portfolio_as_of_date=ASOF,source_document_publication_date=None,original_public_filing_date=None,latest_position_specific_amendment_date=None,board_approval_date=BOARD,source_payload_kind='redacted_source_factual_extract',coverage_type='complete_named_quoted_equity_schedule',frequency='annual_financial_report',source_vintage_available_from=f['retrieved_at'],license_url=TERMS,acceptable_use_policy_url=AUP,public_source_home=HOME)
    ent=[dict(entity_observation_id=holder,reported_name=FUND,entity_type='investment_trust',ultimate_parent_id=None)]
    sec=[];pos=[];qu=[]
    for r in f['rows']:
        sid=stable_id('security-observation',SRC,r['name']);pid=stable_id('position',docid,sid)
        sec.append(dict(security_id=sid,reported_name=r['name'],reported_isin=None,reported_share_class=None,identity_resolution_status='unresolved_name_only'))
        pos.append(dict(position_id=pid,holder_observation_id=holder,security_id=sid,source_document_id=docid,source=SRC,reported_holder_name=FUND,reported_security_name=r['name'],portfolio_as_of_date=ASOF,source_document_publication_date=None,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,shares=None,native_currency=None,valuation_currency='GBP',market_value=str(r['value_gbp_thousands']*1000),reported_value_gbp_thousands=r['value_gbp_thousands'],reported_cost_gbp_thousands=r['cost_gbp_thousands'],reported_portfolio_weight_pct=r['weight_invested_portfolio_pct'],reported_nav_weight_pct=r['weight_nav_pct'],reported_first_investment_month=r['first_investment_month_reported'],reported_isin=None,reported_share_class=None,parent_rollup_status='unknown_not_inferred',ultimate_parent_id=None,aggregation_eligibility='withheld_75_security_class_lineage',frequency='annual_financial_report',coverage_type='complete_named_quoted_equity_schedule',source_vintage_available_from=f['retrieved_at']))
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
            f=parse(raw,dt.datetime.now(dt.timezone.utc).isoformat());r.update(staged=stage(f,out/'staged'),position_observations=16,quarantine_rows=16,reported_value_gbp_thousands=121864,reported_nav_gbp_thousands=128941,source_document_publication_date=None)
        except Exception as e:
            r.update(position_observations=0,quarantine_rows=0,error=type(e).__name__+': '+str(e)[:130])
        rp.write_bytes(encode(r))
    return r
if __name__=='__main__':
    r=acquire(Path(sys.argv[1]));print(json.dumps(r,indent=2));assert r['position_observations']==16
