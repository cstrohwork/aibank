#!/usr/bin/env python3
"""Bounded public FCA NSM disclosed investment trust portfolio: AJOT H1.
Source equity exposure and investee percent as reported, never ordinary shares
or independently verified denominator; no fund/firm/parent or class inference.
"""
import argparse, datetime as dt, json, re, subprocess, tempfile
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from international_ownership_stage import StageError, VisibleTextParser, sha256_bytes, stable_id, finalized_bundle, iso_timestamp

SOURCE='fca_nsm_investment_trust'
FUND='AVI Japan Opportunity Trust plc'
LEI='894500IJ5QQD7FPT3J73'
RECORD='778c0438-ec03-4e02-bd76-25c0ecfe117d'
URL='https://data.fca.org.uk/artefacts/NSM/RNS/'+RECORD+'.html'
HOME='https://data.fca.org.uk/#/nsm/nationalstoragemechanism'
TERMS='https://data.fca.org.uk/artefacts/NSM_Terms_of_Use.pdf'
AUP='https://data.fca.org.uk/artefacts/NSM_General_AUP.pdf'
INDEPENDENT='https://data.fca.org.uk/artefacts/NSM/DirectUpload/NI-000151759/NI-000151759.pdf'
ASOF='2026-06-30'
PUB='2026-09-17'
RNS='0943V'
MAX_BYTES=8*1024*1024
INDEX=[
  [
    "Sharingtechnology",
    "TSE: 3989",
    "10.6",
    30924,
    40077,
    "25.3",
    "13.8",
    "13.82"
  ],
  [
    "Mitsubishi Logistics",
    "TSE: 9301",
    "10.2",
    31909,
    38842,
    "1.5",
    "75.8",
    "6.36"
  ],
  [
    "Kurabo Industries",
    "TSE: 3106",
    "8.5",
    20497,
    32247,
    "4.1",
    "76.7",
    "3.64"
  ],
  [
    "Eiken Chemical",
    "TSE: 4549",
    "7.0",
    22554,
    26435,
    "6.5",
    "10.2",
    "25.20"
  ],
  [
    "Wacom",
    "TSE: 6727",
    "6.3",
    24533,
    23724,
    "4.9",
    "17.0",
    "6.36"
  ],
  [
    "Foster Electric",
    "TSE: 6794",
    "6.2",
    22035,
    23478,
    "6.6",
    "6.4",
    "8.35"
  ],
  [
    "Sanyo Shokai",
    "TSE: 8011",
    "6.1",
    21775,
    23062,
    "11.9",
    "54.2",
    "7.44"
  ],
  [
    "Maruzen Showa Unyu",
    "TSE: 9068",
    "6.0",
    24699,
    22679,
    "3.2",
    "34.0",
    "5.96"
  ],
  [
    "Broadmedia",
    "TSE: 4347",
    "5.6",
    22802,
    21209,
    "34.2",
    "53.4",
    "5.47"
  ],
  [
    "Atsugi",
    "TSE: 3529",
    "5.4",
    20764,
    20405,
    "24.4",
    "125.0",
    "0.00"
  ],
  [
    "Top ten investments",
    None,
    "71.9",
    242492,
    272158,
    None,
    None,
    None
  ],
  [
    "Asiro",
    "TSE: 7378",
    "4.2",
    17657,
    15969,
    "31.4",
    "14.9",
    "6.53"
  ],
  [
    "Rohto Pharmaceutical",
    "TSE: 4527",
    "4.1",
    17329,
    15503,
    "0.6",
    "13.6",
    "11.18"
  ],
  [
    "Ines",
    "TSE: 9742",
    "3.9",
    14452,
    14822,
    "7.3",
    "34.2",
    "8.29"
  ],
  [
    "Saxa",
    "TSE: 6675",
    "2.6",
    11278,
    9786,
    "6.0",
    "22.5",
    "8.02"
  ],
  [
    "Synchro Food",
    "TSE: 3963",
    "2.5",
    19210,
    9375,
    "23.8",
    "0.7",
    "7.62"
  ],
  [
    "Aoyama Zaisan Networks",
    "TSE: 8929",
    "2.4",
    12542,
    8906,
    "6.1",
    "30.9",
    "4.95"
  ],
  [
    "Raito Kogyo",
    "TSE: 1926",
    "2.3",
    6469,
    8796,
    "1.1",
    "26.4",
    "7.35"
  ],
  [
    "Taki Chemical",
    "TSE: 4025",
    "2.3",
    8958,
    8560,
    "4.2",
    "81.4",
    "2.16"
  ],
  [
    "Senshu Electric",
    "TSE: 9824",
    "2.0",
    5955,
    7578,
    "1.3",
    "37.9",
    "7.63"
  ],
  [
    "DTS",
    "TSE: 9682",
    "1.9",
    7165,
    7306,
    "1.0",
    "24.9",
    "7.32"
  ],
  [
    "Total 20 investments",
    None,
    "100.1",
    363507,
    378759,
    None,
    None,
    None
  ],
  [
    "Quick",
    "TSE: 4318",
    "1.6",
    7853,
    6186,
    "3.3",
    "39.9",
    "5.36"
  ],
  [
    "Asoview Inc†",
    None,
    "1.5",
    5842,
    5569,
    None,
    None,
    None
  ],
  [
    "Wakamoto Pharmaceutical",
    "TSE: 4512",
    "1.0",
    4777,
    3783,
    "8.7",
    "96.8",
    "0.00"
  ],
  [
    "SK Kaken",
    "TSE: 4628",
    "0.5",
    3041,
    1981,
    "0.3",
    "96.2",
    "0.38"
  ],
  [
    "Studyplus Inc†",
    None,
    "0.5",
    1862,
    1825,
    None,
    None,
    None
  ],
  [
    "The Iyell Co†",
    None,
    "0.3",
    1669,
    1192,
    None,
    None,
    None
  ],
  [
    "Yoriso†",
    None,
    "0.1",
    546,
    488,
    None,
    None,
    None
  ],
  [
    "Total Investments",
    None,
    "105.6",
    389097,
    399783,
    None,
    None,
    None
  ]
]
TOTAL=399783
COST=389097
NAV=378631
SUBTOTAL_LABELS=('Top ten investments','Total 20 investments','Total Investments')
N=27

class TableRows(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows=[]; self.stack=[]; self.table_id=0
    def handle_starttag(self,tag,attrs):
        if tag=='table':
            self.table_id+=1
            self.stack.append({'id':self.table_id,'row':None,'cell':None,'row_no':0})
        if not self.stack:return
        ctx=self.stack[-1]
        if tag=='tr':ctx['row']=[];ctx['row_no']+=1
        if tag in ('td','th') and ctx['row'] is not None:ctx['cell']=[];ctx['colspan']=min(12,int(dict(attrs).get('colspan') or 1))
    def handle_data(self,data):
        if self.stack and self.stack[-1]['cell'] is not None:self.stack[-1]['cell'].append(data)
    def handle_endtag(self,tag):
        if not self.stack:return
        ctx=self.stack[-1]
        if tag in ('td','th') and ctx['cell'] is not None:
            ctx['row'].append(' '.join(' '.join(ctx['cell']).split()));ctx['row'].extend(['']*(ctx['colspan']-1));ctx['cell']=None
        if tag=='tr' and ctx['row'] is not None:
            self.rows.append((ctx['id'],ctx['row_no'],ctx['row']));ctx['row']=None
        if tag=='table':self.stack.pop()


def encode(x):return (json.dumps(x,sort_keys=True,ensure_ascii=False)+'\n').encode()
def norm_name(s):return re.sub(r'\s+†','†',s).strip()
def integer(s):
    s=s.replace(',','').strip()
    if not re.fullmatch(r'\d+',s):raise StageError('expected nonnegative printed integer')
    return int(s)
def number(s):
    s=s.strip().rstrip('%').strip()
    if not s:return None
    if not re.fullmatch(r'\d+(?:\.\d+)?',s):raise StageError('expected printed numeric decimal')
    return s
def shape(c):
    if len(c)!=8:return None
    try:
        if re.fullmatch(r'\d+(?:\.\d+)?%',c[2]) is None:return None
        return [norm_name(c[0]),c[1] or None,number(c[2]),integer(c[3]),integer(c[4]),number(c[5]),number(c[6]),number(c[7])]
    except StageError:return None
def source_footer(c):
    if len(c)!=8:return None
    if c[0] not in ('Other net current assets less current liabilities','Non-current liabilities','Net assets'):return None
    def signed(s):
        s=s.replace(',','').replace('%','').strip()
        if re.fullmatch(r'\(\d+(?:\.\d+)?\)',s):return '-'+s[1:-1]
        if re.fullmatch(r'\d+(?:\.\d+)?',s):return s
        raise StageError('footer sign/shape rejected')
    return [c[0],signed(c[2]),int(signed(c[4]))]
FOOTER=[['Other net current assets less current liabilities','5.7',21504],['Non-current liabilities','-11.3',-42656],['Net assets','100.0',378631]]
def parse(raw,retrieved):
    if not raw or len(raw)>MAX_BYTES:raise StageError('source budget exceeded')
    text=raw.decode('utf-8','strict')
    table=TableRows();table.feed(text);records=table.rows
    starts=[i for i,(_,_,r) in enumerate(records) if shape(r)==INDEX[0]]
    ends=[i for i,(_,_,r) in enumerate(records) if shape(r)==INDEX[-1]]
    if len(starts)!=1 or len(ends)!=1 or not 0<starts[0]<ends[0] or ends[0]-starts[0]>40:raise StageError('portfolio boundaries rejected')
    s,e=starts[0],ends[0]
    hdr=' '.join(' '.join(r) for _,_,r in records[max(0,s-5):s]).casefold()
    if not re.search(r"£\s*[’'‘]?\s*000",hdr) or not all(x in hdr for x in ('stock exchange identifier','net assets','cost','equity exposure','investee company')):raise StageError('portfolio basis, unit or column header rejected')
    vis=VisibleTextParser();vis.feed(text); head=' '.join(vis.values[:100])
    witness=re.findall(r'RNS Number\s*:\s*0943V\s+AVI Japan Opportunity Trust PLC\s+17 September 2026',head,re.I)
    if len(witness)!=1:raise StageError('publication header source witness rejected')
    if not re.search(r'investment portfolio\s+as at 30 june 2026',' '.join(vis.values).casefold()):raise StageError('portfolio title or date rejected')
    if LEI not in head:raise StageError('fund LEI header rejected')
    observed=[];positions=[]
    for ti,ri,r in records[s:e+1]:
        p=shape(r)
        if p is None:
            if not any(r):continue
            raise StageError('unexpected portfolio row')
        observed.append(p)
        if p[0] in SUBTOTAL_LABELS:continue
        positions.append(dict(reported_security_name=p[0],reported_exchange_identifier=p[1],
            reported_pct_net_assets=p[2],reported_cost_gbp_thousands=p[3],reported_equity_exposure_gbp_thousands=p[4],
            reported_pct_investee_company=p[5],reported_nfv_market_cap_pct=p[6],reported_ev_ebit=p[7],
            source_table=ti,source_row=ri))
    if observed!=INDEX:raise StageError('independently indexed full roster mismatch')
    foot=[source_footer(r) for _,_,r in records[e+1:e+8] if source_footer(r)]
    if foot!=FOOTER:raise StageError('NAV reconciliation footer mismatch')
    f=dict(source_record_id=RECORD,source_url=URL,portfolio_as_of_date=ASOF,source_document_publication_date=PUB,rns_number=RNS,
        original_public_filing_date=None,latest_position_specific_amendment_date=None,raw_source_sha256=sha256_bytes(raw),raw_source_bytes=len(raw),
        retrieved_at=retrieved,positions=positions,reported_nav_footer=foot,reported_investment_subtotals=[r for r in INDEX if r[0] in SUBTOTAL_LABELS])
    verify(f);return f
FIELDS=('reported_security_name','reported_exchange_identifier','reported_pct_net_assets','reported_cost_gbp_thousands','reported_equity_exposure_gbp_thousands','reported_pct_investee_company','reported_nfv_market_cap_pct','reported_ev_ebit')
def verify(f):
    if (f['source_record_id'],f['source_url'],f['portfolio_as_of_date'],f['source_document_publication_date'],f['rns_number'])!=(RECORD,URL,ASOF,PUB,RNS):raise StageError('source/date mismatch')
    if any(f[k] is not None for k in ('original_public_filing_date','latest_position_specific_amendment_date')):raise StageError('unknown lineage wrongly asserted')
    if f['raw_source_bytes']<=0 or f['raw_source_bytes']>MAX_BYTES or not re.fullmatch(r'[0-9a-f]{64}',f['raw_source_sha256']):raise StageError('bad source digest')
    rows=f['positions'];expected=[r for r in INDEX if r[0] not in SUBTOTAL_LABELS]
    if len(rows)!=N or len({(r['source_table'],r['source_row']) for r in rows})!=N or [[r[k] for k in FIELDS] for r in rows]!=expected:raise StageError('independent row mismatch')
    ids=[r['reported_exchange_identifier'] for r in rows if r['reported_exchange_identifier'] is not None]
    if len(ids)!=23 or len(set(ids))!=23 or any(not re.fullmatch(r'TSE: \d{4}',i) for i in ids):raise StageError('source identifiers mismatch')
    if f['reported_investment_subtotals']!=[r for r in INDEX if r[0] in SUBTOTAL_LABELS] or f['reported_nav_footer']!=FOOTER:raise StageError('subtotal or NAV mismatch')
    for n,label in ((10,SUBTOTAL_LABELS[0]),(20,SUBTOTAL_LABELS[1]),(27,SUBTOTAL_LABELS[2])):
        target=next(r for r in INDEX if r[0]==label);p=rows[:n]
        if [sum(Decimal(r['reported_pct_net_assets']) for r in p),sum(r['reported_cost_gbp_thousands'] for r in p),sum(r['reported_equity_exposure_gbp_thousands'] for r in p)]!=[Decimal(target[2]),target[3],target[4]]:raise StageError('source subtotal arithmetic mismatch')
    if TOTAL+FOOTER[0][2]+FOOTER[1][2]!=NAV or Decimal('105.6')+Decimal(FOOTER[0][1])+Decimal(FOOTER[1][1])!=Decimal('100.0'):raise StageError('NAV arithmetic mismatch')
    return True
def stage(f,out):
    verify(f);payload=encode(f);digest=sha256_bytes(payload);retr=iso_timestamp(f['retrieved_at'],field='retrieved_at')
    sid=stable_id('source',SOURCE,RECORD,f['raw_source_sha256'],digest)
    holder=stable_id('entity-observation',SOURCE,LEI)
    cov='full_disclosed_fund_investment_equity_exposure_table'
    doc=dict(source_document_id=sid,source=SOURCE,jurisdiction='GB',source_url=URL,source_record_id=RECORD,
             source_sha256=digest,raw_source_sha256=f['raw_source_sha256'],raw_source_bytes=f['raw_source_bytes'],
             source_payload_kind='factual_extract_only_no_raw_html',license_url=TERMS,acceptable_use_policy_url=AUP,public_source_home=HOME,
             license_status='public filed material lawful use including commercial subject to terms/AUP; facts only; no branding',
             independent_index_crosscheck_source=INDEPENDENT,independent_full_roster_crosscheck_source=URL,frequency='semiannual_financial_report',coverage_type=cov,
             coverage_denominator={'disclosed_investment_rows':27,'reported_tse_codes':23,'without_reported_exchange_codes':4,'reported_investee_percent_rows':23,
                                   'total_reported_equity_exposure_gbp_thousands':TOTAL,'total_reported_cost_gbp_thousands':COST,'net_assets_value_gbp_thousands':NAV,'investments_pct_net_assets':'105.6','target_market_denominator':None},
             reported_valuation_currency='GBP',reported_valuation_unit='thousands',native_currency=None,portfolio_as_of_date=ASOF,
             source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,
             source_vintage_available_from=f['retrieved_at'],retrieved_at=retr,
             coverage_limitations=['complete disclosed fund equity exposure table; this includes gearing and net asset percentage above 100; not a market or firm ownership census',
                'reported exposure is not asserted as market value or physical quantity; reported investee percent has unverified share class/denominator',
                'four no-code Level 3 rows; PDF index has Asoviev/Yorisot spellings, RNS Asoview/Yoriso source labels preserved without alias inference',
                'RNS and companion PDF same report; do not ingest both or infer ordinary shares, underlying exposures, native security denomination, manager/parent'])
    entities=[dict(entity_observation_id=holder,reported_name=FUND,reported_lei=LEI,entity_type='reported_investment_trust_fund',canonical_entity_id=None,ultimate_parent_id=None,source_document_id=sid)]
    positions=[];secs=[];q=[]
    for r in f['positions']:
        sec=stable_id('reported-security',SOURCE,RECORD,r['reported_security_name'],r['reported_exchange_identifier'])
        pid=stable_id('position',sid,r['source_table'],r['source_row'])
        code=r['reported_exchange_identifier'].split(': ')[1] if r['reported_exchange_identifier'] else None
        secs.append(dict(security_id=sec,source_document_id=sid,reported_security_name=r['reported_security_name'],
                         reported_issuer_name=None,reported_isin=None,reported_ticker=code,reported_exchange='TSE' if code else None,canonical_security_id=None,
                         resolution_status='reported_local_exchange_code_unreconciled' if code else 'reported_instrument_label_only_unreconciled'))
        pos=dict(r,position_id=pid,source_document_id=sid,source=SOURCE,source_record_id=RECORD,holder_observation_id=holder,
                 reported_holder_name=FUND,reported_holder_lei=LEI,security_id=sec,reported_issuer_name=None,reported_isin=None,reported_ticker=code,
                 reported_share_class=None,ultimate_parent_id=None,parent_rollup_status='unknown_not_inferred',
                 portfolio_as_of_date=ASOF,source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,
                 source_vintage_available_from=f['retrieved_at'],effective_or_transaction_date=None,trade_date=None,shares=None,market_value=None,native_currency=None,
                 ownership_pct=None,ownership_denominator_shares=None,reported_valuation_currency='GBP',reported_valuation_unit='thousands',
                 pct_net_assets=r['reported_pct_net_assets'],pct_portfolio=None,frequency=doc['frequency'],coverage_type=cov,
                 aggregation_eligibility='withheld_75_share_class_and_fund_firm_reconciliation')
        # Metrics not holdings, excluded from normalized position payload.
        pos.pop('reported_nfv_market_cap_pct');pos.pop('reported_ev_ebit')
        positions.append(pos);reason=['no_reported_shares','reported_equity_exposure_not_verified_market_value','native_security_denomination_unknown',
            'investee_pct_denominator_and_class_unverified','unreconciled_fund_firm_and_class_overlap']
        if not code:reason.append('no_reported_exchange_identifier')
        if r['reported_security_name'] in ('Asoview Inc†','Yoriso†'):reason.append('companion_pdf_index_name_conflict')
        q.append(dict(source_document_id=sid,position_id=pid,security_id=sec,reasons=reason,disposition='withhold_from_canonical_aggregation'))
    bundle=finalized_bundle(out,SOURCE,payload,'.json',doc,positions,entities,secs,q,retr)
    m=json.loads((bundle/'manifest.json').read_text())
    expected={'source.json':payload,'source_documents.jsonl':encode(doc),'positions.jsonl':b''.join(map(encode,positions)),
              'entities.jsonl':b''.join(map(encode,entities)),'securities.jsonl':b''.join(map(encode,secs)),'quarantine.jsonl':b''.join(map(encode,q))}
    for n,raw in expected.items():
        if (bundle/n).read_bytes()!=raw or m['files'][n]['sha256']!=sha256_bytes(raw) or m['files'][n]['bytes']!=len(raw):raise StageError('immutable stage mismatch')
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
        path=Path(td)/'source.html'
        p=subprocess.run(['curl','--silent','--show-error','--max-time','45','--max-filesize',str(MAX_BYTES),'--write-out','%{http_code}','--output',str(path),URL],capture_output=True,text=True,timeout=55)
        raw=path.read_bytes() if path.exists() else b''
        res.update(http_status=p.stdout.strip(),raw_source_bytes=len(raw),raw_source_sha256=sha256_bytes(raw),retrieved_at=dt.datetime.now(dt.timezone.utc).isoformat())
        if p.returncode or p.stdout.strip()!='200':
            res['error']='source request rejected, stop; no alternate'
        else:
            try:res['staged']=stage(parse(raw,res['retrieved_at']),out/'staged')
            except (StageError,ValueError,UnicodeError) as e:
                res['error']=str(e) if isinstance(e,StageError) else 'source parsing rejected'
                # Scope-safe diagnostics: retain only expected named factual cells and
                # totals if source parser rejects. Never output original prose or contact info.
                h=TableRows();h.feed(raw.decode('utf-8','replace'))
                allowed={x[0] for x in INDEX}
                facts=[]
                for ti,ri,row in h.rows:
                    p=shape(row)
                    if p and p[0] in allowed:facts.append([ti,ri,*p])
                res['diagnostic']={'parsed_table_rows':len(h.rows),'matched_named_numeric_cells':len(facts),'exact_indexed_tuples':sum(x[2:] in INDEX for x in facts)}
                if 0<len(facts)<=100:
                    (out/'portfolio_factual_cells.json').write_bytes(encode(dict(source_record_id=RECORD,raw_source_sha256=res['raw_source_sha256'],factual_cells=facts)))
    receipt.write_bytes(encode(res));return res
def main():
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=acquire(a.output);print(json.dumps(r,indent=2,sort_keys=True))
    if not r['staged']:raise SystemExit('No validated source observations; diagnostic retained')
if __name__=='__main__':main()
