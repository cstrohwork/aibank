"""Independent, offline R58 verification of retained FCA TR-1 stage artifacts.
Usage: python verify_r58_fca.py pins.json ARTIFACT_DIR > receipt.json
No network or canonical writes; fail closed on manifest and scope mismatch.
"""
import collections
import datetime
import hashlib
import json
import pathlib
import sys
import zipfile
from decimal import Decimal

def sha(data):
    return hashlib.sha256(data).hexdigest()

def rows(data):
    return [json.loads(line) for line in data.splitlines() if line]

def verify(pins, root):
    counts = collections.Counter()
    seen, failed, positions = set(), set(), set()
    cohorts = collections.defaultdict(list)
    days = collections.defaultdict(list)
    distinct_security = set()
    distinct_holder = set()
    index = []
    failure_ids = []
    keys = ['attached_voting_pct','attached_voting_rights','direct_voting_pct',
            'direct_voting_rights','indirect_voting_pct','indirect_voting_rights',
            'instrument_b1_pct','instrument_b1_rights','instrument_b2_pct','instrument_b2_rights',
            'section7_attached_pct','section7_instrument_pct','total_voting_pct','total_voting_rights',
            'rights_component_minus_total','instrument_pct_component_minus_section7',
            'section7_attached_plus_instrument_minus_total_pct']
    forbidden = ['original_public_filing_date','latest_position_specific_amendment_date',
                 'portfolio_as_of_date','trade_date','shares','market_value','native_currency',
                 'ownership_denominator_shares','ultimate_parent_id','reported_share_class']
    for pin in sorted(pins, key=lambda p:p['artifact_id']):
        blob = (root / (str(pin['artifact_id']) + '.zip')).read_bytes()
        assert sha(blob) == pin['artifact_sha256']
        counts['artifact_zip_pins_verified'] += 1
        with zipfile.ZipFile(root / (str(pin['artifact_id']) + '.zip')) as z:
            assert z.testzip() is None and len(z.namelist()) == len(set(z.namelist()))
            r = json.loads(z.read('receipt.json'))
            assert r['canonical_merge_performed'] is False and not r['canonical_eligible_rows']
            assert r['raw_payload_redistributed'] is False and r['market_denominator'] is None
            assert r['selected_records'] == pin['selected_documents']
            assert r['source_position_rows'] == pin['source_position_rows'] == len(r['staged'])
            counts['selected_records'] += r['selected_records']
            assert len(r['staged']) + len(r['failed']) == r['attempted_records'] == r['selected_records']
            for f in r['failed']:
                rid=f['record_id']
                assert rid not in failed and rid not in seen
                failed.add(rid)
                failure_ids.append({'record_id':rid,'artifact_id':pin['artifact_id'],
                                    'raw_source_sha256':f['source_sha256'],'http_status':f['http_status']})
            checked_manifest_paths = set()
            for st in r['staged']:
                rid = st['record_id']
                assert rid not in seen and rid not in failed
                seen.add(rid)
                path = 'staged/' + st['manifest_path']
                checked_manifest_paths.add(path)
                mraw = z.read(path)
                assert sha(mraw) == st['manifest_sha256']
                m = json.loads(mraw)
                assert m['canonical_merge_performed'] is False and m['handoff_owner'] == 'issue-75-centralized-ownership'
                counts['manifest_pins_verified'] += 1
                assert set(m['files']) == {'source.json','source_documents.jsonl','entities.jsonl',
                                          'securities.jsonl','positions.jsonl','quarantine.jsonl'}
                parts={}
                for name,meta in m['files'].items():
                    data=z.read(path.rsplit('/',1)[0] + '/' + name)
                    assert len(data)==meta['bytes'] and sha(data)==meta['sha256']
                    parts[name]=json.loads(data) if name=='source.json' else rows(data)
                    if name!='source.json':
                        assert len(parts[name])==meta['rows']==1
                    counts['manifest_payload_hashes_verified'] += 1
                src=parts['source.json']
                d,e,s,p,q=(parts[name][0] for name in ('source_documents.jsonl','entities.jsonl',
                              'securities.jsonl','positions.jsonl','quarantine.jsonl'))
                assert m['source_sha256']==st['source_payload_sha256']==m['files']['source.json']['sha256']==d['source_sha256']
                assert src['record_id']==d['source_record_id']==rid
                assert src['source_html_sha256']==d['raw_source_sha256']==st['raw_source_sha256']
                assert d['source_payload_kind']=='redacted_source_factual_extract'
                assert d['raw_source_sha256']!=d['source_sha256']
                counts['raw_html_hash_pointers_verified_not_raw_bytes']+=1
                assert all(x['source_document_id']==d['source_document_id'] for x in (e,s,p,q))
                assert p['holder_observation_id']==e['entity_observation_id']
                assert p['security_id']==s['security_id']==q['security_id']
                assert p['position_id']==q['position_id'] and p['position_id'] not in positions
                positions.add(p['position_id'])
                assert e['canonical_entity_id'] is None and s['canonical_security_id'] is None
                assert p['coverage_type']=='threshold_disclosure_not_full_portfolio'
                assert p['frequency']=='event_driven_threshold_disclosure'
                assert p['effective_date_basis']=='reported_threshold_crossing_not_trade'
                assert p['aggregation_eligibility'].startswith('withheld_75_')
                assert q['disposition']=='withhold_from_canonical_aggregation'
                assert all(p[k] is None for k in forbidden)
                assert p['parent_rollup_status']=='unknown_not_inferred'
                assert p['reported_holder_name']==e['reported_name']==src['reported_notifier_name']
                assert p['reported_isin']==s['reported_isin']==src['reported_isin']
                assert p['reported_issuer_name']==s['reported_issuer_name']==src['reported_issuer_name']
                assert p['security_id']=='isin:'+p['reported_isin']
                # Exact retained fact comparisons: no claim independent raw source reextraction.
                for k in keys+['threshold_crossing_date','issuer_notified_date','source_document_publication_date']:
                    assert p[k]==src[k],(rid,k,p[k],src[k])
                    if k.endswith('_date'): assert p[k]==d[k]
                assert p['effective_or_transaction_date']==p['threshold_crossing_date']
                event,notified,public=(p[k] for k in ('threshold_crossing_date','issuer_notified_date',
                                                      'source_document_publication_date'))
                dates=[datetime.date.fromisoformat(v) for v in (event,notified,public)]
                if dates!=sorted(dates): counts['date_order_hold']+=1
                counts['event_vs_notified_different']+=event!=notified
                counts['notified_vs_public_different']+=notified!=public
                counts['event_vs_public_different']+=event!=public
                counts['vintage_timestamp_present']+=bool(p.get('source_vintage_available_from'))
                if p.get('source_vintage_available_from'):
                    assert p['source_vintage_available_from']==d['source_vintage_available_from']
                cens=p.get('current_censor_status',{})
                if cens:
                    counts['censored_observations']+=1
                    for field,label in cens.items():
                        assert label and p[field] is None and src[field] is None
                    for field in p['current_blank_fields']:
                        assert p[field] is None
                    for field in ['previous_notification_attached_pct','previous_notification_instrument_pct',
                                  'previous_notification_total_pct','previous_notification_date',
                                  'previous_notification_total_rights']:
                        assert p[field]==src[field]
                else: counts['numeric_observations']+=1
                # Validate diagnostics only when all operands known; blanks never backfill.
                formulas=[('section7_attached_plus_instrument_minus_total_pct',
                           [('section7_attached_pct',1),('section7_instrument_pct',1),('total_voting_pct',-1)]),
                          ('instrument_pct_component_minus_section7',
                           [('instrument_b1_pct',1),('instrument_b2_pct',1),('section7_instrument_pct',-1)]),
                          ('rights_component_minus_total',
                           [('attached_voting_rights',1),('instrument_b1_rights',1),
                            ('instrument_b2_rights',1),('total_voting_rights',-1)])]
                for diagnostic,operands in formulas:
                    if all(p[f] is not None for f,_ in operands):
                        residual=sum(Decimal(p[f])*sign for f,sign in operands)
                        assert p[diagnostic] is not None and residual==Decimal(p[diagnostic])
                        counts[diagnostic+'_all_operands_known']+=1
                    else:
                        counts[diagnostic+'_unknown_operands']+=1
                    if p[diagnostic] is not None and Decimal(p[diagnostic])!=0:
                        counts[diagnostic+'_nonzero_held']+=1
                counts['source_positions']+=1
                counts['quarantined_positions']+=1
                distinct_security.add(p['reported_isin'])
                distinct_holder.add(p['reported_holder_name'])
                group=(p['reported_holder_name'],p['reported_isin'])
                cohorts[group].append(rid)
                days[group+(event,)].append(rid)
                index.append({'record_id':rid,'artifact_id':pin['artifact_id'],
                              'manifest_sha256':st['manifest_sha256'],'source_payload_sha256':st['source_payload_sha256'],
                              'position_id':p['position_id'],'effective_threshold_date':event,
                              'issuer_notified_date':notified,'source_document_publication_date':public,
                              'censored':bool(cens),'held':True})
            assert checked_manifest_paths=={n for n in z.namelist() if n.endswith('/manifest.json')}
    assert not seen & failed
    counts['failed_records_without_stage_position']=len(failed)
    counts['reported_security_isins']=len(distinct_security)
    counts['reported_notifier_literals']=len(distinct_holder)
    counts['reported_notifier_isin_cohorts']=len(cohorts)
    counts['repeated_notifier_isin_cohorts_nonadditive']=sum(len(v)>1 for v in cohorts.values())
    counts['same_notifier_isin_event_day_groups_nonadditive']=sum(len(v)>1 for v in days.values())
    counts['same_notifier_isin_event_day_rows_nonadditive']=sum(len(v) for v in days.values() if len(v)>1)
    for field in ['date_order_hold','section7_attached_plus_instrument_minus_total_pct_nonzero_held',
                  'instrument_pct_component_minus_section7_nonzero_held',
                  'rights_component_minus_total_nonzero_held']:
        counts[field]+=0
    counts['vintage_timestamp_absent']=counts['source_positions']-counts['vintage_timestamp_present']
    counts['canonical_eligible_rows']=0
    counts['raw_html_bytes_verified']=0
    counts['new_source_gets']=0
    result={'schema':'r58-fca-retained-corpus-verification-v1','counts':dict(sorted(counts.items())),
            'scope':'UK FCA NSM TR-1 selected notices, not market or portfolio denominator',
            'legacy_exclusion':'Registry 214/220 includes one legacy #122 row outside these 37 receipt pins. Historical status independently read, not source/stage reverified; its 2026-12-04 portfolio field repeats threshold date and cannot represent a portfolio. Its old quarantined=0 does not confer eligibility.',
            'legacy_status_witness':{'commit':'67e55d3696dc418ea3becbccd5c1bc23c3e808d9','blob':'4e09d60d6419f0e76799fec600545a95d50ed21c',
                                     'record_id':'e33a21d2-c685-47c2-b0ed-b21350a9d730','scope':'historical status metadata only, outside corpus'},
            'inventory_witness':{'commit':'1cc7c297d544ec776ff438fc34e9f8943fefb843','blob':'be46e23aeba530d75c2881a093c6fd086aa15d1a',
                                 'scope':'36 inventory pins plus one #75 issue receipt pin; frozen candidate, not approved freeze'},
            'market_denominator':None,'portfolio_denominator':None,
            'release_disposition':'source-only; every stage position remains quarantined pending #75 threshold lineage/class reconciliation; no canonical write',
            'historical_release_deadline_miss':'2026-12-24 (unchanged)',
            'index_sha256':sha(json.dumps(sorted(index,key=lambda x:x['record_id']),sort_keys=True,separators=(',',':')).encode()),
            'failed_records':sorted(failure_ids,key=lambda x:x['record_id']),
            'event_date_range':[min(x['effective_threshold_date'] for x in index),max(x['effective_threshold_date'] for x in index)],
            'filing_publication_date_range':[min(x['source_document_publication_date'] for x in index),max(x['source_document_publication_date'] for x in index)],
            'same_event_day_record_groups':sorted(sorted(v) for v in days.values() if len(v)>1),
            'terms_url':'https://data.fca.org.uk/artefacts/NSM_Terms_of_Use.pdf',
            'acceptable_use_policy_url':'https://data.fca.org.uk/artefacts/NSM_General_AUP.pdf',
            'public_source_home':'https://data.fca.org.uk/#/nsm/nationalstoragemechanism',
            'source_raw_html_retained':False,'source_redistribution':'no raw content; internal artifact hash/ID references only'}
    return result

if __name__ == '__main__':
    print(json.dumps(verify(json.loads(pathlib.Path(sys.argv[1]).read_text()), pathlib.Path(sys.argv[2])),sort_keys=True,indent=2))
