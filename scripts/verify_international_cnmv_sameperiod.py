#!/usr/bin/env python3
"""Read-only retained-source QA, never a canonical import."""
import argparse, json, zipfile, re, hashlib, collections
from decimal import Decimal, InvalidOperation
from pathlib import Path

def cusip_valid(s):
    if not s or not re.fullmatch(r'[0-9A-Z*@#]{8}[0-9]',s) or s=='000000000': return False
    t=sum(sum(divmod((int(c) if c.isdigit() else ord(c)-55 if c.isalpha() else {'*':36,'@':37,'#':38}[c])*(2 if j%2 else 1),10)) for j,c in enumerate(s[:8]))
    return (10-t%10)%10==int(s[-1])
def isin_valid(s):
    if not s or not re.fullmatch(r'[A-Z]{2}[A-Z0-9]{9}[0-9]',s):return False
    digits=''.join(str(ord(c)-55) if c.isalpha() else c for c in s)
    return sum(sum(divmod(int(c)*(2 if i%2 else 1),10)) for i,c in enumerate(reversed(digits)))%10==0
def norm(s):return re.sub('[^A-Z0-9]','',(s or '').upper())
def clean_cnmv(s,ccy):
    # strip only explicit source generic instrument-category marker, and trailing exact currency marker
    s=(s or '').strip()
    s=re.sub(r'^(?:ACCIONES\s*\|\s*|AC\s*\.\s*)','',s,flags=re.I)
    if ccy and re.fullmatch('[A-Z]{3}',ccy):s=re.sub(r'\s*\('+ccy+r'\)\s*$','',s,flags=re.I)
    return norm(s)
def positive(x):
    try:return x is not None and Decimal(x)>0
    except (InvalidOperation,TypeError):return False
def digest_ids(xs):return hashlib.sha256(('\n'.join(sorted(xs))+'\n').encode()).hexdigest()
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('artifact_zip',type=Path)
    ap.add_argument('normalized_witness_directory',type=Path)
    ap.add_argument('output',type=Path)
    args=ap.parse_args()
    pins={'S000006865-2026-06-30.json': 'a56cc91ee8a7137c319e2ec7d7438382853ebac7', 'S000092001-2026-06-30.json': '86b16cca9174235bc96263247d89429f41c4e4fd', 'S000001268-2026-06-30.json': '805738aea6274441d725c58115d175c5e99f7b89', 'S000002595-2026-06-30.json': 'ea5ef835e900e40af9ee0ae201f550ad8a4ca25b', 'S000012492-2026-06-30.json': '6b42365922522304d617894460bce579760535b1', 'S000020954-2026-06-30.json': '7fc03061c0089c3facd678eea05b6a65c0da0611', 'S000059561-2026-06-30.json': '856039b285cb5860fcc7f369d97bc9b4d4882edd'}
    refs=[]
    for file,expected in pins.items():
        b=(args.normalized_witness_directory/file).read_bytes()
        actual=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
        if actual!=expected:raise ValueError('Witness Git blob mismatch: '+file)
        j=json.loads(b)
        refs.append(dict(file=file,sha=actual,portfolio_date=j['report_date'],filing_date=j['filing_date'],accession=j['accession'],form=j['form'],source=j['source'],series_id=j['series_id'],rows=[{'source_row':i+1,**{k:h.get(k) for k in ('cusip','isin','issuer','asset_category','balance_units','balance')}} for i,h in enumerate(j['holdings'])]))
    witnesses=collections.defaultdict(list); refstats=[]
    for f in refs:
        assert f['portfolio_date']=='2026-06-30' and f['form']=='NPORT-P'
        ct=0
        seen=collections.Counter(x['cusip'] for x in f['rows'] if x['cusip'])
        for row in f['rows']:
            c=row['cusip']
            # one per source CUSIP is conservative; no repeated/split position, derivative or blank quantity.
            if not cusip_valid(c) or seen[c]!=1 or row['asset_category']!='EC' or row['balance_units']!='NS' or not positive(row['balance']):continue
            n=norm(row['issuer'])
            if not n:continue
            witnesses[(c,n)].append([f['sha'],row['source_row']])
            ct+=1
        refstats.append({k:v for k,v in f.items() if k!='rows'}|{'normalized_total_rows':len(f['rows']),'unique_positive_EC_NS_cusip_rows':ct})
    names_by_cusip=collections.defaultdict(set)
    for c,n in witnesses:names_by_cusip[c].add(n)
    p=args.artifact_zip
    if hashlib.sha256(p.read_bytes()).hexdigest()!='58cb10aef36c8762b915209e07ce3641c4b6fb96e67976bd479204e1037657e6':
        raise ValueError('Retained CNMV artifact SHA mismatch')
    z=zipfile.ZipFile(p); assert z.testzip() is None
    pre=next(x.removesuffix('manifest.json') for x in z.namelist() if x.endswith('/manifest.json'))
    m=json.loads(z.read(pre+'manifest.json'))
    assert m['source_sha256']=='18ebb0f5e9d05f4adc5ee1064f6c242ba2b7e8d3079c67a1626c31ffd5d94070' and m['schema_version']=='international-ownership-stage-v1' and m['canonical_merge_performed'] is False
    for f,d in m['files'].items():
        with z.open(pre+f) as inp:
            h=hashlib.sha256(); length=0; n=0
            for chunk in iter(lambda:inp.read(1024*1024),b''):
                h.update(chunk);length+=len(chunk);n+=chunk.count(b'\n')
        assert h.hexdigest()==d['sha256'] and length==d['bytes'] and (d['rows'] is None or d['rows']==n)
    qu={json.loads(x)['position_id'] for x in z.open(pre+'quarantine.jsonl')}
    entities={x['entity_observation_id']:x for x in map(json.loads,z.open(pre+'entities.jsonl'))}
    stats=collections.Counter(); ids=[]; four=[]; by=collections.Counter(); names=collections.Counter(); positions=set(); pairs=set(); holderids=set(); cisids=set(); managerids=set(); witnesskeys=set(); priorityids=[]; priorityby=collections.Counter(); priorityholds=collections.Counter(); nav=collections.Counter(); four_den=collections.Counter()
    scope={'037833100':'AAPL','67066G104':'NVDA','49271V100':'KDP','78409V104':'SPGI'}
    for a in z.open(pre+'positions.jsonl'):
        r=json.loads(a); stats['all_rows']+=1
        if r['reported_asset_category']!='Renta Variable Cotizada':continue
        stats['listed_equity']+=1
        if r['position_id'] in qu:stats['source_quarantined_equity']+=1;continue
        stats['clean_listed_equity']+=1
        i=r['reported_isin']; c=(i or '')[2:11]; h=r['holder_observation_id']; own=entities[h]
        assert own['entity_type']=='reported_cis_portfolio_or_compartment' and own['portfolio_as_of_date']=='2026-06-30' and r['portfolio_as_of_date']=='2026-06-30'
        assert own['canonical_entity_id'] is None and own['ultimate_parent_id'] is None
        assert all(r.get(k) is None for k in ['shares','original_public_filing_date','latest_position_specific_amendment_date','trade_date','ultimate_parent_id'])
        assert r['market_value_currency']=='EUR'
        if not isin_valid(i) or not i.startswith(('US','CA')) or not cusip_valid(c):stats['other_or_invalid_NA_ISIN']+=1;continue
        stats['clean_valid_US_CA_ISIN']+=1
        if c in scope:four_den[scope[c]]+=1
        if not positive(r['market_value']):stats['nonpositive_value']+=1;continue
        n=clean_cnmv(r['reported_instrument_name'],r.get('native_currency'))
        if c not in names_by_cusip:stats['no_bounded_sameperiod_EC_NS_CUSIP']+=1;continue
        stats['CUSIP_only_same_period']+=1
        if (c,n) not in witnesses:stats['name_mismatch_same_period']+=1;continue
        # multiple witness aliases under same CUSIP are not treated as conflicting identity when
        # at least one exact name exists, but all witness names are preserved, no canonical adjudication
        stats['source_side_strict_sameperiod_candidate']+=1
        pid=r['position_id']; pair=(tuple(r['source_portfolio_key']),i); assert pid not in positions and pair not in pairs
        positions.add(pid); pairs.add(pair); ids.append(pid); holderids.add(h); cisids.add(own['reported_fund_local_id'])
        manager=own['reported_manager_observation_id']; nav[own.get('cash_reconciliation_status')]+=1
        if manager:
            assert manager in entities and entities[manager]['entity_type']=='reported_management_company'
            managerids.add(manager);stats['candidate_with_source_reported_manager']+=1
        else:stats['candidate_missing_source_manager']+=1
        if len(own.get('reported_share_classes_or_series',[]))>1:stats['candidate_multiclass_no_replication']+=1
        witnesskeys.add((c,n))
        if len(names_by_cusip[c])!=1:
            priorityholds['multiple_normalized_witness_names_same_cusip']+=1
        elif not manager:
            priorityholds['missing_source_manager']+=1
        elif own.get('cash_reconciliation_status')!='within_one_eur':
            priorityholds['NAV_residual_or_not_comparable']+=1
        else:
            priorityids.append(pid)
            if c in scope:priorityby[scope[c]]+=1
        if c in scope:
            by[scope[c]]+=1
            four.append({'position_id':pid,'source_member':r['source_member'],'source_row':r['source_row'],'source_portfolio_key':r['source_portfolio_key'],'reported_isin':i,'candidate_cusip':c,'candidate_ticker':scope[c],'priority_review':pid in priorityids,'witness_git_blob_row':sorted(witnesses[(c,n)]),'canonical_eligible':False})
    assert stats['all_rows']==137592 and stats['clean_listed_equity']==48149
    assert len(ids)==stats['source_side_strict_sameperiod_candidate']
    assert len(priorityids)+sum(priorityholds.values())==len(ids)
    result={'source':'CNMV Spain quarter-end June 2026','scope':'retained stage-v1 factual IDs and candidate security-class observations only; no new source positions, no canonical writes, not approved mapping','retained_artifact':{'artifact_id':17665750462,'run_id':51339081200,'zip_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'source_zip_sha256':m['source_sha256'],'manifest_sha256':hashlib.sha256(z.read(pre+'manifest.json')).hexdigest()},'exact_main': '70fe9e54492bdf81d14123213968ec697381d6ba','same_period_SEC_witnesses':refstats,'denominator_and_funnel':dict(stats),'screened_distinct_local_portfolios':len(holderids),'screened_distinct_local_cis':len(cisids),'screened_distinct_source_reported_managers_no_parent_rollup':len(managerids),'screened_distinct_cusip_name_pairs':len(witnesskeys),'candidate_NAV_reconciliation_status':dict(nav),'candidate_position_ids_sha256':digest_ids(ids),'priority_review_gate':{'unique_witness_name_source_manager_NAV_within_one_eur':len(priorityids),'held_from_priority_review':dict(priorityholds),'position_ids_sha256':digest_ids(priorityids),'four_issuer_priority_counts':dict(priorityby)},'four_scope_source_rows':dict(four_den),'four_scope_strict_sameperiod_candidate_rows':dict(by),'four_scope_pointer_count':len(four),'four_scope_pointer_digest':digest_ids([x['position_id'] for x in four]),'four_scope_pointers':sorted(four,key=lambda x:x['position_id']),'source_dates':{'portfolio_as_of_date':'2026-06-30','original_public_filing_date':None,'latest_position_specific_amendment_date':None,'trade_date':None,'retrieved_at':m['retrieved_at'],'public_observation_only':True},'license_gate':'Source: Comisión Nacional del Mercado de Valores (CNMV), https://www.cnmv.es/portal/utilidades/notalegal?lang=en ; information freely available from CNMV. Before any payable data provision and each use, notify free source and open separate source link; acceptance remains conditional. Pointers only, no raw redistribution.','next_action':'#75 review typed value-only source staging and dated class/holder/overlap authority; same-period acquired later NPORT normalized corroboration not first-publication or effective dates; SEC witness ISINs blank, compare embedded CUSIP+conservative name, no exact SEC ISIN match. Fund units/classes not replicated. Native instrument currency not converted to EUR/USD; holdings explicitly EUR market value; no shares or parent inferred.','canonical_eligible':0}
    args.output.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ['four_scope_pointers','same_period_SEC_witnesses']},indent=2,ensure_ascii=False))
if __name__=='__main__':main()
