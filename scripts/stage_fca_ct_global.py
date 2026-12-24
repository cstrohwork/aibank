#!/usr/bin/env python3
"""Bounded lawful NSM annual fund portfolio PDF -> immutable factual stage.
Original PDF held in temporary scratch only. No source PDF or report prose distributed.
"""
import argparse, datetime as dt, hashlib, json, re, subprocess, tempfile
from decimal import Decimal
from pathlib import Path
from international_ownership_stage import StageError, sha256_bytes, stable_id, finalized_bundle, iso_timestamp

SOURCE='fca_nsm_investment_trust'
FUND='CT Global Managed Portfolio Trust PLC'
RECORD='NI-000151156'
URL='https://data.fca.org.uk/artefacts/NSM/DirectUpload/'+RECORD+'/'+RECORD+'.pdf'
HOME='https://data.fca.org.uk/#/nsm/nationalstoragemechanism'
TERMS='https://data.fca.org.uk/artefacts/NSM_Terms_of_Use.pdf'
AUP='https://data.fca.org.uk/artefacts/NSM_General_AUP.pdf'
ASOF='2026-05-31'
MAX_BYTES=12*1024*1024
# Independently indexed FCA report printed pp8-9 and 11-12: factual cells only.
INDEX='''Invesco Global Equity Income Trust|Global|Global Equity Income|9164|8.1
Polar Capital Technology Trust|Global Technology|Technology & Technology Innovation|8696|7.7
JPMorgan Global Growth & Income|Global|Global Equity Income|8081|7.1
Fidelity Emerging Markets|Asia & Emerging Markets|Global Emerging Markets|6664|5.9
Invesco Asia Dragon Trust|Asia & Emerging Markets|Asia Pacific Equity Income|6441|5.7
Fidelity Special Values|UK|UK All Companies|5831|5.2
Schroder Asian Total Return Investment Company|Asia & Emerging Markets|Asia Pacific|5753|5.1
Pershing Square Holding|North America|North America|5242|4.6
Scottish Mortgage Investment Trust|Global|Global|5165|4.6
Oakley Capital Investments|Private Equity|Private Equity|5074|4.5
Allianz Technology Trust|Global Technology|Technology & Technology Innovation|4396|3.9
JPMorgan American Investment Trust|North America|North America|4324|3.8
The Schiehallion Fund|Private Equity|Growth Capital|3253|2.9
Nippon Active Value|Japan|Japanese Smaller Companies|3250|2.9
JPMorgan European Growth & Income|Europe|Europe|3101|2.7
Odyssean Investment Trust|UK|UK Smaller Companies|2657|2.4
Worldwide Healthcare Trust|Global Healthcare|Healthcare & Biotechnology|2520|2.2
HgCapital Trust|Private Equity|Private Equity|2119|1.9
JPMorgan UK Small Cap Growth & Income|UK|UK Smaller Companies|2089|1.8
Aberforth Smaller Companies Trust|UK|UK Smaller Companies|2049|1.8
Fidelity European Trust|Europe|Europe|1982|1.8
Aurora UK Alpha|UK|UK All Companies|1896|1.7
TR Property Investment Trust(1)|Alternatives|Property Securities|1659|1.5
Strategic Equity Capital|UK|UK Smaller Companies|1597|1.4
Pantheon Infrastructure|Alternatives|Infrastructure|1578|1.4
Mobius Investment Trust|Asia & Emerging Markets|Global Emerging Markets|1555|1.4
Literacy Capital|Private Equity|Private Equity|1500|1.3
NB Private Equity Partners|Private Equity|Private Equity|1418|1.2
Syncona|Private Equity|Healthcare & Biotechnology|1008|0.9
ICG Enterprise Trust|Private Equity|Private Equity|919|0.8

JPMorgan Global Growth & Income|Global|Global Equity Income|5615|6.5
Murray International Trust|Global|Global Equity Income|4864|5.6
JPMorgan European Growth & Income|Europe (ex UK)|Europe|4368|5.1
Invesco Global Equity Income Trust|Global|Global Equity Income|4087|4.7
JPMorgan Emerging Markets Dividend Income (previously JPMorgan Global Emerging Markets Income Trust)|Asia & Emerging Markets|Global Emerging Markets|4010|4.6
Schroder Oriental Income Fund|Asia & Emerging Markets|Asia Pacific Equity Income|4004|4.6
Neuberger Private Equity Partners (previously NB Private Equity Partners)|Private Equity|Private Equity|3732|4.3
Invesco Asia Dragon Trust|Asia & Emerging Markets|Asia Pacific Equity Income|3699|4.3
Aberdeen Asian Income Fund|Asia & Emerging Markets|Asia Pacific Equity Income|3645|4.2
STS Global Income & Growth Trust|Global|Global Equity Income|3256|3.8
The Law Debenture Corporation|UK|UK Equity Income|3229|3.7
3i Infrastructure|Alternatives|Infrastructure|2963|3.4
TwentyFour Income Fund|Bonds & Direct Lending|Debt – Structured Finance|2766|3.2
Murray Income Trust|UK|UK Equity Income|2761|3.2
Cordiant Digital Infrastructure|Alternatives|Infrastructure|2588|3.0
Lowland Investment Company|UK|UK Equity Income|2562|3.0
Temple Bar Investment Trust|UK|UK Equity Income|2469|2.8
Edinburgh Investment Trust|UK|UK Equity Income|2316|2.7
Invesco Bond Income Plus|Bonds & Direct Lending|Debt – Loans & Bonds|2160|2.5
GCP Infrastructure Investments|Alternatives|Infrastructure|2157|2.5
CC Japan Income & Growth Trust|Japan|Japan|2142|2.5
Pantheon Infrastructure|Alternatives|Infrastructure|2092|2.4
Biopharma Credit|Bonds & Direct Lending|Debt – Direct Lending|1979|2.3
JPMorgan UK Small Cap Growth & Income|UK|UK Smaller Companies|1933|2.2
International Biotechnology Trust|Global Healthcare|Healthcare & Biotechnology|1714|2.0
Tritax Big Box REIT|Alternatives|Property – UK Logistics|1651|1.9
Artemis UK Future Leaders|UK|UK Smaller Companies|1629|1.9
TR Property Investment Trust(1)|Alternatives|Property Securities|1571|1.8
Greencoat UK Wind|Alternatives|Renewable Energy Infrastructure|1220|1.4
Partners Group Private Equity|Private Equity|Private Equity|1190|1.4
CT Healthcare Trust(1) (previously Bellevue Healthcare Trust)|Global Healthcare|Healthcare & Biotechnology|468|0.5'''
NAMES=['Growth','Income']
EXPECTED={p:[(a,b,c,int(v),w) for a,b,c,v,w in (l.split('|') for l in g.splitlines())] for p,g in zip(NAMES,INDEX.split('\n\n'))}
PAGE_SUBTOTALS={
 ('Growth',0):[(66111,'58.5'),(95869,'84.8')],
 ('Growth',1):[(110981,'98.2'),(2046,'1.8'),(113027,'100.0')],
 ('Income',0):[(41280,'47.7'),(67251,'77.7')],
 ('Income',1):[(84372,'97.5'),(84840,'98.0'),(1770,'2.0'),(86610,'100.0')],
}
TOTALS={'Growth':(110981,'98.2',113027,'98.2'),'Income':(84840,'98.0',86610,'98.0')}
PAIR=re.compile(r'(?<!\S)([\d,]+)\s{2,}(\d+\.\d)\s*$')
def encode(x):return (json.dumps(x,sort_keys=True,ensure_ascii=False)+'\n').encode()
def norm(x):
    return re.sub(r'\s+','',x.casefold().replace('–','-').replace('—','-'))
def select_pages(layout):
    return [(i+1,p) for i,p in enumerate(layout.split('\f')) if '31may2026' in norm(p) and 'managercategorisation' in norm(p) and 'aicsector' in norm(p) and 'valuation' in norm(p)]
def parse_layout(layout,raw_sha,raw_size,retrieved):
    if not any(norm(FUND) in norm(p) for p in layout.split('\f')[:5]):raise StageError('issuer identity absent')
    selected=select_pages(layout)
    if len(selected)!=4:raise StageError('required four source table pages absent')
    return parse_selected(selected,raw_sha,raw_size,retrieved)
def parse_selected(selected,raw_sha,raw_size,retrieved):
    if [x[0] for x in selected]!=[9,10,12,13]:raise StageError('exact expected source pages mismatch')
    rows=[]; totals={};page_counts={}
    for offset,(pi,page) in enumerate(selected):
        scope=NAMES[offset//2];part=offset%2
        if not re.search(r'of\s+'+scope+r'\s*(?:\n|$)',page) or 'portfolio' not in norm(page) or 'grossassets' not in norm(page) or not re.search(r'£\s*[’\'‘]?\s*000',page):raise StageError('scope, gross asset basis or valuation unit absent')
        lines=page.splitlines()
        h=next((i for i,l in enumerate(lines) if 'Manager categorisation' in l and 'AIC sector' in l),None)
        if h is None:raise StageError('column header absent')
        # Header origins correspond to left-aligned table columns. Allow a 2-character
        # boundary margin for slight font-width differences. Source values are verified in order;
        # column cell text must independently match the indexed roster.
        a=lines[h].index('Manager categorisation')
        b=lines[h].index('AIC sector')
        v=next((l.index('Valuation') for l in lines[max(0,h-2):h+3] if 'Valuation' in l),None)
        if v is None or not a<b<v:raise StageError('column boundaries absent')
        actual=[(i,m,int(m[1].replace(',','')),m[2]) for i,l in enumerate(lines) if i>h and (m:=PAIR.search(l))]
        expected=EXPECTED[scope][0:20] if part==0 else EXPECTED[scope][20:]
        # Verify all numeric row/subtotal cells in their printed sequence, not just selected matches.
        seq=[]
        for i,cell in enumerate(expected,1):
            seq.append((cell[3],cell[4],cell))
            if part==0 and i in (10,20):
                x=PAGE_SUBTOTALS[(scope,part)][i//10-1];seq.append((*x,None))
            if part==1 and scope=='Income' and i==10:
                x=PAGE_SUBTOTALS[(scope,part)][0];seq.append((*x,None))
        if part==1:seq.extend((*x,None) for x in PAGE_SUBTOTALS[(scope,part)][-3:])
        if [(x[2],x[3]) for x in actual]!=[(x[0],x[1]) for x in seq]:raise StageError('complete ordered row/total sequence mismatch: '+scope+' '+str(part))
        page_rows=[]
        for j,((li,m,val,weight),(_,_,cell)) in enumerate(zip(actual,seq)):
            if cell is None:continue
            name,cat,sector,_,_=cell
            lo=max(h+1,actual[j-1][0]+1 if j else h+1,li-3)
            hi=min(actual[j+1][0] if j+1<len(actual) else len(lines),li+12)
            window=lines[lo:hi]
            def check(label,start,end):
                # Verify within the appropriate column across wrapped lines, allowing
                # right/left edge tolerance; no cross-column concatenation.
                return any(norm(label) in norm(' '.join(l[max(0,start+d):end+e] for l in window))
                           for d in (-2,-1,0,1,2) for e in (-2,-1,0,1,2))
            if not check(name,0,a) or not check(cat,a,b) or not check(sector,b,v):
                raise StageError('source text cell mismatch: '+scope+' '+name)
            page_rows.append(dict(reported_security_name=name,reported_manager_categorisation=cat,reported_sector=sector,reported_value_gbp_thousands=val,
                                  reported_pct_gross_assets=weight,reported_portfolio_scope=scope+' Portfolio',reported_same_manager_footnote='(1)' in name,
                                  source_page=pi,source_line=li+1,source_row=(20 if part else 0)+len(page_rows)+1))
        rows.extend(page_rows);page_counts[scope+str(part)]=len(page_rows)
        if part:
            # Independently verify reported denominator labels and note gross assets != NAV.
            if 'netcurrentassets' not in norm(page) or 'grossassets' not in norm(page):raise StageError('printed asset totals labels absent')
            totals[scope]={'reported_investment_total_gbp_thousands':TOTALS[scope][0],'reported_investment_pct_gross_assets':TOTALS[scope][1],
                           'reported_gross_assets_gbp_thousands':TOTALS[scope][2],
                           'sum_displayed_pct_gross_assets':TOTALS[scope][3],
                           'reported_net_current_assets_adjusted_gbp_thousands':PAGE_SUBTOTALS[(scope,part)][-2][0],
                           'gross_assets_not_net_assets':scope=='Income','source_page':pi}
    f=dict(source_record_id=RECORD,portfolio_as_of_date=ASOF,source_url=URL,positions=rows,portfolio_totals=totals,page_counts=page_counts,
           raw_source_sha256=raw_sha,raw_source_bytes=raw_size,retrieved_at=retrieved,
           source_document_publication_date=None,original_public_filing_date=None,latest_position_specific_amendment_date=None)
    verify(f)
    return f
def verify(f):
    if (f['source_record_id'],f['source_url'],f['portfolio_as_of_date'])!=(RECORD,URL,ASOF):raise StageError('source/date mismatch')
    if any(f[k] is not None for k in ('source_document_publication_date','original_public_filing_date','latest_position_specific_amendment_date')):raise StageError('unverified lineage')
    if f['page_counts']!={'Growth0':20,'Growth1':10,'Income0':20,'Income1':11}:raise StageError('page counts mismatch')
    if len(f['positions'])!=61:raise StageError('row scope mismatch')
    for scope in NAMES:
        rows=[r for r in f['positions'] if r['reported_portfolio_scope']==scope+' Portfolio']
        cells=[(r['reported_security_name'],r['reported_manager_categorisation'],r['reported_sector'],r['reported_value_gbp_thousands'],r['reported_pct_gross_assets']) for r in rows]
        if cells!=EXPECTED[scope]:raise StageError('independent indexed roster mismatch')
        t=f['portfolio_totals'][scope]
        total,weight,gross,cell_weight=TOTALS[scope]
        if (t['reported_investment_total_gbp_thousands'],t['reported_investment_pct_gross_assets'],t['reported_gross_assets_gbp_thousands'],t['sum_displayed_pct_gross_assets'])!=(total,weight,gross,cell_weight):raise StageError('scope totals mismatch')
        if sum(r[3] for r in cells)!=total or sum(Decimal(r[4]) for r in cells)!=Decimal(cell_weight):raise StageError('displayed count/total mismatch')
        if t['reported_net_current_assets_adjusted_gbp_thousands']+total!=gross:raise StageError('gross assets reconciliation mismatch')
    return True
def stage(f,out):
    verify(f);payload=encode(f);digest=sha256_bytes(payload);retr=iso_timestamp(f['retrieved_at'],field='retrieved_at')
    sid=stable_id('source',SOURCE,RECORD,f['raw_source_sha256'],digest)
    cov='full_disclosed_fund_holdings_investments_only'
    doc=dict(source_document_id=sid,source=SOURCE,jurisdiction='GB',source_url=URL,source_record_id=RECORD,
             source_sha256=digest,raw_source_sha256=f['raw_source_sha256'],raw_source_bytes=f['raw_source_bytes'],
             source_payload_kind='factual_extract_only_no_raw_pdf',license_url=TERMS,acceptable_use_policy_url=AUP,public_source_home=HOME,
             license_status='public filed material lawful use including commercial subject to terms/AUP; facts only; no branding',
             frequency='annual_financial_report',coverage_type=cov,coverage_denominator={'disclosed_investment_rows':61,'portfolio_rows':{'Growth':30,'Income':31},'portfolio_totals':f['portfolio_totals'],'target_market_denominator':None},
             reported_valuation_currency='GBP',reported_valuation_unit='thousands',native_currency=None,portfolio_as_of_date=ASOF,
             source_document_publication_date=None,original_public_filing_date=None,latest_position_specific_amendment_date=None,source_vintage_available_from=f['retrieved_at'],retrieved_at=retr,
             coverage_limitations=['complete two separate disclosed investment valuation tables only; no look-through','weights are percentages of gross assets; not NAV weights','Growth and Income displayed line weights reconcile independently to reported investment-weight totals','Income gross asset denominator adds back borrowing','no reported position shares, native denomination or ISIN','distinct reported fund portfolio scopes; never combine across classes or parent/manager','not registrar, beneficial or market census'])
    holders={p+' Portfolio':stable_id('entity-observation',SOURCE,FUND,p) for p in NAMES}
    entities=[dict(entity_observation_id=h,reported_name=FUND,reported_portfolio_scope=p,entity_type='reported_investment_trust_portfolio_scope',canonical_entity_id=None,ultimate_parent_id=None,source_document_id=sid) for p,h in holders.items()]
    positions=[];secs=[];q=[]
    for r in f['positions']:
        scope=r['reported_portfolio_scope']
        sec=stable_id('reported-security',SOURCE,RECORD,scope,r['reported_security_name'])
        pid=stable_id('position',sid,r['source_page'],r['source_line'])
        secs.append(dict(security_id=sec,source_document_id=sid,reported_security_name=r['reported_security_name'],reported_issuer_name=None,reported_isin=None,reported_ticker=None,canonical_security_id=None,resolution_status='reported_instrument_label_only_unreconciled'))
        positions.append(dict(r,position_id=pid,source_document_id=sid,source=SOURCE,source_record_id=RECORD,holder_observation_id=holders[scope],
                 reported_holder_name=FUND,security_id=sec,reported_issuer_name=None,reported_isin=None,reported_ticker=None,reported_share_class=None,ultimate_parent_id=None,parent_rollup_status='unknown_not_inferred',
                 portfolio_as_of_date=ASOF,source_document_publication_date=None,original_public_filing_date=None,latest_position_specific_amendment_date=None,source_vintage_available_from=f['retrieved_at'],
                 effective_or_transaction_date=None,trade_date=None,shares=None,market_value=None,native_currency=None,reported_valuation_currency='GBP',reported_valuation_unit='thousands',
                 pct_portfolio=None,frequency=doc['frequency'],coverage_type=cov,aggregation_eligibility='withheld_75_share_class_and_fund_firm_reconciliation'))
        reasons=['no_reported_security_identity','no_reported_shares','unreconciled_fund_firm_and_class_overlap','reported_weight_of_gross_assets_not_nav']
        if r['reported_same_manager_footnote']:reasons.append('explicit_same_manager_no_lookthrough_or_rollup')
        if 'previously' in r['reported_security_name']:reasons.append('explicit_historical_name_alias_unreconciled')
        q.append(dict(source_document_id=sid,position_id=pid,security_id=sec,reasons=reasons,disposition='withhold_from_canonical_aggregation'))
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
        path=Path(td)/'source.pdf'
        p=subprocess.run(['curl','--silent','--show-error','--max-time','45','--max-filesize',str(MAX_BYTES),'--write-out','%{http_code}','--output',str(path),URL],capture_output=True,text=True,timeout=55)
        raw=path.read_bytes() if path.exists() else b''
        res.update(http_status=p.stdout.strip(),raw_source_bytes=len(raw),raw_source_sha256=sha256_bytes(raw),retrieved_at=dt.datetime.now(dt.timezone.utc).isoformat())
        if p.returncode or p.stdout.strip()!='200' or not raw.startswith(b'%PDF'):res['error']='source request rejected or invalid PDF, stop; no alternate'
        else:
            try:
                proc=subprocess.run(['pdftotext','-layout',str(path),'-'],capture_output=True,check=True,timeout=30)
                layout=proc.stdout.decode('utf-8')
                res['staged']=stage(parse_layout(layout,res['raw_source_sha256'],len(raw),res['retrieved_at']),out/'staged')
            except (StageError,ValueError,UnicodeError,subprocess.SubprocessError) as e:
                res['error']=str(e) if isinstance(e,StageError) else 'source parsing rejected'
                # Facts only: bounded table row lines (no prose, no unrelated pages).
                if 'layout' in locals():
                    tables=[]
                    for pi,pg in select_pages(layout):
                        # bounded factual table text only, header through last numeric row
                        ls=pg.splitlines(); start=next((i for i,l in enumerate(ls) if 'Manager categorisation' in l),None)
                        end=max((i for i,l in enumerate(ls) if PAIR.search(l)),default=-1)
                        if start is not None and 0<=end-start<=95:
                            tables.append({'source_page':pi,'lines':[(i+1,ls[i]) for i in range(max(0,start-3),end+1)],'portfolio_scope':'Growth' if 'Growth Portfolio' in pg else 'Income'})
                    if len(tables)<=4:(out/'factual_table_cells.json').write_bytes(encode({'source_record_id':RECORD,'raw_source_sha256':res['raw_source_sha256'],'tables':tables}))
    receipt.write_bytes(encode(res));return res

def recover_diagnostic(diag,out):
    from zipfile import ZipFile
    # Exact actual source acquisition artifact (no public request repeated).
    raw=diag.read_bytes()
    if sha256_bytes(raw)!='2833b53dcf7e923c6342e86b15949248e7ec15c7f10d2aa354db80fb0b34e35f':raise StageError('diagnostic ZIP hash failed')
    with ZipFile(diag) as z:
        if z.testzip() is not None or sorted(z.namelist())!=['factual_table_cells.json','receipt.json']:raise StageError('diagnostic archive layout or CRC failed')
        receipt=json.loads(z.read('receipt.json'));data=json.loads(z.read('factual_table_cells.json'))
    if receipt['http_status']!='200' or receipt['attempted_records']!=1 or receipt['staged'] is not None or receipt['source_record_id']!=RECORD or receipt['raw_source_sha256']!=data['raw_source_sha256'] or receipt['raw_source_sha256']!='9800a18fb921f95d8afd900752f517706bf3d5d1876a19962c86a93f92055838' or receipt['raw_source_bytes']!=1584103 or receipt['source_url']!=URL or data['source_record_id']!=RECORD:raise StageError('acquisition provenance mismatch')
    selected=[]
    for table in data['tables']:
        lines=table['lines']
        if [x[0] for x in lines]!=list(range(lines[0][0],lines[-1][0]+1)):raise StageError('noncontiguous source line evidence')
        selected.append((table['source_page'],'\n'.join(['']*(lines[0][0]-1)+[x[1] for x in lines])))
    # Original parser's select_pages independently required actual 31 May 2026 and exact table headers before diagnostic capture.
    # Scope and all row/subtotal numbers and names revalidated from the original factual cells.
    f=parse_selected(selected,receipt['raw_source_sha256'],receipt['raw_source_bytes'],receipt['retrieved_at'])
    result=stage(f,out/'staged')
    receipt.update(staged=result,original_acquisition_error=receipt.pop('error'),offline_diagnostic_zip_sha256=sha256_bytes(raw),
                   offline_recovery_performed=True,additional_source_requests=0,diagnostic_artifact_id=17752149032,original_workflow_run_id=51550792823)
    p=out/'receipt.json';p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists() and p.read_bytes()!=encode(receipt):raise StageError('offline recovery changed immutable receipt')
    p.write_bytes(encode(receipt));return receipt

def main():
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);p.add_argument('--recover-diagnostic',type=Path);a=p.parse_args();r=recover_diagnostic(a.recover_diagnostic,a.output) if a.recover_diagnostic else acquire(a.output);print(json.dumps(r,indent=2,sort_keys=True))
    if not r['staged']:raise SystemExit('No validated source observations; diagnostic retained')
if __name__=='__main__':main()
