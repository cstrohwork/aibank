#!/usr/bin/env python3
"""One exact Baillie Gifford China Growth Trust half-year full named investment schedule; source-only factual extraction."""
import datetime as dt,json,subprocess,tempfile,sys,time,re
from pathlib import Path
from decimal import Decimal
from html.parser import HTMLParser
from stage_fca_tr1_sample import Tables,TERMS,AUP,HOME
from international_ownership_stage import StageError,sha256_bytes,stable_id,finalized_bundle
SRC='fca_nsm_investment_trust';RID='91cde9c5-174b-46b0-958e-af5fe8f1cf2b';URL='https://data.fca.org.uk/artefacts/NSM/RNS/'+RID+'.html'
FUND='Baillie Gifford China Growth Trust plc'; LEI='213800KOK5G3XYI7ZX18'; ASOF='2026-07-31'; PUB='2026-09-23'; BOARD='2026-09-22'
EXPECTED=[["ByteDance",27199,"14.1","⁋"],["Tencent",18909,"9.8",""],["Alibaba Group",10713,"5.6",""],["CATL",7452,"3.9",""],["Ping An Insurance",6097,"3.2",""],["RedNote",4982,"2.6","⁋"],["China Construction Bank Corporation",4970,"2.6",""],["Kweichow Moutai",4942,"2.6",""],["China Merchants Bank",4821,"2.5",""],["PDD Holdings",4736,"2.5",""],["Zijin Mining Group",4634,"2.4",""],["Pop Mart",3730,"1.9",""],["NetEase",3715,"1.9",""],["Naura Technology GP",3326,"1.7",""],["Meituan",3213,"1.7",""],["Weichai Power",3162,"1.6",""],["BYD",3153,"1.6",""],["Midea Group",2995,"1.6",""],["PetroChina",2918,"1.5",""],["Zhongji Innolight",2821,"1.5",""],["BeOne Medicines",2809,"1.5",""],["Cambricon Technologies",2666,"1.4",""],["Luxshare Precision Industry Co.",2492,"1.3",""],["Hygon Information Technology",2464,"1.3",""],["Advanced Micro-Fabrication Equipment",2459,"1.3",""],["H World Group",2440,"1.3",""],["China Yangtze Power",2381,"1.2",""],["Centre Testing International",2062,"1.1",""],["ANTA Sports Products",2019,"1.0",""],["Jiangsu Azure",2017,"1.0",""],["Shenzhen Inovance Technology",1985,"1.0",""],["China Oilfield Services",1955,"1.0",""],["Wanhua Chemical Group",1943,"1.0",""],["Anhui Conch Cement",1929,"1.0",""],["Fuyao Glass Industry Group",1882,"1.0",""],["Atour Lifestyle Holdings Limited",1851,"1.0","†"],["Sunny Optical Technology",1698,"0.9",""],["Anker Innovations",1656,"0.9",""],["Sungrow Power Supply",1592,"0.8",""],["BOE Technology",1567,"0.8",""],["ENN Energy",1506,"0.8",""],["Luckin Coffee",1415,"0.7","†"],["Laopu Gold",1301,"0.7",""],["Shenzhou International",1256,"0.7",""],["DSBJ",1169,"0.6",""],["Yifeng Pharmacy Chain",1103,"0.6",""],["Zhejiang Sanhua Intelligent Controls",1100,"0.6",""],["Shandong Sinocera Functional Material",1083,"0.6",""],["DiDi Global",1073,"0.6","†"],["Montage Technology",1048,"0.5",""],["Tianqi Lithium",1046,"0.5",""],["Zijin Gold International",1030,"0.5",""],["Horizon Robotics",1026,"0.5",""],["Innovent Biologics",908,"0.5",""],["Air China",884,"0.5",""],["Minth",839,"0.4",""],["SG Micro Corp",755,"0.4",""],["Inner Mongolia Xingye Mining",688,"0.3",""],["Ganfeng Lithium Group",604,"0.3",""],["MiniMax",262,"0.1",""],["New Horizon Health",None,"0.0","#"]]
TOTAL=190451; ASSETS=192533; NAV=184668
MARKERS={'':'','⁋':'unlisted_private_company','†':'includes_ADR','\u0023':'delisted_2025-10-27'}
def encode(d):return (json.dumps(d,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode()
def dec(x):return Decimal(x.replace(',','').replace('%','').strip())
class Plain(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[]
    def handle_data(self,data):self.parts.append(data)
def parse(raw,retrieved):
    if not 0<len(raw)<=2*1024*1024:raise StageError('source budget')
    tx=raw.decode('utf-8','strict');t=Tables();t.feed(tx);p=Plain();p.feed(tx);plain=' '.join(' '.join(p.parts).split()).casefold()
    if any(v not in plain for v in ('8571v',FUND.casefold(),LEI.casefold(),'23 september 2026','22 september 2026','list of investments at 31 july 2026','interim financial report','denotes unlisted investment','includes investment in american depositary receipt','delisted on 27 october 2025')):raise StageError('identity, footnote or date mismatch')
    hs=[i for i,r in enumerate(t.rows) if len(r)==4 and r[0]=='Name' and r[1]=='Business' and r[2].replace('’',"'")=="Value £'000" and r[3].startswith('% of total assets')]
    if len(hs)!=1:raise StageError('ambiguous complete named investment header')
    actual=[];totals={}
    for r in t.rows[hs[0]+1:hs[0]+85]:
        if not any(r):continue
        if len(r)!=4:raise StageError('unexpected complete schedule row shape')
        if r[0] in ('Total investments','Net liquid assets','Total assets','Borrowings',"Shareholders' funds"):
            totals[r[0]]=r[2:]
            if r[0]=="Shareholders' funds":break
            continue
        if totals or len(actual)>=len(EXPECTED):raise StageError('unexpected named row')
        e=EXPECTED[len(actual)]
        n=r[0].strip();marker=n[-1:] if n[-1:] in MARKERS and n[-1:] else ''
        name=n[:-1].strip() if marker else n
        val=None if r[2].strip() in ('-','–','—') else int(dec(r[2]))
        pct=dec(r[3])
        if (name,val,pct,marker)!=(e[0],e[1],Decimal(e[2]),e[3]):raise StageError('independent indexed factual tuple mismatch row '+str(len(actual)+1))
        actual.append(dict(name=name,value_gbp_thousands=val,weight_total_assets_pct=e[2],reported_scope_marker=marker,reported_scope_note=MARKERS[marker],source_valuation_token=r[2],source_weight_token=r[3]))
    if len(actual)!=len(EXPECTED) or len({r['name'] for r in actual})!=len(actual) or sum(r['value_gbp_thousands'] for r in actual if r['value_gbp_thousands'] is not None)!=TOTAL:raise StageError('complete scope total rows')
    if not all(k in totals for k in ('Total investments','Net liquid assets','Total assets','Borrowings',"Shareholders' funds")) or not all(dec(totals[k][0].strip('()'))==val for k,val in [('Total investments',TOTAL),('Net liquid assets',2082),('Total assets',ASSETS),('Borrowings',7865),("Shareholders' funds",NAV)]) or dec(totals['Total investments'][1])!=Decimal('98.9'):raise StageError('reported totals absent or mismatch')
    if not any(r and r[0].startswith('Investments held at fair value through profit or loss') and '190451' in [v.replace(',','').strip() for v in r] for r in t.rows):raise StageError('independent balance sheet investments absent')
    return dict(source_record_id=RID,source_url=URL,source_html_bytes=len(raw),raw_source_sha256=sha256_bytes(raw),retrieved_at=retrieved,portfolio_as_of_date=ASOF,board_approval_date=BOARD,source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,source_frequency='interim_financial_report',fund=FUND,reported_fund_lei=LEI,rns_number='8571V',investment_total_gbp_thousands=TOTAL,total_assets_gbp_thousands=ASSETS,total_net_assets_gbp_thousands=NAV,scope='complete named investment schedule including 2 unlisted and 3 mixed/ADR marker rows, 1 delisted dash valuation; no inferred equity class, shares, currency or parent; 98.9% of total assets before loans',rows=actual)
def stage(f,out):
    if f['source_record_id']!=RID or f['fund']!=FUND or f['portfolio_as_of_date']!=ASOF or f['source_document_publication_date']!=PUB or len(f['rows'])!=61 or [list(r[k] for k in ('name','value_gbp_thousands','weight_total_assets_pct','reported_scope_marker')) for r in f['rows']]!=EXPECTED:raise StageError('replay mismatch')
    payload=encode(f);s=sha256_bytes(payload);docid=stable_id('source',SRC,RID,s);holder=stable_id('entity-observation',SRC,FUND)
    doc=dict(source_document_id=docid,source=SRC,source_url=URL,source_record_id=RID,source_sha256=s,raw_source_sha256=f['raw_source_sha256'],raw_source_bytes=f['source_html_bytes'],retrieved_at=f['retrieved_at'],portfolio_as_of_date=ASOF,source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,board_approval_date=BOARD,source_payload_kind='redacted_source_factual_extract',coverage_type='complete_named_investment_portfolio_schedule',frequency='interim_financial_report',source_vintage_available_from=f['retrieved_at'],license_url=TERMS,acceptable_use_policy_url=AUP,public_source_home=HOME)
    ent=[dict(entity_observation_id=holder,reported_name=FUND,reported_lei=LEI,entity_type='investment_trust',ultimate_parent_id=None)]
    sec=[];pos=[];qu=[]
    for r in f['rows']:
        sid=stable_id('security-observation',SRC,r['name']);pid=stable_id('position',docid,sid)
        sec.append(dict(security_id=sid,reported_name=r['name'],reported_isin=None,reported_share_class=None,identity_resolution_status='unresolved_name_only'))
        pos.append(dict(position_id=pid,holder_observation_id=holder,security_id=sid,source_document_id=docid,source=SRC,reported_holder_name=FUND,reported_security_name=r['name'],portfolio_as_of_date=ASOF,source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,shares=None,native_currency=None,valuation_currency='GBP',market_value=str(r['value_gbp_thousands']*1000) if r['value_gbp_thousands'] is not None else None,reported_value_gbp_thousands=r['value_gbp_thousands'],reported_total_assets_weight_pct=r['weight_total_assets_pct'],reported_scope_marker=r['reported_scope_marker'],reported_scope_note=r['reported_scope_note'],source_reported_valuation_token=r['source_valuation_token'],source_reported_weight_token=r['source_weight_token'],reported_isin=None,reported_share_class=None,parent_rollup_status='unknown_not_inferred',ultimate_parent_id=None,aggregation_eligibility='withheld_75_security_class_lineage',frequency='interim_financial_report',coverage_type='complete_named_investment_portfolio_schedule',source_vintage_available_from=f['retrieved_at']))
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
            f=parse(raw,dt.datetime.now(dt.timezone.utc).isoformat());r.update(staged=stage(f,out/'staged'),position_observations=61,quarantine_rows=61,reported_value_gbp_thousands=TOTAL,reported_total_assets_gbp_thousands=ASSETS,reported_total_net_assets_gbp_thousands=NAV,source_document_publication_date=PUB)
        except Exception as e:
            r.update(position_observations=0,quarantine_rows=0,error=type(e).__name__+': '+str(e)[:130])
        rp.write_bytes(encode(r))
    return r
if __name__=='__main__':
    r=acquire(Path(sys.argv[1]));print(json.dumps(r,indent=2,sort_keys=True));assert r['position_observations']==61
