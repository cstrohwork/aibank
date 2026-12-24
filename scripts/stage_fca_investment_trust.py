#!/usr/bin/env python3
"""One bounded factual acquisition of an FCA NSM investment trust portfolio.
No source HTML is retained or redistributed. A half-year complete disclosed
securities list is not a registrar, monthly report, share count, or firm rollup.
"""
import argparse, datetime as dt, json, re, subprocess, tempfile
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from international_ownership_stage import (StageError, VisibleTextParser,
    sha256_bytes, stable_id, finalized_bundle, iso_timestamp, parse_human_date)

SOURCE='fca_nsm_investment_trust'
FUND='Chrysalis Investments Limited'
RECORD='f18d5dba-d734-4164-bf78-8b9a54b3ed0b'
URL='https://data.fca.org.uk/artefacts/NSM/RNS/'+RECORD+'.html'
HOME='https://data.fca.org.uk/#/nsm/nationalstoragemechanism'
TERMS='https://data.fca.org.uk/artefacts/NSM_Terms_of_Use.pdf'
AUP='https://data.fca.org.uk/artefacts/NSM_General_AUP.pdf'
INDEPENDENT='https://www.lse.co.uk/rns/CHRY/half-year-financial-report-oek6si52us27dp8.html?page=6'
ASOF='2026-03-31'
MAX_BYTES=8*1024*1024
EXPECTED_TOTAL=632018
EXPECTED_NAV=646772
INDEX=[
  [
    "Starling Group Holdings Limited",
    "UK",
    374689,
    "57.9"
  ],
  [
    "Smart Pension Limited",
    "UK",
    123483,
    "19.1"
  ],
  [
    "Klarna Group PLC",
    "UK",
    41847,
    "6.5"
  ],
  [
    "wefox Holding AG",
    "Switzerland",
    39814,
    "6.2"
  ],
  [
    "The Brandtech Group LLC",
    "USA",
    26185,
    "4.0"
  ],
  [
    "Secret Escapes Holding Limited",
    "UK",
    15932,
    "2.5"
  ],
  [
    "Deep Instinct Limited",
    "Israel",
    7043,
    "1.1"
  ],
  [
    "Wise PLC",
    "UK",
    2709,
    "0.4"
  ],
  [
    "Sorted Holdings Limited",
    "UK",
    316,
    "0.0"
  ],
  [
    "Featurespace Limited",
    "UK",
    None,
    None
  ],
  [
    "Rowanmoor Group Limited",
    "UK",
    None,
    None
  ],
  [
    "Tactus Holdings Limited",
    "UK",
    None,
    None
  ]
]
N=9
RNS='2639K'
PUB='2026-06-30'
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
def value(s):
    s=s.replace(',','').strip()
    return int(s) if re.fullmatch(r'\d+',s) else None
def pct(s):
    s=s.rstrip('%').strip()
    return Decimal(s) if re.fullmatch(r'\d+(?:\.\d+)?',s) else None
def cellmatch(c):return re.sub(r'\s+',' ',c[0]).strip().casefold() if c else ''
def shape(c):
    z=[x for x in c if x]
    if len(z)!=8:return None
    v=value(z[-2]); w=pct(z[-1])
    if v is not None and w is not None and 0<=w<=100:return (z[0],z[1],v,str(w))
    if z[-2] in ('-', '–', '—') and z[-1] in ('-', '–', '—'):return (z[0],z[1],None,None)
    return None
def total(c):
    z=[x for x in c if x]
    if len(z)<3:return None
    n=z[-2].replace(',','')
    signed=re.fullmatch(r'\(\d+\)',n)
    v=-int(n[1:-1]) if signed else value(n)
    w=z[-1].rstrip('%');wp=re.fullmatch(r'\(\d+\.\d+\)',w)
    d=-Decimal(w[1:-1]) if wp else pct(w)
    return (z[0],v,str(d)) if v is not None and d is not None else None
def parse(raw,retrieved):
    if not raw or len(raw)>MAX_BYTES:raise StageError('source budget exceeded')
    text=raw.decode('utf-8','strict')
    table=TableRows();table.feed(text);records=table.rows
    starts=[i for i,(_,_,r) in enumerate(records) if shape(r)==tuple(INDEX[0])]
    ends=[i for i,(_,_,r) in enumerate(records) if total(r)==('Total investments',EXPECTED_TOTAL,'97.7')]
    if len(starts)!=1 or len(ends)!=1 or not 0<starts[0]<ends[0] or ends[0]-starts[0]>30:raise StageError('portfolio boundaries rejected')
    s,e=starts[0],ends[0]
    hdr=' '.join(' '.join(r) for _,_,r in records[max(0,s-6):s]).casefold()
    if not re.search(r"£\s*[’'‘]?\s*000",hdr) or 'closing' not in hdr or 'assets' not in hdr or '%' not in hdr:raise StageError('valuation currency, basis or units rejected')
    vis=VisibleTextParser();vis.feed(text); header=vis.values[:80]
    if not any(FUND.casefold() in x.casefold() for x in header):raise StageError('issuer header rejected')
    pubdates={x for x in header[:18] if re.fullmatch(r'\d{1,2} [A-Za-z]+ \d{4}',x,re.I)}
    if pubdates!={'30 June 2026'} or len([x for x in header if re.fullmatch(r'RNS Number\s*:\s*2639K',x,re.I)])!=1:raise StageError('publication header rejected')
    if not re.search(r'portfolio statement\s+as at 31 march 2026',' '.join(vis.values).casefold()):raise StageError('portfolio title or date rejected')
    rows=[];nodashes=[];observed=[]
    for ti,ri,r in records[s:e]:
        p=shape(r)
        if not p:
            if not any(r):continue
            raise StageError('unexpected portfolio row')
        lab,country,v,w=p;observed.append(p)
        row=dict(reported_security_name=lab,reported_principal_place_of_business=country,reported_instrument_group='unknown_not_inferred',reported_value_gbp_thousands=v,reported_pct_net_assets=w,source_table=ti,source_row=ri)
        (rows if v is not None else nodashes).append(row)
    if observed!=[tuple(x) for x in INDEX]:raise StageError('independently indexed full table mismatch')
    footer=[total(r) for _,_,r in records[e:e+8] if total(r)]
    expected=[('Total investments',632018,'97.7'),('Cash and cash equivalents',28166,'4.4'),('Other net liabilities',-13412,'-2.1'),('Total net assets',646772,'100.0')]
    if footer[:4]!=expected:raise StageError('NAV reconciliation footer mismatch')
    f=dict(source_record_id=RECORD,source_url=URL,portfolio_as_of_date=ASOF,source_document_publication_date=PUB,rns_number=RNS,original_public_filing_date=None,latest_position_specific_amendment_date=None,raw_source_sha256=sha256_bytes(raw),raw_source_bytes=len(raw),retrieved_at=retrieved,positions=rows,reported_no_closing_valuation_rows=nodashes,reported_nav_footer=[list(x) for x in expected])
    verify(f);return f
def verify(f):
    if (f['source_record_id'],f['source_url'],f['portfolio_as_of_date'],f['source_document_publication_date'],f['rns_number'])!=(RECORD,URL,ASOF,PUB,RNS):raise StageError('source/date mismatch')
    if any(f[k] is not None for k in ('original_public_filing_date','latest_position_specific_amendment_date')):raise StageError('unknown lineage wrongly asserted')
    if f['raw_source_bytes']<=0 or f['raw_source_bytes']>MAX_BYTES or not re.fullmatch(r'[0-9a-f]{64}',f['raw_source_sha256']):raise StageError('bad source digest')
    rows=f['positions'];other=f['reported_no_closing_valuation_rows']; allrows=rows+other
    if len(rows)!=N or len(other)!=3 or len({(r['source_table'],r['source_row']) for r in allrows})!=12:raise StageError('source row cardinality mismatch')
    if [[r[k] for k in ('reported_security_name','reported_principal_place_of_business','reported_value_gbp_thousands','reported_pct_net_assets')] for r in allrows]!=INDEX:raise StageError('independent row mismatch')
    if len({r['reported_security_name'] for r in allrows})!=12 or any(r['reported_instrument_group']!='unknown_not_inferred' for r in allrows):raise StageError('duplicate or inferred instrument group')
    foot=f['reported_nav_footer']
    if foot!=[['Total investments',632018,'97.7'],['Cash and cash equivalents',28166,'4.4'],['Other net liabilities',-13412,'-2.1'],['Total net assets',646772,'100.0']]:raise StageError('NAV footer mismatch')
    if sum(r['reported_value_gbp_thousands'] for r in rows)!=EXPECTED_TOTAL or sum(Decimal(r['reported_pct_net_assets']) for r in rows)!=Decimal('97.7') or sum(x[1] for x in foot[:3])!=EXPECTED_NAV or sum(Decimal(x[2]) for x in foot[:3])!=Decimal('100.0'):raise StageError('source totals fail reconciliation')
    return True
def stage(f,out):
    verify(f);payload=encode(f); digest=sha256_bytes(payload);retr=iso_timestamp(f['retrieved_at'],field='retrieved_at')
    sid=stable_id('source',SOURCE,RECORD,f['raw_source_sha256'],digest)
    holder=stable_id('entity-observation',SOURCE,FUND)
    cov='full_disclosed_fund_holdings_investments_only'
    doc=dict(source_document_id=sid,source=SOURCE,jurisdiction='GB',source_url=URL,source_record_id=RECORD,
             source_sha256=digest,raw_source_sha256=f['raw_source_sha256'],raw_source_bytes=f['raw_source_bytes'],
             source_payload_kind='factual_extract_only_no_raw_html',license_url=TERMS,acceptable_use_policy_url=AUP,public_source_home=HOME,
             license_status='public filed material lawful use including commercial subject to terms/AUP; facts only; no branding',
             independent_index_crosscheck_source=INDEPENDENT,independent_full_roster_crosscheck_source=URL,frequency='semiannual_financial_report',coverage_type=cov,
             coverage_denominator={'disclosed_investment_rows':12,'rows_with_closing_valuation':9,'rows_with_dash_closing_valuation':3,
                                   'total_disclosed_investments_value_gbp_thousands':EXPECTED_TOTAL,'net_assets_value_gbp_thousands':EXPECTED_NAV,'investments_pct_net_assets':'97.7','target_market_denominator':None},
             reported_valuation_currency='GBP',reported_valuation_unit='thousands',native_currency=None,portfolio_as_of_date=ASOF,
             source_document_publication_date=f['source_document_publication_date'],original_public_filing_date=None,
             latest_position_specific_amendment_date=None,source_vintage_available_from=f['retrieved_at'],retrieved_at=retr,
             coverage_limitations=['complete disclosed closing investment valuation table, including source dash rows retained separately, not all NAV assets or consolidated portfolio','printed weighting is percentage of net assets, not percent of invested portfolio','instrument group unknown; reported business jurisdiction not security domicile','no position-level shares or native denomination/ISIN','not registrar or beneficial ownership below reported asset owner','not UK market census','no prior vintage or manager/parent rollup inferred'])
    entities=[dict(entity_observation_id=holder,reported_name=FUND,entity_type='reported_investment_trust_fund',canonical_entity_id=None,ultimate_parent_id=None,source_document_id=sid)]
    positions=[];secs=[];q=[]
    for r in f['positions']:
        sec=stable_id('reported-security',SOURCE,RECORD,r['reported_security_name'],r['reported_instrument_group'])
        pid=stable_id('position',sid,r['source_table'],r['source_row'])
        secs.append(dict(security_id=sec,source_document_id=sid,reported_security_name=r['reported_security_name'],
                         reported_issuer_name=None,reported_isin=None,reported_ticker=None,canonical_security_id=None,
                         resolution_status='reported_instrument_label_only_unreconciled'))
        pos=dict(r,position_id=pid,source_document_id=sid,source=SOURCE,source_record_id=RECORD,holder_observation_id=holder,
                 reported_holder_name=FUND,security_id=sec,reported_issuer_name=None,reported_isin=None,reported_ticker=None,
                 reported_share_class=None,ultimate_parent_id=None,parent_rollup_status='unknown_not_inferred',
                 portfolio_as_of_date=ASOF,source_document_publication_date=f['source_document_publication_date'],
                 original_public_filing_date=None,latest_position_specific_amendment_date=None,source_vintage_available_from=f['retrieved_at'],
                 effective_or_transaction_date=None,trade_date=None,shares=None,market_value=None,native_currency=None,
                 reported_valuation_currency='GBP',reported_valuation_unit='thousands',
                 pct_net_assets=r['reported_pct_net_assets'],pct_portfolio=None,frequency=doc['frequency'],coverage_type=cov,
                 aggregation_eligibility='withheld_75_share_class_and_fund_firm_reconciliation')
        positions.append(pos);q.append(dict(source_document_id=sid,position_id=pid,security_id=sec,
           reasons=['no_reported_security_identity','no_reported_shares','reporting_currency_not_native_denomination','unreconciled_fund_firm_and_class_overlap'],disposition='withhold_from_canonical_aggregation'))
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
                    if p and p[0] in allowed:facts.append([ti,ri,p[0],p[1],p[2],p[3]])
                res['diagnostic']={'parsed_table_rows':len(h.rows),'matched_named_numeric_cells':len(facts)}
                if 0<len(facts)<=100:
                    (out/'portfolio_factual_cells.json').write_bytes(encode(dict(source_record_id=RECORD,raw_source_sha256=res['raw_source_sha256'],factual_cells=facts)))
    receipt.write_bytes(encode(res));return res
def main():
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=acquire(a.output);print(json.dumps(r,indent=2,sort_keys=True))
    if not r['staged']:raise SystemExit('No validated source observations; diagnostic retained')
if __name__=='__main__':main()
