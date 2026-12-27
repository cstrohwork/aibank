#!/usr/bin/env python3
"""One bounded FCA NSM full disclosed listed-equity portfolio table.
Separate valuation currency from native security denomination; no lookthrough,
share quantities, firm rollups or inferred event/amendment dates."""
import argparse, datetime as dt, json, re, subprocess, tempfile
from decimal import Decimal
from pathlib import Path
from international_ownership_stage import (StageError,VisibleTextParser,sha256_bytes,stable_id,finalized_bundle,iso_timestamp)
from stage_fca_investment_trust import TableRows, encode
SOURCE='fca_nsm_investment_trust'
FUND='The Merchants Trust PLC'
RECORD='0a1ddac2-66cd-456c-95b2-f9093198782c'
URL='https://data.fca.org.uk/artefacts/NSM/RNS/'+RECORD+'.html'
HOME='https://data.fca.org.uk/#/nsm/nationalstoragemechanism'
TERMS='https://data.fca.org.uk/artefacts/NSM_Terms_of_Use.pdf'
AUP='https://data.fca.org.uk/artefacts/NSM_General_AUP.pdf'
ASOF='2026-07-31'
PUB='2026-09-18'
RNS='2729V'
TOTAL=1121582
NAV=1029749
OPTIONS_VALUE=-6
MAX_BYTES=8*1024*1024
# Forty independent indexed FCA factual tuples; indexing clips 16 middle
# names, so no claim of full independent row-by-row crosscheck. Source table
# and source balance-sheet equity total must prove complete value coverage.
INDEX=[
  [
    "Lloyds Banking Group",
    "65908",
    "5.88",
    False
  ],
  [
    "Shell",
    "53485",
    "4.77",
    False
  ],
  [
    "Reckitt Benckiser Group",
    "51071",
    "4.55",
    False
  ],
  [
    "GSK",
    "49723",
    "4.43",
    False
  ],
  [
    "Rio Tinto",
    "41956",
    "3.74",
    False
  ],
  [
    "Barclays",
    "35863",
    "3.20",
    False
  ],
  [
    "Grafton Group",
    "31465",
    "2.81",
    False
  ],
  [
    "BP",
    "30642",
    "2.73",
    False
  ],
  [
    "Hikma Pharmaceuticals",
    "30603",
    "2.73",
    False
  ],
  [
    "RS Group",
    "27619",
    "2.46",
    False
  ],
  [
    "Whitbread",
    "27610",
    "2.46",
    False
  ],
  [
    "Harbour Energy",
    "26013",
    "2.32",
    False
  ],
  [
    "Land Securities Group",
    "24142",
    "2.15",
    False
  ],
  [
    "Inchcape",
    "24023",
    "2.14",
    False
  ],
  [
    "Coloplast",
    "16988",
    "1.51",
    True
  ],
  [
    "Serco Group",
    "16292",
    "1.45",
    False
  ],
  [
    "Atalaya Mining",
    "16232",
    "1.45",
    True
  ],
  [
    "British American Tobacco",
    "15991",
    "1.43",
    False
  ],
  [
    "MONY Group",
    "15819",
    "1.41",
    False
  ],
  [
    "SSE",
    "15477",
    "1.38",
    False
  ],
  [
    "IG Group",
    "14819",
    "1.32",
    False
  ],
  [
    "Morgan Advanced",
    "14030",
    "1.25",
    False
  ],
  [
    "Lancashire Holdings",
    "13999",
    "1.25",
    False
  ],
  [
    "Marshalls",
    "13918",
    "1.24",
    False
  ],
  [
    "Primary Health Properties",
    "13276",
    "1.18",
    False
  ],
  [
    "Burberry Group",
    "13063",
    "1.16",
    False
  ],
  [
    "SSP Group",
    "12456",
    "1.11",
    False
  ],
  [
    "Chesnara",
    "12049",
    "1.07",
    False
  ],
  [
    "Bloomsbury Publishing",
    "11725",
    "1.05",
    False
  ],
  [
    "Bellway",
    "10874",
    "0.97",
    False
  ],
  [
    "Norcros",
    "10375",
    "0.93",
    False
  ],
  [
    "DFS Furniture",
    "9773",
    "0.87",
    False
  ],
  [
    "National Grid",
    "8946",
    "0.80",
    False
  ],
  [
    "Energean",
    "8930",
    "0.80",
    False
  ],
  [
    "XP Power",
    "7552",
    "0.67",
    False
  ],
  [
    "Conduit Holdings",
    "7401",
    "0.66",
    False
  ],
  [
    "Begbies Traynor Group",
    "4952",
    "0.44",
    False
  ],
  [
    "Duke Royalty",
    "3976",
    "0.35",
    False
  ],
  [
    "CLS Holdings",
    "3701",
    "0.33",
    False
  ],
  [
    "SThree",
    "1883",
    "0.17",
    False
  ]
]
# Issuer-branded public July factsheet index independently reports 56 holdings.
# Numerical cross-check only; not a separately ingested or rights-authorized source.
N=56
def integer(s):
    s=s.replace(',','').strip()
    if not re.fullmatch(r'\d+',s):raise StageError('expected unsigned printed integer')
    return int(s)
def pct(s):
    s=s.strip().rstrip('%').strip()
    if not re.fullmatch(r'\d+(?:\.\d+)?',s):raise StageError('expected printed pct')
    if Decimal(s)>100:raise StageError('invalid weight')
    return s
def norm(s):
    return ' '.join(s.split()).replace('’',"'").replace('‘',"'")
def shape(r):
    if len(r)!=5 or not r[0] or not r[1]:raise StageError('unexpected scoped investment row')
    label=r[0]; international=bool(re.search(r'(?<=\D)\s*1$',label))
    name=re.sub(r'(?<=\D)\s*1$','',label).strip() if international else label
    value=integer(r[2]);weight=pct(r[3])
    benchmark=None if r[4] in ('-','–','—','') else pct(r[4])
    if not name or value<=0:raise StageError('unexpected scoped investment value')
    return dict(reported_security_name=name,reported_security_label=label,reported_international_stock_footnote=international,
                reported_value_gbp_thousands=value,reported_pct_listed_holdings=weight,reported_benchmark_weight_pct=benchmark,
                reported_benchmark_weight_printed=r[4] if benchmark is None else None)
def header(r):
    a=[norm(x).replace(' ','').casefold() for x in r]
    return a==['name','principalactivities',"value£'000s",'%oflistedholdings','benchmarkweighting']
def indexed_tuple(r):
    return [r['reported_security_name'],str(r['reported_value_gbp_thousands']),r['reported_pct_listed_holdings'],r['reported_international_stock_footnote']]
def parse(raw,retrieved):
    if not raw or len(raw)>MAX_BYTES:raise StageError('source budget exceeded')
    text=raw.decode('utf-8','strict')
    vis=VisibleTextParser();vis.feed(text); head=' '.join(vis.values[:100])
    if len(re.findall(r'RNS Number\s*:\s*2729V\s+Merchants Trust PLC\s+18 September 2026',head,re.I))!=1:
        raise StageError('publication header source witness rejected')
    if not re.search(r'portfolio breakdown\s+at 31 july 2026',' '.join(vis.values),re.I):
        raise StageError('portfolio title/date rejected')
    if not re.search(r'1\s+International stock',' '.join(vis.values),re.I):
        raise StageError('international footnote witness rejected')
    table=TableRows();table.feed(text);records=table.rows
    starts=[i for i,(_,_,r) in enumerate(records) if header(r)]
    ends=[i for i,(_,_,r) in enumerate(records) if r and r[0]=='Total invested funds']
    if not starts or len(ends)!=1 or not starts[0]<ends[0] or ends[0]-starts[0]>100:
        raise StageError('portfolio table boundaries rejected')
    s,e=starts[0],ends[0];totalrow=records[e][2]
    if len(totalrow)!=5 or totalrow[1] or integer(totalrow[2])!=TOTAL or Decimal(pct(totalrow[3]))!=100:
        raise StageError('source portfolio total rejected')
    # Independent financial-statement cross-check: listed equity fair value
    # matches portfolio; written call options are distinct liabilities,
    # not covered by the disclosed equity table.
    eq=[r for _,_,r in records if len(r)>1 and r[0]=='Equity investments' and r[1].replace(',','')==str(TOTAL)]
    bs=[r for _,_,r in records if len(r)>1 and r[0]=='Investments held at fair value through profit or loss'
        and any(x.replace(',','')==str(TOTAL) for x in r[1:])]
    opts=[r for _,_,r in records if r and r[0]=='Derivative financial instruments: written call options' and '(6)' in r]
    if len(eq)!=1 or len(bs)!=1 or len(opts)!=1:raise StageError('financial statement equity/option witness rejected')
    positions=[]
    for ti,ri,r in records[s+1:e]:
        if not any(r) or header(r):continue
        p=shape(r);p.update(source_table=ti,source_row=ri)
        positions.append(p)
    f=dict(source_record_id=RECORD,source_url=URL,reported_fund_name=FUND,raw_source_sha256=sha256_bytes(raw),
           raw_source_bytes=len(raw),retrieved_at=retrieved,portfolio_as_of_date=ASOF,source_document_publication_date=PUB,
           original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,
           rns_number=RNS,reported_total_listed_equity_value_gbp_thousands=integer(totalrow[2]),
           reported_total_listed_holdings_weight_pct=pct(totalrow[3]),
           reported_equity_financial_statement_gbp_thousands=TOTAL,
           reported_written_call_options_liability_gbp_thousands=OPTIONS_VALUE,
           positions=positions)
    verify(f);return f
def verify(f):
    rows=f['positions'];names=[r['reported_security_name'] for r in rows]
    if len(rows)!=N or len(set(names))!=N:raise StageError('source row count/identity mismatch')
    if sum(r['reported_value_gbp_thousands'] for r in rows)!=TOTAL or f['reported_total_listed_equity_value_gbp_thousands']!=TOTAL:
        raise StageError('source value denominator mismatch')
    if abs(sum(Decimal(r['reported_pct_listed_holdings']) for r in rows)-Decimal(100))>Decimal(N)*Decimal('.005'):
        raise StageError('source rounded listed holdings weights do not reconcile')
    if any(x not in [indexed_tuple(r) for r in rows] for x in INDEX):
        raise StageError('indexed independent factual anchor mismatch')
    if any(abs(Decimal(r['reported_pct_listed_holdings'])-Decimal(r['reported_value_gbp_thousands'])*100/TOTAL)>Decimal('.006') for r in rows):
        raise StageError('source value/weight basis mismatch')
    if f['source_record_id']!=RECORD or f['source_document_publication_date']!=PUB or f['portfolio_as_of_date']!=ASOF:
        raise StageError('source identity/date mismatch')
    return True
def stage(f,out):
    verify(f);payload=encode(f);digest=sha256_bytes(payload);retr=iso_timestamp(f['retrieved_at'],field='retrieved_at')
    sid=stable_id('source',SOURCE,RECORD,f['raw_source_sha256'],digest)
    holder=stable_id('entity-observation',SOURCE,FUND)
    cov='full_disclosed_fund_listed_equity_valuation_table'
    doc=dict(source_document_id=sid,source=SOURCE,jurisdiction='GB',source_url=URL,source_record_id=RECORD,
             source_sha256=digest,raw_source_sha256=f['raw_source_sha256'],raw_source_bytes=f['raw_source_bytes'],
             source_payload_kind='factual_extract_only_no_raw_html',license_url=TERMS,acceptable_use_policy_url=AUP,public_source_home=HOME,
             license_status='public filed material lawful use including commercial subject to terms/AUP; facts only; no branding',
             frequency='semiannual_financial_report',coverage_type=cov,
             coverage_denominator={'disclosed_investment_rows':N,'total_reported_listed_equity_value_gbp_thousands':TOTAL,
                                   'reported_total_listed_holdings_weight_pct':'100.00','target_market_denominator':None},
             reported_valuation_currency='GBP',reported_valuation_unit='thousands',native_currency=None,portfolio_as_of_date=ASOF,
             source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,
             source_vintage_available_from=f['retrieved_at'],retrieved_at=retr,
             coverage_limitations=['full disclosed listed-equity value only; written call option liability separately reported; not cash, derivative positions, beneficial ownership or market census',
                '40 independent FCA indexed factual tuples and source totals; remaining rows source-only, no full independent tuple crosscheck claimed',
                'no reported exact security identifiers, share quantities, native denomination, class, manager or parent mapping; no cross-fund canonical sum'])
    entities=[dict(entity_observation_id=holder,reported_name=FUND,reported_lei=None,entity_type='reported_investment_trust_fund',canonical_entity_id=None,ultimate_parent_id=None,source_document_id=sid)]
    positions=[];secs=[];q=[]
    for r in f['positions']:
        sec=stable_id('reported-security',SOURCE,RECORD,r['reported_security_name'])
        pid=stable_id('position',sid,r['source_table'],r['source_row'])
        secs.append(dict(security_id=sec,source_document_id=sid,reported_security_name=r['reported_security_name'],
                         reported_issuer_name=None,reported_isin=None,reported_ticker=None,reported_exchange=None,canonical_security_id=None,
                         resolution_status='reported_instrument_label_only_unreconciled'))
        pos=dict(r,position_id=pid,source_document_id=sid,source=SOURCE,source_record_id=RECORD,holder_observation_id=holder,
                 reported_holder_name=FUND,reported_holder_lei=None,security_id=sec,reported_issuer_name=None,reported_isin=None,reported_ticker=None,
                 reported_share_class=None,ultimate_parent_id=None,parent_rollup_status='unknown_not_inferred',
                 portfolio_as_of_date=ASOF,source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,
                 source_vintage_available_from=f['retrieved_at'],effective_or_transaction_date=None,trade_date=None,shares=None,
                 market_value=None,native_currency=None,ownership_pct=None,ownership_denominator_shares=None,
                 reported_valuation_currency='GBP',reported_valuation_unit='thousands',
                 reported_market_value_gbp=str(r['reported_value_gbp_thousands']*1000),
                 pct_net_assets=None,pct_portfolio=r['reported_pct_listed_holdings'],pct_portfolio_basis='listed_holdings_only',
                 frequency=doc['frequency'],coverage_type=cov,aggregation_eligibility='withheld_75_share_class_and_fund_firm_reconciliation')
        positions.append(pos);q.append(dict(source_document_id=sid,position_id=pid,security_id=sec,
            reasons=['reported_name_only_no_exact_security_identifier','no_source_share_count','native_security_denomination_unknown',
                     'unreconciled_fund_firm_and_class_overlap','listed_equity_scope_not_full_asset_portfolio'],
            disposition='withhold_from_canonical_aggregation'))
    bundle=finalized_bundle(out,SOURCE,payload,'.json',doc,positions,entities,secs,q,retr)
    m=json.loads((bundle/'manifest.json').read_text())
    expected={'source.json':payload,'source_documents.jsonl':encode(doc),'positions.jsonl':b''.join(map(encode,positions)),
              'entities.jsonl':b''.join(map(encode,entities)),'securities.jsonl':b''.join(map(encode,secs)),'quarantine.jsonl':b''.join(map(encode,q))}
    for n,raw in expected.items():
        if (bundle/n).read_bytes()!=raw or m['files'][n]['sha256']!=sha256_bytes(raw) or m['files'][n]['bytes']!=len(raw):raise StageError('immutable stage mismatch')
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
                # Scope-safe diagnostics only: exact scoped table factual rows,
                # if boundaries can be proved. No original HTML/prose/contact data.
                h=TableRows();h.feed(raw.decode('utf-8','replace'))
                starts=[i for i,(_,_,r) in enumerate(h.rows) if header(r)]
                ends=[i for i,(_,_,r) in enumerate(h.rows) if r and r[0]=='Total invested funds']
                if starts and len(ends)==1 and 0<ends[0]-starts[0]<100:
                    rows=[]
                    for ti,ri,r in h.rows[starts[0]+1:ends[0]]:
                        try:
                            p=shape(r);p.update(source_table=ti,source_row=ri);rows.append(p)
                        except StageError:pass
                    res['diagnostic']={'scoped_numeric_rows':len(rows),'known_index_anchors':sum(indexed_tuple(r) in INDEX for r in rows),
                       'scoped_value_total':sum(r['reported_value_gbp_thousands'] for r in rows)}
                    if rows:(out/'portfolio_factual_cells.json').write_bytes(encode(dict(source_record_id=RECORD,raw_source_sha256=res['raw_source_sha256'],positions=rows)))
    res['position_observations']=res['staged']['counts']['positions'] if res['staged'] else 0
    res['indexed_factual_anchor_rows']=len(INDEX) if res['staged'] else 0
    res['quarantine_rows']=res['position_observations']
    receipt.write_bytes(encode(res));return res
def main():
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=acquire(a.output);print(json.dumps(r,indent=2,sort_keys=True))
    if not r['staged']:raise SystemExit('No validated source observations; diagnostic retained')
if __name__=='__main__':main()
