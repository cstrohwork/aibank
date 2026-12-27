#!/usr/bin/env python3
"""One disjoint Polar Capital Technology Trust annual full ranked schedule, source-only factual extraction."""
import datetime as dt,json,subprocess,tempfile,sys,time,re
from pathlib import Path
from decimal import Decimal
from html.parser import HTMLParser
from stage_fca_tr1_sample import Tables,TERMS,AUP,HOME
from international_ownership_stage import StageError,sha256_bytes,stable_id,finalized_bundle
SRC='fca_nsm_investment_trust';RID='8f77657b-dc1e-4c86-b62e-958de750244e';URL='https://data.fca.org.uk/artefacts/NSM/RNS/'+RID+'.html'
FUND='Polar Capital Technology Trust PLC'; ASOF='2026-04-30'; PUB='2026-07-10'; BOARD='2026-07-09'
EXPECTED={"1":["Nvidia",650148,"8.9"],"2":["Alphabet",620791,"8.5"],"3":["Taiwan Semiconductor",373653,"5.1"],"4":["Broadcom",360179,"4.9"],"5":["Advanced Micro Devices",278760,"3.8"],"6":["Samsung Electronics",190947,"2.6"],"7":["Apple",177040,"2.4"],"8":["Meta Platforms",174315,"2.4"],"91":["Radware",5937,"0.1"],"92":["MDA Space",4563,"0.1"],"93":["Impinj",4017,"0.1"],"94":["Axon Enterprise",3576,"0.1"],"95":["Astroscale",3464,"-"],"96":["Xometry",3140,"-"],"97":["Cermetek Microelectronics",None,"-"]}
TOTAL=6846646; NAV=7324872
def encode(d):return (json.dumps(d,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode()
def dec(x):return Decimal(x.replace(',','').replace('%','').strip())
def amount(x):
    return None if x.strip() in ('-','–','—') else int(dec(x))
def pct(x):
    return '-' if x.strip() in ('-','–','—') else str(dec(x))
class Plain(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[]
    def handle_data(self,data):self.parts.append(data)
def verify_rows(rows):
    if len(rows)!=97 or [r['rank'] for r in rows]!=list(range(1,98)) or len({r['name'] for r in rows})!=97:raise StageError('full ranked scope mismatch')
    vals=[r['value_gbp_thousands'] for r in rows]
    if vals[-1] is not None or any(v is None or v<=0 for v in vals[:-1]) or sum(v for v in vals if v is not None)!=TOTAL or sum(vals[:90])!=6821949:raise StageError('portfolio total, top90 subtotal or dash mismatch')
    for rank,w in EXPECTED.items():
        r=rows[int(rank)-1]
        if [r['name'],r['value_gbp_thousands'],r['weight_net_assets_pct']]!=w:raise StageError('indexed witness mismatch rank '+rank)
    return True
def parse(raw,retrieved):
    if not 0<len(raw)<=2*1024*1024:raise StageError('source budget')
    tx=raw.decode('utf-8','strict');t=Tables();t.feed(tx);p=Plain();p.feed(tx);plain=' '.join(' '.join(p.parts).split()).casefold()
    if any(v not in plain for v in ('7842l',FUND.casefold(),'10 july 2026','9 july 2026','full portfolio as at 30 april 2026','portfolio comprised 97')):raise StageError('identity, denominator or header date mismatch')
    starts=[i for i,r in enumerate(t.rows) if len(r)==9 and r[0]=='1' and r[2]=='Nvidia']
    if len(starts)!=1:raise StageError('ambiguous full schedule header')
    actual=[];total=False;nav=False
    for r in t.rows[starts[0]:starts[0]+150]:
        if not any(r):continue
        if r[0].isdecimal():
            if len(r)!=9 or int(r[0])!=len(actual)+1 or not all(r[k] for k in (2,3,4,5,7)):raise StageError('unexpected schedule shape')
            actual.append(dict(rank=int(r[0]),name=r[2],industry_reported=r[3],region_reported=r[4],value_gbp_thousands=amount(r[5]),weight_net_assets_pct=pct(r[7]),source_valuation_token=r[5],source_weight_token=r[7]))
        elif 'Total equities' in r:
            if '6,846,646' not in r or '93.5' not in r:raise StageError('investment total mismatch')
            total=True
        elif 'Total net assets' in r:
            if '7,324,872' not in r or '100.0' not in r:raise StageError('NAV total mismatch')
            nav=True;break
        elif not any(x.startswith('Top ') and 'investments' in x for x in r) and not any('Ranking' in x or '30 April 2026' in x or 'Value of holding' in x or '2026'==x for x in r) and 'Other net assets' not in r:raise StageError('unexpected row in ranked schedule')
    if not total or not nav:raise StageError('full totals absent')
    verify_rows(actual)
    if not any(r and r[0]=='Closing fair value' and '6,846,646' in r for r in t.rows):raise StageError('independent financial statement investment total absent')
    return dict(source_record_id=RID,source_url=URL,source_html_bytes=len(raw),raw_source_sha256=sha256_bytes(raw),retrieved_at=retrieved,portfolio_as_of_date=ASOF,board_approval_date=BOARD,source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,source_frequency='annual_financial_report',fund=FUND,reported_fund_lei=None,rns_number='7842L',investment_total_gbp_thousands=TOTAL,total_net_assets_gbp_thousands=NAV,scope='complete named equity investment roster; 97 ranked rows; 96 priced rows plus explicit dash-valued residual; 93.5% net assets; no lookthrough; prior comparison is not complete prior-date roster',rows=actual)
def stage(f,out):
    if f['source_record_id']!=RID or f['fund']!=FUND or f['portfolio_as_of_date']!=ASOF or f['source_document_publication_date']!=PUB or f['investment_total_gbp_thousands']!=TOTAL or not verify_rows(f['rows']):raise StageError('replay mismatch')
    payload=encode(f);s=sha256_bytes(payload);docid=stable_id('source',SRC,RID,s);holder=stable_id('entity-observation',SRC,FUND)
    doc=dict(source_document_id=docid,source=SRC,source_url=URL,source_record_id=RID,source_sha256=s,raw_source_sha256=f['raw_source_sha256'],raw_source_bytes=f['source_html_bytes'],retrieved_at=f['retrieved_at'],portfolio_as_of_date=ASOF,source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,board_approval_date=BOARD,source_payload_kind='redacted_source_factual_extract',coverage_type='complete_named_investment_portfolio_schedule',frequency='annual_financial_report',source_vintage_available_from=f['retrieved_at'],license_url=TERMS,acceptable_use_policy_url=AUP,public_source_home=HOME)
    ent=[dict(entity_observation_id=holder,reported_name=FUND,reported_lei=None,entity_type='investment_trust',ultimate_parent_id=None)]
    sec=[];pos=[];qu=[]
    for r in f['rows']:
        sid=stable_id('security-observation',SRC,r['name']);pid=stable_id('position',docid,sid)
        sec.append(dict(security_id=sid,reported_name=r['name'],reported_isin=None,reported_share_class=None,identity_resolution_status='unresolved_name_only'))
        pos.append(dict(position_id=pid,holder_observation_id=holder,security_id=sid,source_document_id=docid,source=SRC,reported_holder_name=FUND,reported_security_name=r['name'],portfolio_as_of_date=ASOF,source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,shares=None,native_currency=None,valuation_currency='GBP',market_value=str(r['value_gbp_thousands']*1000) if r['value_gbp_thousands'] is not None else None,reported_value_gbp_thousands=r['value_gbp_thousands'],reported_net_assets_weight_pct=None if r['weight_net_assets_pct']=='-' else r['weight_net_assets_pct'],source_reported_valuation_token=r['source_valuation_token'],source_reported_weight_token=r['source_weight_token'],reported_rank=r['rank'],reported_region=r['region_reported'],reported_industry=r['industry_reported'],reported_isin=None,reported_share_class=None,parent_rollup_status='unknown_not_inferred',ultimate_parent_id=None,aggregation_eligibility='withheld_75_security_class_lineage',frequency='annual_financial_report',coverage_type='complete_named_investment_portfolio_schedule',source_vintage_available_from=f['retrieved_at']))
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
            f=parse(raw,dt.datetime.now(dt.timezone.utc).isoformat());r.update(staged=stage(f,out/'staged'),position_observations=97,quarantine_rows=97,reported_value_gbp_thousands=TOTAL,reported_total_net_assets_gbp_thousands=NAV,source_document_publication_date=PUB)
        except Exception as e:
            r.update(position_observations=0,quarantine_rows=0,error=type(e).__name__+': '+str(e)[:130])
        rp.write_bytes(encode(r))
    return r
if __name__=='__main__':
    r=acquire(Path(sys.argv[1]));print(json.dumps(r,indent=2,sort_keys=True));assert r['position_observations']==97
