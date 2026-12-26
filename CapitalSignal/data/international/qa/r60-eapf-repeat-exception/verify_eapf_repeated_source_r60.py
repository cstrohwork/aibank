#!/usr/bin/env python3
"""Verify retained June-2026 EAPF redacted stage; HOLD repeated source exposures.

Inputs are the exact previously retained artifact, not a newly acquired workbook.
Output contains only immutable digest/row pointers and aggregate QA facts.
Never substitutes source quantities for shares or assigns managers/beneficiaries.
"""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import zipfile

ZIP_SHA = 'a7d25f860fc33a3877a8ed9d56cbc0275c26db20382c0b066eb670f72443d7ea'
MANIFEST_SHA = '2d17d2788da217fe78e112725a4b0fcb8669657662cd16f0731ab7c5c383578e'
SOURCE_SHA = 'a77b7cc262589258439d31520a45264e0ffc8bd68dc4d80302145a9c76a5308c'
RAW_SHA = '17d8547179983d184eac83a40e26d3bf665775616c625ebf5531856eb9bd9224'
PORTFOLIO = '2026-06-30'
RETRIEVED = '2026-12-23T06:07:13+00:00'
REASON = 'repeated_identifier_across_or_within_group_hold'
UNKNOWN = ('original_public_filing_date','latest_position_specific_amendment_date',
           'effective_or_transaction_date','trade_date','native_currency','shares',
           'ownership_denominator_shares','reported_holding_pct','reported_share_class',
           'reported_manager_observation_id','ultimate_parent_id')

def sha(b):
    return hashlib.sha256(b).hexdigest()

def require(condition, message):
    if not condition:
        raise ValueError(message)

def unique(rows, key):
    d = {key(i): i for i in rows}
    require(len(d)==len(rows), 'non-unique row pointer')
    return d

def verify_stage(payload, manifest):
    require(manifest['canonical_merge_performed'] is False and manifest['source_sha256']==SOURCE_SHA,
            'unexpected stage scope')
    names = {'entities.jsonl','positions.jsonl','securities.jsonl','quarantine.jsonl','source_documents.jsonl','source.json'}
    require(set(manifest['files'])==set(payload)==names, 'incorrect payload set')
    for name, meta in manifest['files'].items():
        b=payload[name]
        require(sha(b)==meta['sha256'] and len(b)==meta['bytes'], f'payload digest/size: {name}')
        if meta['rows'] is not None:
            require(len(b.splitlines())==meta['rows'], f'payload row count: {name}')
    require(sha(payload['source.json'])==SOURCE_SHA, 'source digest mismatch')

def reconcile(payload):
    rows=lambda n: [json.loads(l) for l in payload[n].splitlines()]
    src=json.loads(payload['source.json'])
    descriptor=src['descriptor']
    require(descriptor['portfolio_as_of_date']==PORTFOLIO and descriptor['retrieved_at']==RETRIEVED and
            descriptor['sha256']==RAW_SHA and all(descriptor[k] is None for k in
            ('original_public_filing_date','latest_position_specific_amendment_date')), 'descriptor date or lineage mismatch')
    facts=unique(src['lookthrough_rows'],lambda x:x['row'])
    positions=unique(rows('positions.jsonl'),lambda x:x['source_row'])
    q=unique(rows('quarantine.jsonl'),lambda x:x['source_row'])
    securities=unique(rows('securities.jsonl'),lambda x:x['security_id'])
    entities=rows('entities.jsonl')
    docs=rows('source_documents.jsonl')
    require(len(docs)==len(entities)==1 and len(positions)==len(facts)==len(q)==len(securities)==4871, 'stage count mismatch')
    doc=docs[0]
    require(doc['source_sha256']==SOURCE_SHA and doc['original_workbook_sha256']==RAW_SHA
            and doc['portfolio_as_of_date']==PORTFOLIO and doc['retrieved_at']==RETRIEVED
            and doc['source_row_denominator']==4871
            and doc['reported_pool_name']=='LPPI'
            and doc['original_public_filing_date'] is None
            and doc['latest_position_specific_amendment_date'] is None
            and doc['source_payload_kind']=='redacted_factual_extract_not_original_xlsx'
            and doc['attribution']=='© Environment Agency copyright and/or database right 2022',
            'document scope, provenance, date or attribution mismatch')
    require(set(facts)==set(positions)==set(q), 'row pointer mismatch')
    require(entities[0]['canonical_entity_id'] is None, 'canonical holder inferred')
    links=defaultdict(list)
    fields={'source_group':'group','reported_isin':'reported_identifier',
            'reported_issuer_name':'reported_issuer_name','reported_security_name':'reported_security_name',
            'reported_country':'reported_country','reported_quantity':'quantity_raw',
            'market_value':'market_value_gbp_raw','source_weight_fraction_raw':'weight_fraction_raw'}
    decimal_representation_differences=0
    for row,p in positions.items():
        f=facts[row]
        # Empty source identifier may be stored as null. No other normalization.
        for stage,raw in fields.items():
            actual, expected=p[stage],f[raw]
            numeric_equivalence=(stage in ('reported_quantity','market_value') and actual is not None and expected is not None and Decimal(actual)==Decimal(expected))
            decimal_representation_differences += int(actual!=expected and numeric_equivalence)
            require(actual==expected or numeric_equivalence or (stage=='reported_isin' and actual is None and expected==''),
                    f'row {row}: source field mismatch {stage}')
        require(p['portfolio_as_of_date']==PORTFOLIO and p['source_vintage_available_from']==RETRIEVED
                and p['market_value_currency']=='GBP' and p['reported_pool_name']=='LPPI'
                and p['holder_observation_id']==entities[0]['entity_observation_id']
                and p['source_document_id']==doc['source_document_id']
                and all(p[k] is None for k in UNKNOWN)
                and p['aggregation_eligibility']=='withheld_lookthrough_class_and_cross_source_reconciliation',
                f'row {row}: economic/date/identity scope unsafe')
        s=securities[p['security_id']]
        require(s['canonical_security_id'] is None and s['reported_isin']==p['reported_isin'] and
                s['reported_share_class'] is None and s['source_document_id']==doc['source_document_id'],
                f'row {row}: security scope unsafe')
        require(q[row]['position_id']==p['position_id'] and q[row]['security_id']==p['security_id']
                and q[row]['source_document_id']==p['source_document_id']
                and q[row]['disposition']=='hold_from_canonical_linkage_and_aggregation',
                f'row {row}: missing canonical hold')
        if p['reported_isin']:
            links[p['reported_isin']].append(p)
    repeated={k:v for k,v in links.items() if len(v)>1}
    rows_repeated={p['source_row'] for v in repeated.values() for p in v}
    flagged={r for r,i in q.items() if REASON in i['reasons']}
    require(rows_repeated==flagged and len(repeated)==23 and len(flagged)==46,'repeat hold mismatch')
    pairs=[]
    def total(ps):
        return sum((Decimal(p['market_value']) for p in ps), Decimal(0))
    for k,ps in sorted(repeated.items(),key=lambda x:min(p['source_row'] for p in x[1])):
        require(len(ps)==2 and {p['source_group'] for p in ps}=={'Fixed income','Other'},
                'unexpected scope or repeat multiplicity')
        require(all(p['reported_isin_valid'] is True and Decimal(p['market_value'])>0 for p in ps),
                'invalid/nonpositive repeat')
        require(all(len({p[field] for p in ps})==1 for field in
                    ('reported_issuer_name','reported_security_name','reported_country','reported_isin')),
                'source labels disagree')
        require(all(len({p[field] for p in ps})==2 for field in
                    ('reported_quantity','market_value','source_weight_fraction_raw')),
                'non-distinct source exposures')
        pairs.append({'source_identifier_sha256':sha(k.encode()),
                      'row_pointers':[{'source_row':p['source_row'],'source_group':p['source_group'],
                                       'position_id':p['position_id'],'security_id':p['security_id']}
                                      for p in sorted(ps,key=lambda x:x['source_row'])],
                      'disposition':'hold_both_nonidentical_cross_source_bucket_exposures',
                      'manager_or_share_class_source_evidence':None,'dedup_or_sum_authorized':False})
    held=[p for v in repeated.values() for p in v]
    groups=Counter(p['source_group'] for p in positions.values())
    totals={t['group']:Decimal(t['market_value_gbp_raw']) for t in src['lookthrough_totals']}
    require(len(totals)==5 and groups=={'Equities':1281,'Fixed income':2735,'Other':846,'Private markets  (incl. property)':9},
            'source coverage scope mismatch')
    require(len(src['portfolio_summary_rows_nonadditive'])==30, 'nonadditive summary mismatch')
    smokes={}
    for sym,k in [('AAPL','US0378331005'),('NVDA','US67066G1040'),('KDP','US49271V1008')]:
        require(len(links[k])==1, f'{sym} source smoke missing or multiple')
        smokes[sym]={'source_row':links[k][0]['source_row'],'repeat_hold':False,'canonical_eligible':False}
    return {'source':'environment_agency_pension_fund','artifact_id':17716485677,'run_id':51459029496,
            'artifact_sha256':ZIP_SHA,'manifest_sha256':MANIFEST_SHA,'redacted_source_sha256':SOURCE_SHA,
            'original_workbook_sha256_prior_lineage_not_redownloaded':RAW_SHA,
            'source_document_id':doc['source_document_id'],'portfolio_as_of_date':PORTFOLIO,
            'observed_retrieval_timestamp':RETRIEVED,'initial_public_filing_date':None,
            'latest_position_specific_amendment_date':None,'trade_date':None,
            'native_currency':None,'reported_valuation_currency':'GBP','reported_scope':'LPPI mixed lookthrough',
            'license_scope':doc['license_status'],'attribution':doc['attribution'],'license_url':doc['license_url'],
            'source_rows':len(positions),'source_group_counts':dict(groups),
            'nonadditive_summary_rows':30,'reported_lookthrough_grand_total_gbp':str(totals[None]),
            'unique_nonempty_reported_identifier_strings':len(links),
            'empty_identifier_rows':sum(not p['reported_isin'] for p in positions.values()),
            'source_row_field_checks':len(positions)*len(fields),
            'exact_decimal_equivalent_not_literal_fields':decimal_representation_differences,
            'repeat_groups':len(repeated),'repeat_observations':len(flagged),
            'same_source_bucket_repeat_groups':0,'cross_bucket_fixed_income_other_groups':23,
            'duplicate_exact_quantity_value_weight_groups':0,'source_labels_consistent_groups':23,
            'all_repeated_ISIN_stage_valid_groups':23,
            'duplicate_drop_or_crossbucket_sum_supported':False,
            'canonical_admission_count':0,'new_source_requests':0,'new_acquired_rows':0,
            'smoke_source_pointers':smokes,
            'repeat_hold_pointers':pairs,
            'limitations':['Source group labels are allocation buckets, not verified managers or security classes.',
                            'No manager/subfund key on source lookthrough rows; summary holdings nonadditive.',
                            'Same reported ISIN/name/country does not establish same economic or legal exposure; quantities, values and fractions differ for every pair.',
                            'Retain both source rows, not a duplicate drop or canonical sum. No registrar, holder parent or beneficial ownership inference.',
                            'Redacted factual source reverified, original raw workbook digest prior lineage only; proprietary classifications not included.',
                            'Source denominator is one EAPF workbook, not the UK market. All rows remain held.']}

def audit(path):
    p=Path(path)
    require(sha(p.read_bytes())==ZIP_SHA,'immutable artifact pin mismatch')
    with zipfile.ZipFile(p) as z:
        require(z.testzip() is None and len(z.namelist())==len(set(z.namelist()))==10,'archive CRC or members')
        manifest_path=next(n for n in z.namelist() if n.endswith('/manifest.json'))
        b=z.read(manifest_path)
        require(sha(b)==MANIFEST_SHA,'immutable manifest pin mismatch')
        m=json.loads(b)
        folder=manifest_path.rsplit('/',1)[0]
        payload={name:z.read(folder+'/'+name) for name in m['files']}
        verify_stage(payload,m)
        return reconcile(payload)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('retained_artifact')
    p.add_argument('-o','--output',required=True)
    a=p.parse_args()
    Path(a.output).write_text(json.dumps(audit(a.retained_artifact),sort_keys=True,indent=2)+'\n')
if __name__=='__main__':
    main()
