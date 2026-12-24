#!/usr/bin/env python3
"""One bounded factual acquisition of an FCA NSM investment trust portfolio.
No source HTML is retained or redistributed. An annual complete disclosed
securities list is not a registrar, monthly report, share count, or firm rollup.
"""
import argparse, datetime as dt, json, re, subprocess, tempfile
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from international_ownership_stage import (StageError, VisibleTextParser,
    sha256_bytes, stable_id, finalized_bundle, iso_timestamp, parse_human_date)

SOURCE='fca_nsm_investment_trust'
FUND='Aberdeen Equity Income Trust plc'
RECORD='17d21697-6e97-42a2-80ab-cc4c5e6b9beb'
URL='https://data.fca.org.uk/artefacts/NSM/RNS/'+RECORD+'.html'
HOME='https://data.fca.org.uk/#/nsm/nationalstoragemechanism'
TERMS='https://data.fca.org.uk/artefacts/NSM_Terms_of_Use.pdf'
AUP='https://data.fca.org.uk/artefacts/NSM_General_AUP.pdf'
INDEPENDENT='https://www.aberdeeninvestments.com/docs?documentid=A-001736'
ASOF='2026-09-30'
MAX_BYTES=8*1024*1024
EXPECTED_TOTAL=395158
SUBTOTALS={'top ten investments':(10,112346),'top sixty investments':(60,366234),
           'total equity investments':(67,379691),
           'total preference shares and fixed interest investments':(6,15467),
           'total investments':(73,395158)}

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
    return Decimal(s) if re.fullmatch(r'\d+(?:\.\d+)?',s) else None
def cellmatch(c):return re.sub(r'\s+',' ',c[0]).strip().casefold() if c else ''
def shape(c):
    if len(c)!=5:return None
    v,w=value(c[2]),pct(c[3])
    if v is None or w is None or not 0<=w<=100:return None
    return v,w

def parse(raw,retrieved):
    html=raw.decode('utf-8','replace')
    if not html or len(raw)>MAX_BYTES:raise StageError('source budget exceeded')
    parser=TableRows();parser.feed(html)
    t=parser.rows
    starts=[i for i,(_,_,r) in enumerate(t) if cellmatch(r)=='hsbc' and shape(r) and shape(r)[0]==19058]
    ends=[i for i,(_,_,r) in enumerate(t) if cellmatch(r)=='total investments' and shape(r) and shape(r)[0]==EXPECTED_TOTAL]
    if len(starts)!=1 or len(ends)!=1 or not 0<starts[0]<ends[0]:raise StageError('portfolio boundaries rejected')
    start,end=starts[0],ends[0]
    hdr=' '.join(' '.join(r) for _,_,r in t[max(0,start-6):start]).casefold()
    if not ('30 september 2026' in hdr and '30 september 2025' in hdr and 'valuation' in hdr and re.search(r'£\s*[’\'‘]?\s*000',hdr)):
        raise StageError('valuation date/unit headers rejected')
    vis=VisibleTextParser();vis.feed(html)
    if not any(FUND.casefold() in x.casefold() for x in vis.values[:60]):raise StageError('issuer header rejected')
    if not any('investment portfolio' in x.casefold() for x in vis.values):raise StageError('portfolio heading rejected')
    header=vis.values[:60]; pubs=[x for x in header if re.fullmatch(r'10 December 2026',x,re.I)]
    rns=[x for x in header if re.fullmatch(r'RNS Number\s*:\s*6365G',x,re.I)]
    pub='2026-12-10' if len(pubs)==1 and len(rns)==1 else None
    rows=[];totals=[];section='equity';seen=set()
    for ti,ri,r in t[start:end+1]:
        label=cellmatch(r); parsed=shape(r)
        if not label:continue
        if re.match(r'^preference shares and fixed interest investments(?:\s*[aA])?:
            section='preference_or_fixed_interest';continue
        if label.startswith('top ') or label.startswith('total '):
            if not parsed:raise StageError('subtotal shape rejected')
            totals.append({'label':label,'value_gbp_thousands':parsed[0],'portfolio_weight_pct':str(parsed[1]),'position_count_at_row':len(rows),'table':ti,'row':ri})
            continue
        if not parsed:
            if label=='company' or label.startswith('valuation as at'):continue
            raise StageError('unexpected row in portfolio scope')
        if not r[0].strip() or parsed[0]<=0:raise StageError('invalid holding amount')
        if len(r[0])>150 or len(r[1])>160:raise StageError('holding label budget')
        key=(r[0].casefold(),section)
        if key in seen:raise StageError('duplicate named instrument observation')
        seen.add(key)
        rows.append({'reported_security_name':r[0],'reported_sector':r[1] or None,'reported_instrument_group':section,
                     'reported_value_gbp_thousands':parsed[0],'reported_pct_portfolio':str(parsed[1]),
                     'source_table':ti,'source_row':ri})
    facts={'source_record_id':RECORD,'source_url':URL,'portfolio_as_of_date':ASOF,
           'source_document_publication_date':pub,'rns_number':'6365G' if len(rns)==1 else None,
           'original_public_filing_date':None,'latest_position_specific_amendment_date':None,
           'raw_source_sha256':sha256_bytes(raw),'raw_source_bytes':len(raw),'retrieved_at':retrieved,
           'positions':rows,'subtotals':totals}
    verify(facts)
    return facts

def verify(f):
    if f['source_record_id']!=RECORD or f['source_url']!=URL or f['portfolio_as_of_date']!=ASOF:raise StageError('source/date mismatch')
    rows=f['positions']; totals=f['subtotals']
    e=[r for r in rows if r['reported_instrument_group']=='equity']; p=[r for r in rows if r['reported_instrument_group']=='preference_or_fixed_interest']
    if len(rows)!=73 or len(e)!=67 or len(p)!=6 or len({(r['source_table'],r['source_row']) for r in rows})!=73:
        raise StageError('disclosed position cardinality mismatch')
    if len({(r['reported_security_name'].casefold(),r['reported_instrument_group']) for r in rows})!=73:raise StageError('duplicate named instrument observation')
    expect={'top ten investments':(10,112346,'28.4'),'top sixty investments':(60,366234,'92.7'),
            'total equity investments':(67,379691,'96.1'),
            'total preference shares and fixed interest investments':(6,15467,'3.9'),
            'total investments':(73,395158,'100.0')}
    for lab,(count,amount,weight) in expect.items():
        matches=[t for t in totals if t['label']==lab]
        if not matches or any(t['value_gbp_thousands']!=amount or Decimal(t['portfolio_weight_pct'])!=Decimal(weight) for t in matches):
            raise StageError('independent official report subtotal mismatch')
        selected=rows[:count] if lab.startswith('top ') else e if lab=='total equity investments' else p if lab.startswith('total preference') else rows
        if len(selected)!=count or sum(r['reported_value_gbp_thousands'] for r in selected)!=amount:
            raise StageError('holding sums do not reconcile to disclosed totals')
        if lab=='total investments' and any(t['position_count_at_row']!=73 for t in matches):raise StageError('bad end boundary')
        if lab.startswith('top ') and any(t['position_count_at_row']!=count for t in matches):raise StageError('bad subtotal boundary')
    for label,v in [('HSBC',19058),('Standard Chartered 8.25%',3156),('Standard Chartered 7.375%',259),('R.E.A Holdings 9%',834)]:
        m=[r for r in rows if r['reported_security_name']==label]
        if len(m)!=1 or m[0]['reported_value_gbp_thousands']!=v:raise StageError('independent endpoint sample mismatch')
    if f['original_public_filing_date'] is not None or f['latest_position_specific_amendment_date'] is not None:raise StageError('unverified lineage')
    if f['source_document_publication_date'] not in (None,'2026-12-10'):raise StageError('unverified publication')
    for r in rows:
        if not isinstance(r['reported_value_gbp_thousands'],int) or r['reported_value_gbp_thousands']<=0 or not 0<=Decimal(r['reported_pct_portfolio'])<=100:raise StageError('invalid row')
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
             independent_total_crosscheck_source=INDEPENDENT,frequency='annual_financial_report',coverage_type=cov,
             coverage_denominator={'disclosed_investment_rows':73,'equity_rows':67,'preference_or_fixed_interest_rows':6,
                                   'total_disclosed_investments_value_gbp_thousands':EXPECTED_TOTAL,'portfolio_weight_pct':'100.0','target_market_denominator':None},
             reported_valuation_currency='GBP',reported_valuation_unit='thousands',native_currency=None,portfolio_as_of_date=ASOF,
             source_document_publication_date=f['source_document_publication_date'],original_public_filing_date=None,
             latest_position_specific_amendment_date=None,source_vintage_available_from=f['retrieved_at'],retrieved_at=retr,
             coverage_limitations=['complete disclosed investment valuation table, not all NAV assets or consolidated portfolio','no position-level shares or native denomination/ISIN','not registrar or beneficial ownership below reported asset owner','not UK market census','no prior vintage or manager/parent rollup inferred'])
    entities=[dict(entity_observation_id=holder,reported_name=FUND,entity_type='reported_investment_trust_fund',canonical_entity_id=None,ultimate_parent_id=None,source_document_id=sid)]
    positions=[];secs=[];q=[]
    for r in f['positions']:
        sec=stable_id('reported-security',SOURCE,r['reported_security_name'],r['reported_instrument_group'])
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
           reasons=['no_reported_security_identity','no_reported_shares','unreconciled_fund_firm_and_class_overlap'],disposition='withhold_from_canonical_aggregation'))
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
                # Minimal structured diagnostics only. Preserve the identified portfolio rows as factual
                # cells (no prose/contacts) for offline inspection if the strict adapter cannot stage.
                h=TableRows();h.feed(raw.decode('utf-8','replace'))
                candidates=[i for i,(_,_,r) in enumerate(h.rows) if r and cellmatch(r)=='hsbc']
                ends=[i for i,(_,_,r) in enumerate(h.rows) if r and cellmatch(r)=='total investments']
                res['diagnostic']={'table_rows':len(h.rows),'hsbc_candidate_count':len(candidates),'total_candidate_count':len(ends)}
                if len(candidates)==1:
                    matched=[i for i in ends if candidates[0]<i<=candidates[0]+110]
                    if len(matched)==1:
                        sample=h.rows[max(0,candidates[0]-6):matched[0]+1]
                        if all(len(r)<=12 and all(len(c)<=180 for c in r) for _,_,r in sample):
                            (out/'portfolio_factual_cells.json').write_bytes(encode({'source_record_id':RECORD,'raw_source_sha256':res['raw_source_sha256'],'rows':sample}))
    receipt.write_bytes(encode(res));return res
def main():
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=acquire(a.output);print(json.dumps(r,indent=2,sort_keys=True))
    if not r['staged']:raise SystemExit('No validated source observations; diagnostic retained')
if __name__=='__main__':main()
,label,re.I):
            section='preference_or_fixed_interest';continue
        if label.startswith('top ') or label.startswith('total '):
            if not parsed:raise StageError('subtotal shape rejected')
            totals.append({'label':label,'value_gbp_thousands':parsed[0],'portfolio_weight_pct':str(parsed[1]),'position_count_at_row':len(rows),'table':ti,'row':ri})
            continue
        if not parsed:
            if label=='company' or label.startswith('valuation as at'):continue
            raise StageError('unexpected row in portfolio scope')
        if not r[0].strip() or parsed[0]<=0:raise StageError('invalid holding amount')
        if len(r[0])>150 or len(r[1])>160:raise StageError('holding label budget')
        key=(r[0].casefold(),section)
        if key in seen:raise StageError('duplicate named instrument observation')
        seen.add(key)
        rows.append({'reported_security_name':r[0],'reported_sector':r[1] or None,'reported_instrument_group':section,
                     'reported_value_gbp_thousands':parsed[0],'reported_pct_portfolio':str(parsed[1]),
                     'source_table':ti,'source_row':ri})
    facts={'source_record_id':RECORD,'source_url':URL,'portfolio_as_of_date':ASOF,
           'source_document_publication_date':pub,'rns_number':'6365G' if len(rns)==1 else None,
           'original_public_filing_date':None,'latest_position_specific_amendment_date':None,
           'raw_source_sha256':sha256_bytes(raw),'raw_source_bytes':len(raw),'retrieved_at':retrieved,
           'positions':rows,'subtotals':totals}
    verify(facts)
    return facts

def verify(f):
    if f['source_record_id']!=RECORD or f['source_url']!=URL or f['portfolio_as_of_date']!=ASOF:raise StageError('source/date mismatch')
    rows=f['positions']; totals=f['subtotals']
    e=[r for r in rows if r['reported_instrument_group']=='equity']; p=[r for r in rows if r['reported_instrument_group']=='preference_or_fixed_interest']
    if len(rows)!=73 or len(e)!=67 or len(p)!=6 or len({(r['source_table'],r['source_row']) for r in rows})!=73:
        raise StageError('disclosed position cardinality mismatch')
    if len({(r['reported_security_name'].casefold(),r['reported_instrument_group']) for r in rows})!=73:raise StageError('duplicate named instrument observation')
    expect={'top ten investments':(10,112346,'28.4'),'top sixty investments':(60,366234,'92.7'),
            'total equity investments':(67,379691,'96.1'),
            'total preference shares and fixed interest investments':(6,15467,'3.9'),
            'total investments':(73,395158,'100.0')}
    for lab,(count,amount,weight) in expect.items():
        matches=[t for t in totals if t['label']==lab]
        if not matches or any(t['value_gbp_thousands']!=amount or Decimal(t['portfolio_weight_pct'])!=Decimal(weight) for t in matches):
            raise StageError('independent official report subtotal mismatch')
        selected=rows[:count] if lab.startswith('top ') else e if lab=='total equity investments' else p if lab.startswith('total preference') else rows
        if len(selected)!=count or sum(r['reported_value_gbp_thousands'] for r in selected)!=amount:
            raise StageError('holding sums do not reconcile to disclosed totals')
        if lab=='total investments' and any(t['position_count_at_row']!=73 for t in matches):raise StageError('bad end boundary')
        if lab.startswith('top ') and any(t['position_count_at_row']!=count for t in matches):raise StageError('bad subtotal boundary')
    for label,v in [('HSBC',19058),('Standard Chartered 8.25%',3156),('Standard Chartered 7.375%',259),('R.E.A Holdings 9%',834)]:
        m=[r for r in rows if r['reported_security_name']==label]
        if len(m)!=1 or m[0]['reported_value_gbp_thousands']!=v:raise StageError('independent endpoint sample mismatch')
    if f['original_public_filing_date'] is not None or f['latest_position_specific_amendment_date'] is not None:raise StageError('unverified lineage')
    if f['source_document_publication_date'] not in (None,'2026-12-10'):raise StageError('unverified publication')
    for r in rows:
        if not isinstance(r['reported_value_gbp_thousands'],int) or r['reported_value_gbp_thousands']<=0 or not 0<=Decimal(r['reported_pct_portfolio'])<=100:raise StageError('invalid row')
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
             independent_total_crosscheck_source=INDEPENDENT,frequency='annual_financial_report',coverage_type=cov,
             coverage_denominator={'disclosed_investment_rows':73,'equity_rows':67,'preference_or_fixed_interest_rows':6,
                                   'total_disclosed_investments_value_gbp_thousands':EXPECTED_TOTAL,'portfolio_weight_pct':'100.0','target_market_denominator':None},
             reported_valuation_currency='GBP',reported_valuation_unit='thousands',native_currency=None,portfolio_as_of_date=ASOF,
             source_document_publication_date=f['source_document_publication_date'],original_public_filing_date=None,
             latest_position_specific_amendment_date=None,source_vintage_available_from=f['retrieved_at'],retrieved_at=retr,
             coverage_limitations=['complete disclosed investment valuation table, not all NAV assets or consolidated portfolio','no position-level shares or native denomination/ISIN','not registrar or beneficial ownership below reported asset owner','not UK market census','no prior vintage or manager/parent rollup inferred'])
    entities=[dict(entity_observation_id=holder,reported_name=FUND,entity_type='reported_investment_trust_fund',canonical_entity_id=None,ultimate_parent_id=None,source_document_id=sid)]
    positions=[];secs=[];q=[]
    for r in f['positions']:
        sec=stable_id('reported-security',SOURCE,r['reported_security_name'],r['reported_instrument_group'])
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
           reasons=['no_reported_security_identity','no_reported_shares','unreconciled_fund_firm_and_class_overlap'],disposition='withhold_from_canonical_aggregation'))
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
                # Minimal structured diagnostics only. Preserve the identified portfolio rows as factual
                # cells (no prose/contacts) for offline inspection if the strict adapter cannot stage.
                h=TableRows();h.feed(raw.decode('utf-8','replace'))
                candidates=[i for i,(_,_,r) in enumerate(h.rows) if r and cellmatch(r)=='hsbc']
                ends=[i for i,(_,_,r) in enumerate(h.rows) if r and cellmatch(r)=='total investments']
                res['diagnostic']={'table_rows':len(h.rows),'hsbc_candidate_count':len(candidates),'total_candidate_count':len(ends)}
                if len(candidates)==1:
                    matched=[i for i in ends if candidates[0]<i<=candidates[0]+110]
                    if len(matched)==1:
                        sample=h.rows[max(0,candidates[0]-6):matched[0]+1]
                        if all(len(r)<=12 and all(len(c)<=180 for c in r) for _,_,r in sample):
                            (out/'portfolio_factual_cells.json').write_bytes(encode({'source_record_id':RECORD,'raw_source_sha256':res['raw_source_sha256'],'rows':sample}))
    receipt.write_bytes(encode(res));return res
def main():
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=acquire(a.output);print(json.dumps(r,indent=2,sort_keys=True))
    if not r['staged']:raise SystemExit('No validated source observations; diagnostic retained')
if __name__=='__main__':main()
