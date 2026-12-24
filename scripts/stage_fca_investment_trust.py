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
FUND='Schroder UK Mid Cap Fund plc'
RECORD='a5704167-1bf1-4da1-b98e-fddda9cef464'
URL='https://data.fca.org.uk/artefacts/NSM/RNS/'+RECORD+'.html'
HOME='https://data.fca.org.uk/#/nsm/nationalstoragemechanism'
TERMS='https://data.fca.org.uk/artefacts/NSM_Terms_of_Use.pdf'
AUP='https://data.fca.org.uk/artefacts/NSM_General_AUP.pdf'
INDEPENDENT='https://data.fca.org.uk/artefacts/NSM/DirectUpload/NI-000147742/NI-000147742.pdf'
ASOF='2026-03-31'
MAX_BYTES=8*1024*1024
EXPECTED_TOTAL=250620
INDEX=[
  [
    "QinetiQ Group",
    7261,
    "2.9"
  ],
  [
    "Grafton Group",
    7231,
    "2.9"
  ],
  [
    "Clarkson",
    7138,
    "2.8"
  ],
  [
    "Chemring Group",
    7098,
    "2.8"
  ],
  [
    "Mitie Group",
    7014,
    "2.8"
  ],
  [
    "Bodycote",
    6710,
    "2.7"
  ],
  [
    "Zigup",
    6227,
    "2.5"
  ],
  [
    "Kier Group",
    5998,
    "2.4"
  ],
  [
    "Total Industrials",
    54677,
    "21.8"
  ],
  [
    "SSP Group",
    7206,
    "2.9"
  ],
  [
    "Inchcape",
    6713,
    "2.7"
  ],
  [
    "Dunelm Group",
    6076,
    "2.4"
  ],
  [
    "Playtech",
    5670,
    "2.3"
  ],
  [
    "Frasers Group",
    4873,
    "1.9"
  ],
  [
    "ME Group International",
    4475,
    "1.8"
  ],
  [
    "Currys",
    3537,
    "1.4"
  ],
  [
    "Games Workshop Group",
    3184,
    "1.3"
  ],
  [
    "On the Beach Group",
    3065,
    "1.2"
  ],
  [
    "Crest Nicholson Holdings",
    2419,
    "1.0"
  ],
  [
    "Bellway",
    1843,
    "0.7"
  ],
  [
    "Total Consumer Discretionary",
    49061,
    "19.6"
  ],
  [
    "Man Group",
    9661,
    "3.9"
  ],
  [
    "Lancashire Holdings",
    5606,
    "2.2"
  ],
  [
    "Rathbones Group",
    5368,
    "2.1"
  ],
  [
    "OSB Group",
    4676,
    "1.9"
  ],
  [
    "Chesnara",
    3852,
    "1.5"
  ],
  [
    "Ashmore Group",
    3329,
    "1.3"
  ],
  [
    "Paragon Banking Group",
    3188,
    "1.3"
  ],
  [
    "Pollen Street Group",
    3177,
    "1.3"
  ],
  [
    "IP Group",
    3030,
    "1.2"
  ],
  [
    "PayPoint",
    2161,
    "0.9"
  ],
  [
    "Total Financials",
    44048,
    "17.6"
  ],
  [
    "Helios Towers",
    4306,
    "1.7"
  ],
  [
    "4imprint Group",
    4246,
    "1.7"
  ],
  [
    "Trustpilot Group",
    4051,
    "1.6"
  ],
  [
    "MONY Group",
    3680,
    "1.5"
  ],
  [
    "Bloomsbury Publishing",
    2534,
    "1.0"
  ],
  [
    "Future",
    1471,
    "0.6"
  ],
  [
    "Total Communication Services",
    20288,
    "8.1"
  ],
  [
    "Victrex",
    5000,
    "2.0"
  ],
  [
    "Hill & Smith",
    4947,
    "2.0"
  ],
  [
    "Ibstock",
    2626,
    "1.0"
  ],
  [
    "Elementis",
    2498,
    "1.0"
  ],
  [
    "Ecora Royalties",
    2230,
    "0.9"
  ],
  [
    "Total Materials",
    17301,
    "6.9"
  ],
  [
    "Sirius Real Estate",
    4167,
    "1.7"
  ],
  [
    "Safestore Holdings",
    3804,
    "1.5"
  ],
  [
    "Savills",
    3621,
    "1.4"
  ],
  [
    "International Workplace Group",
    2709,
    "1.1"
  ],
  [
    "Workspace Group",
    2662,
    "1.1"
  ],
  [
    "Total Real Estate",
    16963,
    "6.8"
  ],
  [
    "Renishaw",
    5290,
    "2.1"
  ],
  [
    "Oxford Instruments",
    3960,
    "1.6"
  ],
  [
    "Kainos Group",
    3504,
    "1.4"
  ],
  [
    "Total Information Technology",
    12754,
    "5.1"
  ],
  [
    "Cranswick",
    10722,
    "4.3"
  ],
  [
    "Total Consumer Staples",
    10722,
    "4.3"
  ],
  [
    "Genus",
    6517,
    "2.6"
  ],
  [
    "Spire Healthcare Group",
    2843,
    "1.1"
  ],
  [
    "PureTech Health",
    614,
    "0.2"
  ],
  [
    "Total Health Care",
    9974,
    "3.9"
  ],
  [
    "Harbour Energy",
    5246,
    "2.1"
  ],
  [
    "Hunting",
    2480,
    "1.0"
  ],
  [
    "Total Energy",
    7726,
    "3.1"
  ],
  [
    "Telecom Plus",
    7106,
    "2.8"
  ],
  [
    "Total Utilities",
    7106,
    "2.8"
  ],
  [
    "Total investments",
    250620,
    "100.0"
  ]
]
N=55
RNS='0344K'
PUB='2026-06-29'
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
    # HTML colspan creates layout-only empty cells. Require exactly three nonempty
    # cells: literal name, disclosed GBP-thousands valuation, printed weight.
    z=[x for x in c if x]
    if len(z)!=3:return None
    v,w=value(z[1]),pct(z[2])
    if v is None or w is None or not 0<=w<=100:return None
    return (z[0],v,w)

def parse(raw,retrieved):
    if not raw or len(raw)>MAX_BYTES:raise StageError('source budget exceeded')
    text=raw.decode('utf-8','strict')
    table=TableRows();table.feed(text)
    records=table.rows
    starts=[i for i,(_,_,r) in enumerate(records) if shape(r) and shape(r)[0]=='QinetiQ Group' and shape(r)[1]==7261]
    ends=[i for i,(_,_,r) in enumerate(records) if shape(r) and shape(r)[0].casefold()=='total investments' and shape(r)[1]==EXPECTED_TOTAL]
    if len(starts)!=1 or len(ends)!=1 or not 0<starts[0]<ends[0] or ends[0]-starts[0]>100:raise StageError('portfolio boundaries rejected')
    s,e=starts[0],ends[0]
    hdr=' '.join(' '.join(r) for _,_,r in records[max(0,s-5):s]).casefold()
    if not re.search(r"£\s*[’'‘]?\s*000",hdr) or '%' not in hdr:raise StageError('valuation currency or units rejected')
    vis=VisibleTextParser();vis.feed(text)
    header=vis.values[:60]
    if not any(FUND.casefold() in x.casefold() for x in header):raise StageError('issuer header rejected')
    if len([x for x in header if re.fullmatch(r'29 June 2026',x,re.I)])!=1 or len([x for x in header if re.fullmatch(r'RNS Number\s*:\s*0344K',x,re.I)])!=1:raise StageError('publication header rejected')
    # Source actual portfolio date and separate instrument-scope statement.
    joined=' '.join(vis.values).casefold()
    if not re.search(r'investment portfolio\s+as at 31 march 2026',joined) or 'all investments are equities, listed on a recognised stock exchange' not in joined:raise StageError('portfolio title, date or instrument scope rejected')
    rows=[];totals=[];observed=[];group=1
    allowed_headings={x[0][6:].casefold() for x in INDEX if x[0].startswith('Total ')}
    for ti,ri,r in records[s:e+1]:
        p=shape(r)
        if not p:
            nz=[x for x in r if x]
            if not nz or (len(nz)==1 and nz[0].casefold() in allowed_headings):continue
            raise StageError('unexpected nonnumeric row in portfolio')
        lab,v,w=p;observed.append((lab,v,w))
        if lab.startswith('Total '):
            totals.append(dict(group_index=group if lab.lower()!='total investments' else None,value_gbp_thousands=v,portfolio_weight_pct=str(w),position_count_at_row=len(rows),table=ti,row=ri))
            group+=1
        else:
            rows.append(dict(reported_security_name=lab,reported_instrument_group='equity',reported_value_gbp_thousands=v,reported_pct_portfolio=str(w),source_table=ti,source_row=ri,source_group_index=group))
    if observed!=[(lab,v,Decimal(w)) for lab,v,w in INDEX]:raise StageError('independently indexed full table mismatch')
    f=dict(source_record_id=RECORD,source_url=URL,portfolio_as_of_date=ASOF,source_document_publication_date=PUB,rns_number=RNS,original_public_filing_date=None,latest_position_specific_amendment_date=None,raw_source_sha256=sha256_bytes(raw),raw_source_bytes=len(raw),retrieved_at=retrieved,positions=rows,subtotals=totals)
    verify(f);return f

def verify(f):
    if (f['source_record_id'],f['source_url'],f['portfolio_as_of_date'],f['source_document_publication_date'],f['rns_number'])!=(RECORD,URL,ASOF,PUB,RNS):raise StageError('source/date mismatch')
    if any(f[k] is not None for k in ('original_public_filing_date','latest_position_specific_amendment_date')):raise StageError('unknown lineage wrongly asserted')
    if f['raw_source_bytes']<=0 or f['raw_source_bytes']>MAX_BYTES or not re.fullmatch(r'[0-9a-f]{64}',f['raw_source_sha256']):raise StageError('bad source digest')
    rows=f['positions']; totals=f['subtotals']
    if len(rows)!=N or len(totals)!=12 or len({(r['source_table'],r['source_row']) for r in rows})!=N:raise StageError('source row cardinality mismatch')
    expected=[(a,b,Decimal(c)) for a,b,c in INDEX if not a.startswith('Total ')]
    if [(r['reported_security_name'],r['reported_value_gbp_thousands'],Decimal(r['reported_pct_portfolio'])) for r in rows]!=expected:raise StageError('independent row mismatch')
    if len({r['reported_security_name'] for r in rows})!=N or any(r['reported_instrument_group']!='equity' for r in rows):raise StageError('duplicate label or instrument group mismatch')
    prior=0;count=0;g=1
    for a,v,w in INDEX:
        if not a.startswith('Total '):count+=1;continue
        t=totals[g-1];whole=a=='Total investments';selected=rows if whole else rows[prior:count]
        if t['group_index']!=(None if whole else g) or t['position_count_at_row']!=count or t['value_gbp_thousands']!=v or Decimal(t['portfolio_weight_pct'])!=Decimal(w):raise StageError('subtotal factual mismatch')
        if sum(r['reported_value_gbp_thousands'] for r in selected)!=v or sum(Decimal(r['reported_pct_portfolio']) for r in selected)!=Decimal(w):raise StageError('source total or literal weights fail reconciliation')
        if not whole and any(r['source_group_index']!=g for r in selected):raise StageError('source group ordinal mismatch')
        prior=count;g+=1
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
             secondary_official_report_url=INDEPENDENT,independent_full_roster_crosscheck_source=URL,frequency='semiannual_financial_report',coverage_type=cov,
             coverage_denominator={'disclosed_investment_rows':55,'equity_rows':55,
                                   'total_disclosed_investments_value_gbp_thousands':EXPECTED_TOTAL,'portfolio_weight_pct':'100.0','target_market_denominator':None},
             reported_valuation_currency='GBP',reported_valuation_unit='thousands',native_currency=None,portfolio_as_of_date=ASOF,
             source_document_publication_date=f['source_document_publication_date'],original_public_filing_date=None,
             latest_position_specific_amendment_date=None,source_vintage_available_from=f['retrieved_at'],retrieved_at=retr,
             coverage_limitations=['complete disclosed investment valuation table, not all NAV assets or consolidated portfolio','no position-level shares or native denomination/ISIN','not registrar or beneficial ownership below reported asset owner','not UK market census','no prior vintage or manager/parent rollup inferred'])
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
                 pct_portfolio=r['reported_pct_portfolio'],frequency=doc['frequency'],coverage_type=cov,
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
                    if p and p[0] in allowed:facts.append([ti,ri,p[0],p[1],str(p[2])])
                res['diagnostic']={'parsed_table_rows':len(h.rows),'matched_named_numeric_cells':len(facts)}
                if 0<len(facts)<=100:
                    (out/'portfolio_factual_cells.json').write_bytes(encode(dict(source_record_id=RECORD,raw_source_sha256=res['raw_source_sha256'],factual_cells=facts)))
    receipt.write_bytes(encode(res));return res
def main():
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=acquire(a.output);print(json.dumps(r,indent=2,sort_keys=True))
    if not r['staged']:raise SystemExit('No validated source observations; diagnostic retained')
if __name__=='__main__':main()
