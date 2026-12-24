#!/usr/bin/env python3
"""Bounded FCA NSM investment trust half-year report, source-only factual extract.
Do not distribute source PDF, report text, third-party classification or inferred class.
"""
import argparse,datetime as dt,json,re,subprocess,tempfile
from decimal import Decimal
from pathlib import Path
from international_ownership_stage import StageError,sha256_bytes,stable_id,finalized_bundle,iso_timestamp
SOURCE='fca_nsm_investment_trust'
FUND='The North American Income Trust plc'
RECORD='NI-000151847'
URL='https://data.fca.org.uk/artefacts/NSM/DirectUpload/'+RECORD+'/'+RECORD+'.pdf'
HOME='https://data.fca.org.uk/#/nsm/nationalstoragemechanism'
TERMS='https://data.fca.org.uk/artefacts/NSM_Terms_of_Use.pdf'
AUP='https://data.fca.org.uk/artefacts/NSM_General_AUP.pdf'
ASOF='2026-07-31'
MAX_BYTES=12*1024*1024
# Independently indexed NSM PDF pp13/14 (physical PDF pages15/16). No ICB/other industry classifications.
INDEX='''Chevron|27065|5.0
CVS Health|23278|4.3
Lamar Advertising|19003|3.5
Philip Morris|18428|3.4
Bank of America|18419|3.4
Enbridge|16193|3.0
PNC Financial Services|15782|2.9
Gaming & Leisure Properties|14981|2.7
Texas Instruments|14334|2.7
Johnson & Johnson|14293|2.6
Verizon Communications|13916|2.6
Union Pacific|13026|2.4
RTX|12795|2.4
Morgan Stanley|12519|2.3
Broadcom|12437|2.3
U.S. Bancorp|11704|2.2
OneMain|11625|2.2
Eaton|11585|2.1
The Walt Disney Company|11439|2.1
WEC Energy|11384|2.1
CMS Energy|11237|2.1
Restaurant Brands International|10998|2.0
Marsh McLennan|10576|2.0
Xcel Energy|10168|1.9
CME Group|9949|1.8
Home Depot|9869|1.8
Goldman Sachs|9829|1.8
Abbott Laboratories|9822|1.8
Emerson Electric|9463|1.8
Dell Technologies|9031|1.7
Medtronic|8884|1.6
American Express|8749|1.6
Danaher|8697|1.6
Microsoft|8634|1.6
Trane Technologies|8454|1.6
Amphenol|8358|1.5
Royal Caribbean Cruises|8276|1.5
Lam Research|7620|1.4
Coca-Cola|7484|1.4
AbbVie|7456|1.4
Bristol-Myers Squibb|7278|1.3
Target|6442|1.2
Accenture|6166|1.1
Progressive|5892|1.1
Bank of New York Mellon|5811|1.1
Zoetis|5742|1.1
Alphabet|5300|1.0
Comcast|3561|0.7
Intuit|3523|0.7
Nike|3099|0.6'''
EXPECTED=[(a,int(v),w) for a,v,w in [l.split('|') for l in INDEX.splitlines()]]
SUBTOTALS={10:('Ten largest investments',181776,'33.5'),20:('Twenty largest investments',304206,'56.2'),30:('Thirty largest investments',405148,'74.9'),40:('Forty largest investments',487760,'90.1'),50:('Fifty largest investments',540574,'100.0')}
TOTAL=('Total investments',540574,'100.0')
PAIR=re.compile(r'(?<!\S)([\d,]+)\s{2,}(\d+\.\d)\s*%?\s*$')
def norm(x):
    return re.sub(r'\s+','',x.casefold().replace('–','-').replace('—','-').replace('’',"'"))
def encode(x):return (json.dumps(x,sort_keys=True,ensure_ascii=False)+'\n').encode()
def sequence(start,end):
    seq=[]
    for i in range(start,end):
        seq.append((EXPECTED[i],i+1))
        if i+1 in SUBTOTALS:seq.append((SUBTOTALS[i+1],None))
    if end==50:seq.append((TOTAL,None))
    return seq
def candidate_cells(p):
    # The leftmost table column is the company name. The third-party industry column
    # is never persisted. Numeric tail and ordering are source facts independently matched.
    lines=p.splitlines(); out=[]
    h=next((i for i,l in enumerate(lines) if 'Company' in l and 'Industry' in l),None)
    if h is None:raise StageError('required company and industry-column header absent')
    col=lines[h].index('Industry')
    for li,l in enumerate(lines[h+1:],h+1):
        m=PAIR.search(l)
        if not m:continue
        prefix=l[:m.start()]
        name=re.split(r'\s{2,}',prefix.strip(),maxsplit=1)[0]
        # Company labels occupy the first column even if an industry label runs close.
        bycol=prefix[:col].strip()
        # retain only bounded actual leftmost cell as literal source evidence
        if name not in {x[0] for x in EXPECTED}|{x[0] for x in SUBTOTALS.values()}|{TOTAL[0]} and bycol:
            name=bycol
        out.append(dict(line=li+1,name=name,value=int(m[1].replace(',','')),weight=m[2]))
    return out
def page_facts(pi,p):
    n=norm(p)
    checks={'fund_name':norm(FUND) in n,'report_date':'31july2026' in n,'portfolio':'investmentportfolio' in n,
            'valuation_currency_unit':bool(re.search(r"£\s*[’'‘]?\s*000",p)),'weight_basis':'%ofportfolio' in n,
            'continued':('continued' in n if pi==16 else True)}
    return dict(source_page=pi,checks=checks,cells=candidate_cells(p))
def parse_facts(pages,raw_sha,raw_bytes,retrieved):
    if [p['source_page'] for p in pages]!=[15,16]:raise StageError('exact physical page scope mismatch')
    rows=[]
    for page,(start,end) in zip(pages,((0,20),(20,50))):
        if set(page['checks'])!={'fund_name','report_date','portfolio','valuation_currency_unit','weight_basis','continued'} or not all(page['checks'].values()):raise StageError('source title/date/valuation units or portfolio weight basis rejected')
        seq=sequence(start,end); cells=page['cells']
        if len(cells)!=len(seq):raise StageError('complete source row/subtotal count mismatch')
        for c,(expected,rank) in zip(cells,seq):
            name,value,weight=expected
            if (norm(c['name']),c['value'],Decimal(c['weight']))!=(norm(name),value,Decimal(weight)):
                raise StageError('source name/value/weight or subtotal mismatch')
            if rank is not None:
                rows.append(dict(reported_security_name=c['name'],reported_value_gbp_thousands=c['value'],
                                 reported_pct_investment_portfolio=c['weight'],source_page=page['source_page'],source_line=c['line'],source_row=rank))
    f=dict(source_record_id=RECORD,source_url=URL,portfolio_as_of_date=ASOF,raw_source_sha256=raw_sha,raw_source_bytes=raw_bytes,retrieved_at=retrieved,
           source_document_publication_date=None,original_public_filing_date=None,latest_position_specific_amendment_date=None,
           positions=rows,source_subtotals={str(k):list(v) for k,v in SUBTOTALS.items()},reported_investment_total_gbp_thousands=540574,
           reported_investment_pct_total='100.0',displayed_rows=50,page_counts={'15':20,'16':30})
    verify(f);return f
def verify(f):
    if (f['source_record_id'],f['source_url'],f['portfolio_as_of_date'])!=(RECORD,URL,ASOF):raise StageError('source identity or date mismatch')
    if any(f[k] is not None for k in ('source_document_publication_date','original_public_filing_date','latest_position_specific_amendment_date')):raise StageError('unverified lineage')
    rs=f['positions']
    if f['page_counts']!={'15':20,'16':30} or f['displayed_rows']!=50 or len(rs)!=50 or [r['source_row'] for r in rs]!=list(range(1,51)):raise StageError('source scope mismatch')
    if [r['source_page'] for r in rs]!=[15]*20+[16]*30:raise StageError('source page assignment mismatch')
    if [(norm(r['reported_security_name']),r['reported_value_gbp_thousands'],Decimal(r['reported_pct_investment_portfolio'])) for r in rs]!=[(norm(a),v,Decimal(w)) for a,v,w in EXPECTED]:raise StageError('independent roster mismatch')
    if f['source_subtotals']!={str(k):list(v) for k,v in SUBTOTALS.items()} or f['reported_investment_total_gbp_thousands']!=540574 or f['reported_investment_pct_total']!='100.0':raise StageError('source subtotal metadata mismatch')
    for n,(_,v,w) in SUBTOTALS.items():
        if sum(r['reported_value_gbp_thousands'] for r in rs[:n])!=v or sum(Decimal(r['reported_pct_investment_portfolio']) for r in rs[:n])!=Decimal(w):raise StageError('reported subtotal fails reconciliation')
    return True
def stage(f,out):
    verify(f);payload=encode(f);digest=sha256_bytes(payload);retr=iso_timestamp(f['retrieved_at'],field='retrieved_at')
    sid=stable_id('source',SOURCE,RECORD,f['raw_source_sha256'],digest)
    hid=stable_id('entity-observation',SOURCE,FUND)
    cov='full_disclosed_investment_portfolio_valuation_rows_only'
    common=dict(source_document_id=sid,source=SOURCE,frequency='semiannual_financial_report',coverage_type=cov,portfolio_as_of_date=ASOF,
                source_document_publication_date=None,original_public_filing_date=None,latest_position_specific_amendment_date=None,
                source_vintage_available_from=f['retrieved_at'])
    doc=dict(**common,jurisdiction='GB',source_url=URL,source_record_id=RECORD,source_sha256=digest,raw_source_sha256=f['raw_source_sha256'],
             raw_source_bytes=f['raw_source_bytes'],source_payload_kind='factual_extract_only_no_raw_pdf_or_industry_classifications',
             license_url=TERMS,acceptable_use_policy_url=AUP,public_source_home=HOME,
             license_status='public filed material lawful use subject to NSM terms and AUP; no branding or raw PDF redistribution',
             coverage_denominator={'disclosed_investment_rows':50,'reported_investment_total_gbp_thousands':540574,'reported_portfolio_pct_total':'100.0','target_market_denominator':None},
             reported_valuation_currency='GBP',reported_valuation_unit='thousands',native_currency=None,retrieved_at=retr,
             coverage_limitations=['complete disclosed holdings list by reported valuation, not a census of NAV assets or beneficial shares','source weight is percentage of investments, not ownership or share count','source reports no ISIN, ticker, share class, actual position shares or native denomination','third-party industry classification omitted','no fund/firm or parent look-through'])
    entities=[dict(entity_observation_id=hid,reported_name=FUND,entity_type='reported_investment_trust_portfolio',canonical_entity_id=None,ultimate_parent_id=None,source_document_id=sid)]
    positions=[];secs=[];q=[]
    for row in f['positions']:
        sec=stable_id('reported-security',SOURCE,RECORD,row['reported_security_name']);pid=stable_id('position',sid,row['source_page'],row['source_line'])
        secs.append(dict(security_id=sec,source_document_id=sid,reported_security_name=row['reported_security_name'],reported_issuer_name=None,reported_isin=None,reported_ticker=None,canonical_security_id=None,resolution_status='reported_instrument_label_only_unreconciled'))
        positions.append(dict(row,**common,position_id=pid,source_record_id=RECORD,holder_observation_id=hid,reported_holder_name=FUND,security_id=sec,
                              reported_issuer_name=None,reported_isin=None,reported_ticker=None,reported_share_class=None,
                              ultimate_parent_id=None,parent_rollup_status='unknown_not_inferred',effective_or_transaction_date=None,trade_date=None,
                              shares=None,market_value=None,native_currency=None,reported_valuation_currency='GBP',reported_valuation_unit='thousands',
                              ownership_denominator_shares=None,pct_portfolio=None,aggregation_eligibility='withheld_75_share_class_and_fund_firm_reconciliation'))
        q.append(dict(source_document_id=sid,position_id=pid,security_id=sec,reasons=['no_reported_security_identity','no_reported_shares','valuation_currency_not_native_currency','unreconciled_fund_firm_and_class_overlap'],disposition='withhold_from_canonical_aggregation'))
    bundle=finalized_bundle(out,SOURCE,payload,'.json',doc,positions,entities,secs,q,retr)
    m=json.loads((bundle/'manifest.json').read_text())
    files={'source.json':payload,'source_documents.jsonl':encode(doc),'positions.jsonl':b''.join(map(encode,positions)),
           'entities.jsonl':b''.join(map(encode,entities)),'securities.jsonl':b''.join(map(encode,secs)),'quarantine.jsonl':b''.join(map(encode,q))}
    for n,b in files.items():
        if (bundle/n).read_bytes()!=b or m['files'][n]['sha256']!=sha256_bytes(b) or m['files'][n]['bytes']!=len(b):raise StageError('immutable stage mismatch')
    return dict(manifest_path=str((bundle/'manifest.json').relative_to(out)),manifest_sha256=sha256_bytes((bundle/'manifest.json').read_bytes()),counts=m['counts'])
def acquire(out):
    out.mkdir(parents=True,exist_ok=True);receipt=out/'receipt.json'
    if receipt.exists():
        result=json.loads(receipt.read_text())
        if result['staged']:
            b=(out/'staged'/result['staged']['manifest_path']).parent
            if stage(json.loads((b/'source.json').read_text()),out/'staged')!=result['staged']:raise StageError('replay mismatch')
        return result
    if any(out.iterdir()):raise StageError('incomplete previous batch; do not overwrite')
    res=dict(source=SOURCE,source_url=URL,source_record_id=RECORD,selection_denominator=1,attempted_records=1,
             raw_payload_redistributed=False,canonical_merge_performed=False,canonical_eligible_rows=0,staged=None,
             prior_failed_run_id=51560690661,prior_failure_artifact_id=17757274400,prior_failure_zip_sha256='001a03579d4269a9bae33d4827c4597756db48bb689549aed46d29ff94f19f45',prior_source_requests=1,prior_successful_source_bytes=0,total_source_request_budget=2)
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/'source.pdf'
        p=subprocess.run(['curl','--silent','--show-error','--max-time','45','--max-filesize',str(MAX_BYTES),'--write-out','%{http_code}','--output',str(path),URL],capture_output=True,text=True,timeout=55)
        raw=path.read_bytes() if path.exists() else b''
        res.update(curl_exit_code=p.returncode,source_failure_class=('size_cap' if p.returncode==63 else 'timeout' if p.returncode==28 else 'transport' if p.returncode else None),http_status=p.stdout.strip(),raw_source_bytes=len(raw),raw_source_sha256=sha256_bytes(raw),retrieved_at=dt.datetime.now(dt.timezone.utc).isoformat())
        if p.returncode or p.stdout.strip()!='200' or not raw.startswith(b'%PDF'):res['error']='source request rejected or invalid PDF; no alternate'
        else:
            pages=[]
            try:
                proc=subprocess.run(['pdftotext','-layout','-f','15','-l','16',str(path),'-'],capture_output=True,check=True,timeout=30)
                text=proc.stdout.decode('utf-8');spl=text.split('\f');spl=[x for x in spl if x.strip()]
                if len(spl)!=2:raise StageError('required two source pages absent')
                for pi,pg in zip((15,16),spl):pages.append(page_facts(pi,pg))
                f=parse_facts(pages,res['raw_source_sha256'],len(raw),res['retrieved_at'])
                res['staged']=stage(f,out/'staged')
            except (StageError,ValueError,UnicodeError,subprocess.SubprocessError) as e:
                res['error']=str(e) if isinstance(e,StageError) else 'source parsing rejected'
                # Restrict diagnostics to known company/subtotal labels and factual numeric cells.
                # No unrelated text, source page content, industry classes or raw PDF retained.
                allowed={norm(x[0]) for x in EXPECTED}|{norm(x[0]) for x in SUBTOTALS.values()}|{norm(TOTAL[0])}
                for x in pages:
                    for c in x['cells']:
                        if norm(c['name']) not in allowed:c['name']='UNMATCHED_SOURCE_LABEL_WITHHELD'
                if pages:(out/'factual_cells.json').write_bytes(encode(dict(source_record_id=RECORD,raw_source_sha256=res['raw_source_sha256'],pages=pages)))
    receipt.write_bytes(encode(res));return res
def main():
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=acquire(a.output);print(json.dumps(r,sort_keys=True,indent=2))
    if not r['staged']:raise SystemExit('No validated source observations; diagnostic retained')
if __name__=='__main__':main()
