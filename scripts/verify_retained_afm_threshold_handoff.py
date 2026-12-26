#!/usr/bin/env python3
"""Read-only AFM retained-vintage R56 typed-threshold acceptance receipt.
Run against extracted #131 artifact 17635034590 vintage directory, no source network.
Writes only a receipt to stdout, not database writes or new data acquisition.
"""
import argparse,csv,hashlib,json,pathlib,collections,datetime,re

CORPORATE_NOTIFIERS = (
 'BlackRock Inc.','Goldman Sachs Group Inc., The','Bank of America Corporation',
 'JP Morgan Chase & Co','UBS Group AG','Barclays Plc','Amundi Asset Management',
 'Société Générale S.A.','JP Morgan Asset Management Holdings Inc.',
 'HSBC Holdings Plc','DWS Investment GmbH','T. Rowe Price Group, Inc.',
 'BNP Paribas S.A.','Citigroup Inc.',
)
CLASSES={
 'reported_share_class': {'Ordinary share','Bearer Shares','New York shares',"Founder's share",'Share A','Share B','Special Voting Shares A','Special Voting Shares','Preference share A','Preference share B','Preference share C','Priority share','Restricted share'},
 'depositary_receipt_or_certificate': {'American Depository Receipt','Depositary receipt of share','Global Depositary Receipt','Certificate share A','Certificate share B','Certificate preference share A'},
 'option_derivative_convertible_or_warrant': {'Swap','Equity Swap','Total equity return swap','Contract for difference','Call-option','Put option','Warrant',"Founder's warrants",'Convertible bond','Convertible note','Future','Option','Forward contract','Derivative contract','Personnel option','Performance linked certificate'},
 'pledged_or_other_nonordinary_uncertain': {'ordinary share (pledged)','FCPE-units','Performance award share'},
}
SCOPE={v:k for k,vs in CLASSES.items() for v in vs}
DIST={'Kapitaalbelang':'capital_interest_distribution','Stemrecht':'voting_rights_distribution'}
NATURE={'Reëel':'actual_reported','Potentieel':'potential_reported'}
RAW_FIELDS=['Datum meldingsplicht','Uitgevende instelling','Meldingsplichtige','Kvk-nr','Plaats','Soort aandeel','Kapitaalbelang','Stemrecht','Wijze van beschikken','Aantal aandelen','Aantal stemmen','Aantal equivalente aandelen','Soort aandeel ENG','Toelichting']

def digest(b):return hashlib.sha256(b).hexdigest()
def jsonl(path):
 return [json.loads(l) for l in path.open(encoding='utf-8')]
def cjson(o):return json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def main(root, index_path=None):
 manifest=json.loads((root/'manifest.json').read_text())
 for name,meta in manifest['files'].items():
  b=(root/name).read_bytes()
  assert len(b)==meta['bytes'] and digest(b)==meta['sha256'],name
  if meta['rows'] is not None:assert b.count(b'\n')==meta['rows'],name
 rows=jsonl(root/'positions.jsonl'); quarantine=jsonl(root/'quarantine.jsonl');security_rows=jsonl(root/'securities.jsonl'); entity_rows=jsonl(root/'entities.jsonl')
 assert len(rows)==len({r['source_record_id'] for r in rows})==80492
 assert len({r['position_id'] for r in rows})==80492
 positions={r['source_row']:r for r in rows}; q={r['source_row']:r for r in quarantine}
 full_count=0; issuers=set(); holders=set(); selected_count=0; exact_verified=0; q_verified=0
 source_groups=collections.defaultdict(set); csv_counts=collections.Counter(); raw_by_id={}
 with (root/'source.csv').open(encoding='cp1252',newline='') as f:
  reader=csv.DictReader(f,delimiter=';')
  for idx,row in enumerate(reader,2):
   event=(row['Datum meldingsplicht'] or '').strip()
   if not re.match(r'^\d{4}-\d{2}-\d{2}',event):continue
   full_count+=1; issuer=row['Uitgevende instelling'].strip(); holder=row['Meldingsplichtige'].strip()
   issuers.add(issuer);holders.add(holder)
   if event[:10]<'2026-01-01':continue
   selected_count+=1
   h=digest(cjson({k:row[k] for k in reader.fieldnames}).encode())
   if idx in q:assert q[idx]['source_record_hash']==h;q_verified+=1;continue
   r=positions[idx]
   assert r['source_record_id']=='row-sha256:'+h
   assert (issuer,holder,event[:10])==(r['reported_issuer_name'],r['reported_holder_name'],r['effective_or_transaction_date'])
   assert (row['Soort aandeel ENG'].strip(),row['Kapitaalbelang'].strip(),row['Stemrecht'].strip(),row['Soort aandeel procentuele verdeling'].strip())==(r['reported_share_class'],r['reported_capital_interest_type'],r['reported_voting_rights_type'],r['reported_percentage_distribution_type'])
   for raw_key,stage_key in [("Aantal aandelen","shares"),("Aantal stemmen","voting_rights"),("Aantal equivalente aandelen","equivalent_shares")]:
    val=row[raw_key].strip() or None
    assert val==r[stage_key], (idx,raw_key,val,r[stage_key])
   kvk=row['Kvk-nr'].strip()
   source_groups[issuer].add(kvk)
   raw_by_id[r['source_record_id']]=(kvk,tuple(row[k] for k in RAW_FIELDS))
   exact_verified+=1
 assert (full_count,len(issuers),len(holders),selected_count,exact_verified,q_verified)==(313466,130,1199,80496,80492,4)
 assert all(r['trade_date'] is None and r['original_public_filing_date'] is None and r['latest_position_specific_amendment_date'] is None and r['native_currency'] is None and r['market_value'] is None and r['reported_isin'] is None and r['ultimate_parent_id'] is None for r in rows)
 assert all(r['canonical_entity_id'] is None for r in entity_rows)
 assert all(r['canonical_security_id'] is None for r in security_rows)
 # Count corporate labels exactly as reported, not legal/entity crosswalk or inferred beneficial ownership.
 shortlist=[r for r in rows if r['reported_holder_name'] in CORPORATE_NOTIFIERS]
 # issuer identity gate is source KVK only; no crosswalk to the listed security, no inference of security.
 typed=[];held=collections.Counter(); overlap=collections.defaultdict(collections.Counter); group_rows=collections.defaultdict(list)
 for r in shortlist:
  kvk,base=raw_by_id[r['source_record_id']]
  if not kvk:held['missing_issuer_registry_number']+=1;continue
  if len(source_groups[r['reported_issuer_name']])!=1:held['inconsistent_issuer_registry_number_in_vintage']+=1;continue
  if r['reported_share_class'] not in SCOPE:held['unmapped_reported_class']+=1;continue
  typ=SCOPE[r['reported_share_class']]
  key=(r['notification_group_id'],r['security_id'],typ)
  # retain both distribution dimensions with same component fingerprint; never sum
  overlap[base][r['reported_percentage_distribution_type']]+=1
  group_rows[key].append(r)
  typed.append({
   'position_id':r['position_id'],'source_record_id':r['source_record_id'],'source_row':r['source_row'],
   'source_document_id':r['source_document_id'],'notification_group_id':r['notification_group_id'],
   'reported_holder_id':r['holder_observation_id'],'reported_holder_name':r['reported_holder_name'],
   'reported_security_id':r['security_id'],'reported_issuer_name':r['reported_issuer_name'],'reported_issuer_kvk':kvk,
   'reported_share_class':r['reported_share_class'],'component_type':typ,
   'distribution_dimension':DIST[r['reported_percentage_distribution_type']],
   'capital_interest_nature':NATURE[r['reported_capital_interest_type']],
   'voting_rights_nature':NATURE[r['reported_voting_rights_type']],
   'notification_obligation_date':r['effective_or_transaction_date'],'portfolio_as_of_date':None,
   'initial_public_filing_date':None,'latest_position_specific_amendment_date':None,'trade_date':None,
   'native_currency':None,'coverage_type':r['coverage_type'],
   'aggregation_eligibility':'withheld_pending_canonical_identity_and_overlap_reconciliation',
   'raw_component_fingerprint':digest(cjson(base).encode()),
  })
 typed.sort(key=lambda r:r['source_row'])
 typed_bytes=(''.join(cjson(r)+'\n' for r in typed)).encode()
 if index_path is not None:
  if index_path.exists():
   assert digest(index_path.read_bytes())==digest(typed_bytes), "existing immutable index differs"
  else:
   with index_path.open("xb") as out:out.write(typed_bytes)
 tcounts=collections.Counter(r['component_type'] for r in typed)
 group_counts=collections.Counter(k[2] for k in group_rows)
 corp_counts=collections.Counter(r['reported_holder_name'] for r in typed)
 pair_stats=collections.Counter()
 for v in overlap.values():
  a,b=v['Kapitaalbelang'],v['Stemrecht']
  if a==b==1:pair_stats['single_capital_voting_pair']+=1
  elif a==b:pair_stats['balanced_multiple_rows_each_dimension_not_reconciled']+=1
  else:pair_stats['unbalanced_dimensions']+=1
 # Source-native row index only. Quantities remain in immutable positions.jsonl, linked by ID.
 result={
  'artifact_id':17635034590,'run_id':51268510939,'source_sha256':manifest['source_sha256'],
  'manifest_sha256':digest((root/'manifest.json').read_bytes()),'positions_sha256':manifest['files']['positions.jsonl']['sha256'],
  'full_export_components':full_count,'full_export_issuers':len(issuers),'full_export_notifier_labels':len(holders),
  'selected_2026_raw':selected_count,'unique_source_rows_verified_against_csv':exact_verified,'duplicate_quarantines_verified':q_verified,
  'all_2026_notification_groups':len({r['notification_group_id'] for r in rows}),
  'all_2026_notification_security_groups':len({(r['notification_group_id'],r['security_id']) for r in rows}),
  'all_2026_class_counts':dict(collections.Counter(r['reported_share_class'] for r in rows)),
  'all_2026_date_min':min(r['effective_or_transaction_date'] for r in rows),
  'all_2026_date_max':max(r['effective_or_transaction_date'] for r in rows),
  'shortlist_reported_notifier_labels':list(CORPORATE_NOTIFIERS),'shortlist_source_rows':len(shortlist),
  'outside_shortlist_held':len(rows)-len(shortlist),'shortlist_held_reasons':dict(held),
  'typed_source_native_components':len(typed),'typed_source_native_notification_security_type_groups':len(group_rows),
  'typed_notification_groups':len({r['notification_group_id'] for r in typed}),
  'typed_reported_security_ids':len({r['reported_security_id'] for r in typed}),
  'typed_issuer_kvks':len({r['reported_issuer_kvk'] for r in typed}),
  'typed_notifier_counts':dict(corp_counts),'typed_component_counts':dict(tcounts),
  'typed_group_counts_by_class_type':dict(group_counts),
  'typed_distribution_counts':dict(collections.Counter(r['distribution_dimension'] for r in typed)),
  'typed_capital_nature_counts':dict(collections.Counter(r['capital_interest_nature'] for r in typed)),
  'typed_voting_nature_counts':dict(collections.Counter(r['voting_rights_nature'] for r in typed)),
  'overlap_component_fingerprint_counts':dict(pair_stats),
  'typed_index_sha256':digest(typed_bytes),'typed_index_bytes':len(typed_bytes),'source_native_index_sample':typed[0],
  'canonical_identity_resolved':0,'canonical_write_performed':False,'canonical_release_verified':False,
  'date_provenance':'AFM Datum meldingsplicht only; existing stage as-of alias must not populate portfolio date; source update 2026-12-23 is register-wide, not a filing/amendment',
  'coverage':'event-driven threshold components only, not fund/full holdings or market denominator. Counts are source rows or source groups only; never additive quantities.',
  'source_attribution':'Source: Netherlands Authority for the Financial Markets (AFM)',
  'license_url':'https://www.afm.nl/en/over-de-afm/over-deze-website',
  'unresolved':'source names/KVK do not resolve canonical holder/security IDs, no ISIN; no parent rollup, no beneficial owner, no cross-source dedup claim; no canonical release until #75 reconciliation.',
 }
 assert len(rows)==len(typed)+sum(held.values())+result['outside_shortlist_held']
 assert len(typed)==sum(tcounts.values())==sum(result['typed_distribution_counts'].values())
 return result

if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('vintage_dir',type=pathlib.Path);parser.add_argument("--typed-index",type=pathlib.Path,help="optional local reproducible ID-linked index; refuses a different existing vintage");args=parser.parse_args()
 print(json.dumps(main(args.vintage_dir,args.typed_index),indent=2,ensure_ascii=False,sort_keys=True))
