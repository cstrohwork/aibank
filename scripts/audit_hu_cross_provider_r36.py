#!/usr/bin/env python3
"""Zero-source-GET audit of two manager families' retained source stages.
An exact security identifier can reveal overlapping exposure candidates, not identical economic
positions, look-through, beneficial ownership, a trade, or permission to add different dates.
"""
import argparse, collections, hashlib, json, re, zipfile
from pathlib import Path

def sha(b):return hashlib.sha256(b).hexdigest()
def valid_isin(s):
    if not isinstance(s,str) or not re.fullmatch('[A-Z]{2}[A-Z0-9]{9}[0-9]',s):return False
    n=''.join(str(ord(c)-55) if c.isalpha() else c for c in s)
    return sum(sum(map(int,str(int(x)*(1+i%2)))) for i,x in enumerate(n[::-1]))%10==0
def read_jsonl(b):return [json.loads(l) for l in b.splitlines()]
def build(pins,folder):
    rows=[];class_refs={};docids=set();rawids=set();posids=set();manifest_count=0;payload_count=0;holds=0
    date_counts=collections.Counter();route_counts=collections.Counter();invalid=collections.Counter()
    for rec in pins['archives']:
        a=folder/(str(rec['artifact_id'])+'.zip');b=a.read_bytes()
        assert len(b)==rec['bytes'] and sha(b)==rec['sha256'],rec
        archive_rows=0
        with zipfile.ZipFile(a) as z:
            assert z.testzip() is None
            assert len(z.namelist())==len(set(z.namelist())) and not any(x.endswith(('.pdf','.html')) for x in z.namelist())
            for path in sorted(x for x in z.namelist() if x.endswith('/manifest.json')):
                prefix=path.rsplit('/',1)[0]+'/'
                m=json.loads(z.read(path));manifest_count+=1
                for n,v in m['files'].items():
                    raw=z.read(prefix+n);assert len(raw)==v['bytes'] and sha(raw)==v['sha256']
                    if v.get('rows') is not None:assert len(raw.splitlines())==v['rows']
                    payload_count+=1
                source=json.loads(z.read(prefix+'source.json'))
                documents=read_jsonl(z.read(prefix+'source_documents.jsonl'))
                assert len(documents)==1
                d=documents[0]; docid=d['source_document_id']; assert docid not in docids;docids.add(docid)
                assert d['raw_source_sha256'] not in rawids;rawids.add(d['raw_source_sha256'])
                positions=read_jsonl(z.read(prefix+'positions.jsonl'));q=read_jsonl(z.read(prefix+'quarantine.jsonl'));holds+=len(q)
                assert len(positions)==m['counts']['positions'] and len(q)==m['counts']['quarantined']
                held={h.get('position_id') for h in q}
                provider='Amundi' if 'amundi' in rec['route'] else 'Raiffeisen'
                for p in positions:
                    assert p['source_document_id']==docid and p['position_id'] in held and p['position_id'] not in posids
                    posids.add(p['position_id']); assert p['aggregation_eligibility'].startswith('withheld')
                    for key in ('shares','market_value','ownership_percentage','trade_date','latest_position_specific_amendment_date','ultimate_parent_id'):
                        assert p.get(key) is None,(key,p)
                    date=p.get('portfolio_as_of_date');isin=p.get('reported_isin');route_counts[rec['route']]+=1;date_counts[(provider,date or 'undated')]+=1
                    if not valid_isin(isin):invalid[provider]+=1
                    rows.append({'provider':provider,'source_route':rec['route'],'source_record_id':p['source_record_id'],
                       'source_document_id':docid,'position_id':p['position_id'],'reported_fund_name':p['reported_fund_name'],
                       'reported_security_name':p['reported_security_name'],'reported_isin':isin,'actual_portfolio_as_of_date':date,
                       'reported_date_basis':p.get('reported_date_basis'),'source_report_period_end':p.get('source_report_period_end'),
                       'native_currency':p.get('native_currency'),'valuation_currency':p.get('valuation_currency'),
                       'reported_value_amount':p.get('reported_value_amount'),'amount_kind':'source_reported_value_not_market_value',
                       'source_vintage_available_from':p.get('source_vintage_available_from'),'identity_witness_valid_checksum':valid_isin(isin)})
                archive_rows+=len(positions)
                for c in source.get('reported_unit_share_classes',[]):
                    isin=c.get('reported_isin')
                    if valid_isin(isin):
                        class_refs.setdefault(isin,[]).append({'provider':provider,'reported_fund_name':source['reported_fund_name'],
                            'reported_series':c.get('reported_series'),'reported_active':c.get('active'),
                            'source_document_id':docid,'source_record_id':d['source_record_id'],
                            'report_publication_date':d['source_document_publication_date'],'source_url':d['source_url'],
                            'witness_kind':'source_report_explicit_share_class_isin'})
        assert archive_rows==rec['position_observations'],rec
    for isin,c in pins['raiffeisen_external_class_witnesses']['witnesses'].items():
        assert valid_isin(isin)
        class_refs.setdefault(isin,[]).append({'provider':'Raiffeisen','reported_fund_name':c['fund'],
          'reported_series':c['series'],'reported_fund_registry_id':c['registry'],'source_evidence':c['source_evidence'],
          'witness_kind':'prior_official_exact_class_id_independent_evidence_no_effective_period_inference'})
    # Identity candidates across adjacent dates; keep the actual dates as explicit separate key.
    groups=[]
    for ad,rd in [('2025-12-31','2026-01-05'),('2026-06-30','2026-07-01')]:
        a=collections.defaultdict(list);r=collections.defaultdict(list)
        for p in rows:
            if not p['identity_witness_valid_checksum']:continue
            if p['provider']=='Amundi' and p['actual_portfolio_as_of_date']==ad:a[p['reported_isin']].append(p)
            if p['provider']=='Raiffeisen' and p['actual_portfolio_as_of_date']==rd:r[p['reported_isin']].append(p)
        for i in sorted(set(a)&set(r)):
            groups.append({'reported_isin':i,'amundi_actual_date':ad,'raiffeisen_actual_date':rd,
              'amundi_observations':sorted(a[i],key=lambda x:x['position_id']),
              'raiffeisen_observations':sorted(r[i],key=lambda x:x['position_id']),
              'overlap_state':'identifier_only_adjacent_actual_dates_not_same_position_or_additive'})
    units=[]
    for p in rows:
        for w in class_refs.get(p['reported_isin'],[]):
            if p['reported_fund_name']==w['reported_fund_name']:relation='literal_self_class_candidate_not_verified'
            elif p['provider']==w['provider']:relation='same_provider_other_literal_fund_class_candidate'
            else:relation='different_provider_reported_class_candidate'
            units.append({'holding':p,'class_witness':w,'relationship':relation,'effective_identity_confirmed':False})
    # Exclude undated from paired overlap, and never treat similar source-period labels as an equal actual date.
    adates={p['actual_portfolio_as_of_date'] for p in rows if p['provider']=='Amundi' and p['actual_portfolio_as_of_date']}
    rdates={p['actual_portfolio_as_of_date'] for p in rows if p['provider']=='Raiffeisen' and p['actual_portfolio_as_of_date']}
    return {'schema_version':1,'source_only':True,'canonical_eligible':0,'canonical_merge_performed':False,'source_requests':0,
      'source_inventory_commit':pins['source_inventory_commit'],'archives':pins['archives'],
      'source_documents':len(docids),'raw_source_digest_count':len(rawids),'manifest_count':manifest_count,'payload_checks':payload_count,
      'source_positions':len(rows),'unique_held_position_ids':len(posids),'quarantine_entries':holds,
      'route_position_counts':dict(sorted(route_counts.items())),'actual_date_counts':{p+':'+d:n for (p,d),n in sorted(date_counts.items())},
      'actual_dates_shared_by_both_providers':sorted(adates&rdates),'invalid_reported_isins_by_provider':dict(invalid),
      'adjacent_date_cross_provider_isin_groups':len(groups),
      'adjacent_date_candidate_position_ids':len({p['position_id'] for g in groups for p in g['amundi_observations']+g['raiffeisen_observations']}),
      'group_counts_by_actual_date_pair':dict(collections.Counter(g['amundi_actual_date']+' / '+g['raiffeisen_actual_date'] for g in groups)),
      'distinct_source_class_isins':len(class_refs),'class_witness_count':sum(map(len,class_refs.values())),
      'class_candidate_row_witness_pairs':len(units),'class_candidate_unique_positions':len({u['holding']['position_id'] for u in units}),
      'class_candidate_relationship_counts':dict(collections.Counter(u['relationship'] for u in units)),
      'class_candidate_relationship_position_counts':{rel:len({u['holding']['position_id'] for u in units if u['relationship']==rel}) for rel in sorted({u['relationship'] for u in units})},
      'external_class_witness_receipt':{k:v for k,v in pins['raiffeisen_external_class_witnesses'].items() if k!='witnesses'},
      'class_candidates':sorted(units,key=lambda x:(x['holding']['position_id'],x['class_witness']['reported_fund_name'],x['class_witness']['reported_series'])),
      'adjacent_date_candidate_groups':groups,
      'limitations':['All rows source-only, already held, no new holdings. Amundi 927 value cells, Raiffeisen 731 nominal/value rows, distinct actual portfolio days; no common date.',
        'Document-level source classes and prior separate official class witnesses are not verified effective-date mappings. Classes are not portfolios; no unit-to-fund lookthrough, no firm or manager rollup.',
        'Every reported amount remains at original grain/currency; no summing across provider, date or exposure types. No inferred trades, share counts, benefit or market coverage.',
        'Two earlier Raiffeisen January raster tables not present in preserved transformed artifacts; no refetch and no source rows recovered.']}

def main():
    p=argparse.ArgumentParser();p.add_argument('pins',type=Path);p.add_argument('archives',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    doc=build(json.loads(a.pins.read_text()),a.archives);a.output.write_text(json.dumps(doc,sort_keys=True,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in doc.items() if k not in ('archives','class_candidates','adjacent_date_candidate_groups')},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
