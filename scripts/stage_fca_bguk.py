#!/usr/bin/env python3
"""FCA public audited-results RNS single full named disclosed equity schedule;
reported sector grouping, values and total-assets weights, explicit private
preference class kept separate. No shares, native currency or parent inference."""
import argparse, datetime as dt, json, re, subprocess, tempfile
from decimal import Decimal
from pathlib import Path
from international_ownership_stage import StageError, VisibleTextParser, sha256_bytes, stable_id, finalized_bundle, iso_timestamp
from stage_fca_investment_trust import TableRows, encode
from stage_fca_japan_trust import integer,pct
SOURCE='fca_nsm_investment_trust'
FUND='Baillie Gifford UK Growth Trust plc'
LEI='549300XX386SYWX8XW22'
RECORD='20a8cf47-aecd-4398-bfe1-6f660696e270'
URL='https://data.fca.org.uk/artefacts/NSM/RNS/'+RECORD+'.html'
HOME='https://data.fca.org.uk/#/nsm/nationalstoragemechanism'
TERMS='https://data.fca.org.uk/artefacts/NSM_Terms_of_Use.pdf'
AUP='https://data.fca.org.uk/artefacts/NSM_General_AUP.pdf'
INDEPENDENT='https://www.theaic.co.uk/companydata/baillie-gifford-uk-growth/announcements/9637890'
ASOF='2026-04-30';PUB='2026-06-26';RNS='8534J'
MAX_BYTES=8*1024*1024
TOTAL=266763;ASSETS=269935;LIQUID=3172
# Exact factual name/value/weight tuples and printed sector sums independently
# corroborated against the same public issuer announcement in AIC archive.
INDEX={
  "Consumer discretionary": [
    [
      "Games Workshop",
      19397,
      "7.2"
    ],
    [
      "4imprint",
      11044,
      "4.1"
    ],
    [
      "Howden Joinery",
      10479,
      "3.9"
    ],
    [
      "Moonpig",
      8901,
      "3.3"
    ],
    [
      "Inchcape",
      8013,
      "3.0"
    ],
    [
      "Burberry",
      4626,
      "1.7"
    ],
    [
      "Greggs",
      2487,
      "0.9"
    ]
  ],
  "Consumer staples": [
    [
      "Diageo",
      4105,
      "1.5"
    ],
    [
      "Applied Nutrition",
      2062,
      "0.8"
    ]
  ],
  "Financials": [
    [
      "AJ Bell",
      12589,
      "4.7"
    ],
    [
      "Prudential",
      9942,
      "3.7"
    ],
    [
      "St. James's Place",
      9935,
      "3.7"
    ],
    [
      "Legal & General",
      9634,
      "3.6"
    ],
    [
      "Molten Ventures",
      7183,
      "2.6"
    ],
    [
      "Lancashire Holdings",
      6882,
      "2.5"
    ],
    [
      "IntegraFin",
      6311,
      "2.3"
    ]
  ],
  "Healthcare": [
    [
      "Genus",
      9198,
      "3.4"
    ],
    [
      "Creo Medical",
      546,
      "0.2"
    ],
    [
      "Oxford Nanopore",
      348,
      "0.1"
    ]
  ],
  "Industrials": [
    [
      "Wise",
      13210,
      "4.9"
    ],
    [
      "Volution Group",
      12740,
      "4.7"
    ],
    [
      "Renishaw",
      10252,
      "3.8"
    ],
    [
      "Experian",
      9766,
      "3.6"
    ],
    [
      "Spirax Group",
      6926,
      "2.6"
    ],
    [
      "Sunbelt Rentals",
      6371,
      "2.4"
    ],
    [
      "Bunzl",
      5579,
      "2.1"
    ],
    [
      "Halma",
      5149,
      "1.9"
    ],
    [
      "Bodycote",
      4941,
      "1.8"
    ],
    [
      "PageGroup",
      1460,
      "0.5"
    ]
  ],
  "Real estate": [
    [
      "Rightmove",
      4534,
      "1.7"
    ],
    [
      "Helical",
      3473,
      "1.3"
    ]
  ],
  "Technology": [
    [
      "Auto Trader Group",
      9792,
      "3.6"
    ],
    [
      "Softcat",
      9315,
      "3.4"
    ],
    [
      "Kainos Group",
      8690,
      "3.2"
    ],
    [
      "Wayve Technologies Ltd Series B Pref.",
      6628,
      "2.5"
    ],
    [
      "RELX",
      4255,
      "1.6"
    ]
  ]
}
SECTOR_TOTALS={'Consumer discretionary':(64947,'24.1'),'Consumer staples':(6167,'2.3'),'Financials':(62476,'23.1'),'Healthcare':(10092,'3.7'),'Industrials':(76394,'28.3'),'Real estate':(8007,'3.0'),'Technology':(38680,'14.3')}
WITNESSES={'total equities':(TOTAL,'98.8'),'net liquid assets':(LIQUID,'1.2'),'total assets':(ASSETS,'100.0')}
PRIVATE='Wayve Technologies Ltd Series B Pref.'
N=sum(map(len,INDEX.values()))
def norm(s):return ' '.join(s.split()).replace('’',"'").replace('‘',"'")
def key(s):return norm(s).casefold()
def head(r):return len(r)==4 and [key(x).replace(' ','') for x in r]==['name','business',"fairvalue£'000",'%oftotalassets']
def label_name(s):
    s=norm(s)
    if re.fullmatch(re.escape(PRIVATE)+r'\s*\^?U',s):return PRIVATE,'U','Series B Pref.'
    return s,None,None
def source_tuple(r):
    return (r['reported_security_name'],r['reported_value_gbp_thousands'],Decimal(r['reported_pct_total_assets']))
def valrow(r,expected):
    return len(r)==4 and not r[1] and integer(r[2])==expected[0] and Decimal(pct(r[3]))==Decimal(expected[1])
def parse(raw,retrieved):
    if not raw or len(raw)>MAX_BYTES:raise StageError('source budget exceeded')
    text=raw.decode('utf-8','strict');vis=VisibleTextParser();vis.feed(text)
    h=' '.join(vis.values[:100]);a=' '.join(vis.values)
    if len(re.findall(r'RNS Number\s*:\s*8534J\s+Baillie Gifford UK Growth Trust PLC\s+26 June 2026',h,re.I))!=1 or LEI not in h:raise StageError('publication header or LEI rejected')
    if not re.search(r'list of investments\s+as at 30 april 2026',a,re.I):raise StageError('portfolio title/date rejected')
    if not re.search(r'denotes unlisted \(private company\) investment',a,re.I):raise StageError('private investment marker legend rejected')
    t=TableRows();t.feed(text);rr=t.rows
    starts=[i for i,(_,_,r) in enumerate(rr) if head(r)]
    ends=[i for i,(_,_,r) in enumerate(rr) if r and key(r[0])=='total assets' and valrow(r,WITNESSES['total assets'])]
    if len(starts)!=1 or len(ends)!=1 or not 0<ends[0]-starts[0]<180:raise StageError('portfolio scope boundaries rejected')
    rows=[];subtotals={};witness={};g=None
    for ti,ri,r in rr[starts[0]+1:ends[0]+1]:
        if not any(r) or head(r):continue
        if len(r)!=4:raise StageError('unexpected portfolio row width')
        label=norm(r[0]);k=key(label)
        if label in INDEX and not any(r[1:]):
            if g is not None or label in subtotals:raise StageError('unclosed sector')
            g=label;continue
        if k in WITNESSES:
            if g is not None or k in witness or not valrow(r,WITNESSES[k]):raise StageError('portfolio totals witness rejected')
            witness[k]={'value_gbp_thousands':integer(r[2]),'pct_total_assets':pct(r[3])};continue
        if g is None:raise StageError('unscoped row')
        if not label and not r[1]:
            if g in subtotals or not valrow(r,SECTOR_TOTALS[g]):raise StageError('sector subtotal mismatch')
            subtotals[g]={'value_gbp_thousands':integer(r[2]),'pct_total_assets':pct(r[3])};g=None;continue
        if not label or not r[1]:raise StageError('unexpected named row')
        name,marker,share_class=label_name(label)
        rows.append(dict(reported_security_name=name,reported_security_label=label,reported_security_label_marker=marker,
            reported_class=share_class,reported_security_scope='unlisted_preference_equity' if marker else 'named_equity_no_explicit_class',
            reported_sector=g,reported_value_gbp_thousands=integer(r[2]),reported_pct_total_assets=pct(r[3]),
            native_currency=None,source_table=ti,source_row=ri))
    if g is not None or set(subtotals)!=set(INDEX) or set(witness)!=set(WITNESSES):raise StageError('incomplete portfolio reconciliation')
    bs=[r for _,_,r in rr if r and key(r[0])=='investments held at fair value through profit or loss' and any(x.replace(',','')==str(TOTAL) for x in r[1:]) and any(x.replace(',','')=='282957' for x in r[1:])]
    if len(bs)!=1:raise StageError('comparative balance sheet equity witness rejected')
    f=dict(source_record_id=RECORD,source_url=URL,reported_fund_name=FUND,reported_fund_lei=LEI,raw_source_sha256=sha256_bytes(raw),raw_source_bytes=len(raw),
        retrieved_at=retrieved,portfolio_as_of_date=ASOF,source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,rns_number=RNS,
        reported_total_equity_value_gbp_thousands=TOTAL,sector_totals=subtotals,portfolio_reconciliation=witness,disclosed_row_count=len(rows),positions=rows)
    verify(f);return f
def verify(f):
    rows=f['positions'];n=len(rows)
    if n!=N or n!=f['disclosed_row_count'] or len(set(r['reported_security_name'] for r in rows))!=n:raise StageError('source row count or identity mismatch')
    if sum(r['reported_value_gbp_thousands'] for r in rows)!=TOTAL or f['reported_total_equity_value_gbp_thousands']!=TOTAL:raise StageError('total named equity value mismatch')
    for g,(v,w) in SECTOR_TOTALS.items():
        ss=[r for r in rows if r['reported_sector']==g]
        if [source_tuple(r) for r in ss]!=[(x[0],x[1],Decimal(x[2])) for x in INDEX[g]]:raise StageError('independent exact sector row tuples mismatch')
        if sum(r['reported_value_gbp_thousands'] for r in ss)!=v or f['sector_totals'][g]!={'value_gbp_thousands':v,'pct_total_assets':w}:raise StageError('named sector subtotal mismatch')
        if abs(sum(Decimal(r['reported_pct_total_assets']) for r in ss)-Decimal(w))>Decimal(len(ss)+1)*Decimal('.05'):raise StageError('sector rounded weight mismatch')
    if any(abs(Decimal(r['reported_pct_total_assets'])-Decimal(r['reported_value_gbp_thousands'])*100/ASSETS)>Decimal('.1001') for r in rows):raise StageError('value/total asset weight mismatch')
    for r in rows:
        name,mark,cls=label_name(r['reported_security_label'])
        if (name,mark,cls)!=(r['reported_security_name'],r['reported_security_label_marker'],r['reported_class']) or r['native_currency'] is not None:raise StageError('label class or native currency mismatch')
        if name==PRIVATE and (mark,cls)!=('U','Series B Pref.'):raise StageError('unlisted preference marker required')
    if f['source_record_id']!=RECORD or f['reported_fund_lei']!=LEI or f['portfolio_as_of_date']!=ASOF or f['source_document_publication_date']!=PUB:raise StageError('fund identity/date mismatch')
    return True
def stage(f,out):
    verify(f);n=len(f['positions']);payload=encode(f);digest=sha256_bytes(payload);retr=iso_timestamp(f['retrieved_at'],field='retrieved_at')
    sid=stable_id('source',SOURCE,RECORD,f['raw_source_sha256'],digest)
    holder=stable_id('entity-observation',SOURCE,FUND);cov='full_disclosed_named_equity_valuation_schedule'
    doc=dict(source_document_id=sid,source=SOURCE,jurisdiction='GB',source_url=URL,source_record_id=RECORD,
         source_sha256=digest,raw_source_sha256=f['raw_source_sha256'],raw_source_bytes=f['raw_source_bytes'],
         source_payload_kind='factual_extract_only_no_raw_html',license_url=TERMS,acceptable_use_policy_url=AUP,public_source_home=HOME,independent_factual_crosscheck=INDEPENDENT,
         license_status='public filed material lawful use including commercial subject to terms/AUP; facts only; no branding',
         frequency='annual_financial_results_report',coverage_type=cov,coverage_denominator={'disclosed_named_equity_rows':n,'total_reported_equity_value_gbp_thousands':TOTAL,
         'sector_totals':f['sector_totals'],'portfolio_reconciliation':f['portfolio_reconciliation'],'target_market_denominator':None},
         reported_valuation_currency='GBP',reported_valuation_unit='thousands',native_currency=None,portfolio_as_of_date=ASOF,reported_fund_lei=LEI,rns_number=RNS,
         source_document_publication_date=PUB,original_public_filing_date=None,latest_position_specific_amendment_date=None,
         source_vintage_available_from=f['retrieved_at'],retrieved_at=retr,
         coverage_limitations=['named equity valuation schedule only, net liquid assets separate, not positions in ordinary shares',
         'one explicitly unlisted private preference class; all other classes unknown','all 36 independently corroborated numeric/name tuples; no source security IDs or share counts',
         'not ownership or listed-only allocation, weights reported on total-assets basis','native denomination and parent unknown'])
    entities=[dict(entity_observation_id=holder,reported_name=FUND,reported_lei=LEI,entity_type='reported_investment_trust_fund',canonical_entity_id=None,ultimate_parent_id=None,source_document_id=sid)]
    positions=[];secs=[];q=[]
    for r in f['positions']:
        sec=stable_id('reported-security',SOURCE,RECORD,r['reported_security_label'])
        pid=stable_id('position',sid,r['source_table'],r['source_row'])
        secs.append(dict(security_id=sec,source_document_id=sid,reported_security_name=r['reported_security_name'],reported_security_scope=r['reported_security_scope'],reported_share_class=r['reported_class'],reported_issuer_name=None,reported_isin=None,reported_ticker=None,reported_exchange=None,canonical_security_id=None,resolution_status='reported_instrument_label_only_unreconciled'))
        positions.append(dict(r,position_id=pid,source_document_id=sid,source=SOURCE,source_record_id=RECORD,holder_observation_id=holder,
             reported_holder_name=FUND,reported_holder_lei=LEI,security_id=sec,reported_issuer_name=None,reported_isin=None,reported_ticker=None,reported_share_class=r['reported_class'],
             ultimate_parent_id=None,parent_rollup_status='unknown_not_inferred',portfolio_as_of_date=ASOF,source_document_publication_date=PUB,
             original_public_filing_date=None,latest_position_specific_amendment_date=None,source_vintage_available_from=f['retrieved_at'],
             effective_or_transaction_date=None,trade_date=None,shares=None,market_value=None,ownership_pct=None,ownership_denominator_shares=None,
             reported_valuation_currency='GBP',reported_valuation_unit='thousands',reported_market_value_gbp=str(r['reported_value_gbp_thousands']*1000),
             pct_net_assets=None,pct_portfolio=None,reported_weight_basis='total_assets',
             frequency=doc['frequency'],coverage_type=cov,aggregation_eligibility='withheld_75_share_class_and_fund_firm_reconciliation'))
        reasons=['reported_name_only_no_exact_security_identifier','no_source_share_count','unreconciled_fund_firm_and_class_overlap','reported_weight_not_ownership_pct','native_security_denomination_unknown']
        if r['reported_class']:reasons+=['unlisted_preference_not_ordinary_equity']
        q.append(dict(source_document_id=sid,position_id=pid,security_id=sec,reasons=reasons,disposition='withhold_from_canonical_aggregation'))
    bundle=finalized_bundle(out,SOURCE,payload,'.json',doc,positions,entities,secs,q,retr)
    m=json.loads((bundle/'manifest.json').read_text())
    expected={'source.json':payload,'source_documents.jsonl':encode(doc),'positions.jsonl':b''.join(map(encode,positions)),'entities.jsonl':b''.join(map(encode,entities)),'securities.jsonl':b''.join(map(encode,secs)),'quarantine.jsonl':b''.join(map(encode,q))}
    for nm,raw in expected.items():
        if (bundle/nm).read_bytes()!=raw or m['files'][nm]['sha256']!=sha256_bytes(raw) or m['files'][nm]['bytes']!=len(raw):raise StageError('immutable stage mismatch')
    return dict(manifest_path=str((bundle/'manifest.json').relative_to(out)),manifest_sha256=sha256_bytes((bundle/'manifest.json').read_bytes()),counts=m['counts'],source_payload_sha256=digest)
def diagnostic(raw):
    # Strictly restricted to known schedule labels, printed numeric cells
    # and source table coordinates; never business narrative or raw HTML.
    t=TableRows();t.feed(raw.decode('utf-8','replace'))
    known={key(z[0]) for g in INDEX.values() for z in g}|{key(x) for x in INDEX}|set(WITNESSES)|{'investments held at fair value through profit or loss'}
    rows=[]
    for ti,ri,r in t.rows:
        if not r:continue
        nm,mark,cls=label_name(r[0]);k=key(nm)
        if head(r):rows.append([ti,ri,'header',len(r)]);continue
        if k in known or (not r[0] and len(r)==4 and not r[1] and all(re.fullmatch(r'[\d,.% ]+',x or '') for x in r[2:])):
            if len(rows)>=250:break
            rows.append([ti,ri,nm,len(r),[x if re.fullmatch(r'[\d,.% ]+',x or '') else None for x in r[1:]],mark,cls])
    return rows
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
        path=Path(td)/'source.html';p=subprocess.run(['curl','--silent','--show-error','--max-time','45','--max-filesize',str(MAX_BYTES),'--write-out','%{http_code}','--output',str(path),URL],capture_output=True,text=True,timeout=55)
        raw=path.read_bytes() if path.exists() else b''
        res.update(http_status=p.stdout.strip(),raw_source_bytes=len(raw),raw_source_sha256=sha256_bytes(raw),retrieved_at=dt.datetime.now(dt.timezone.utc).isoformat())
        if p.returncode or p.stdout.strip()!='200':res['error']='source request rejected; no alternate'
        else:
            try:
                f=parse(raw,res['retrieved_at']);res['staged']=stage(f,out/'staged')
                res['source_scope_counts']={g:sum(r['reported_sector']==g for r in f['positions']) for g in INDEX}
                res['source_scope_totals']=f['sector_totals'];res['reported_total_equity_value_gbp_thousands']=TOTAL
                res['indexed_factual_anchor_rows']=N
            except (StageError,ValueError,UnicodeError) as exc:
                res['error']=str(exc) if isinstance(exc,StageError) else 'source parsing rejected'
                res['diagnostic']=diagnostic(raw)
    res['position_observations']=res['staged']['counts']['positions'] if res['staged'] else 0
    res['quarantine_rows']=res['position_observations'];receipt.write_bytes(encode(res));return res
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=acquire(a.output);print(json.dumps(r,indent=2,sort_keys=True))
    if not r['staged']:raise SystemExit('No validated observations; diagnostic retained')
