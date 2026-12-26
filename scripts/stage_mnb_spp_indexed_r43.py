#!/usr/bin/env python3
"""Separate held source facts from two exact indexed original-report language versions.
No acquisition or raw PDF recovery. Failed transport hash does not authenticate parsed tables.
"""
import json,argparse
from pathlib import Path
from stage_mnb_issuer_quarterly_scopes import *
WITNESSES=[
 'https://kozzetetelek.mnb.hu/kozzetetelek?viewid=K248616%2F2026',
 'https://kozzetetelek.mnb.hu/downloadkozzetetel?did=K248616%2F2026&id=915822#page=21',
 'https://kozzetetelek.mnb.hu/downloadkozzetetel?did=K248616%2F2026&id=915822#page=22',
 'https://kozzetetelek.mnb.hu/downloadkozzetetel?did=K248616%2F2026&id=915823#page=21',
 'https://kozzetetelek.mnb.hu/downloadkozzetetel?did=K248616%2F2026&id=915823#page=22',
 'https://kozzetetelek.mnb.hu/downloadkozzetetel?did=K248616%2F2026&id=915823#page=29']
OBSERVED='2026-12-26T03:57:56+00:00'
def reviewed(receipt):
 r=receipt['receipt'];fail=[x for x in r['failed'] if x['record_id']==SPP]
 if len(fail)!=1 or r['source_requests']!=4 or receipt['artifact_id']!=17891050933:raise ValueError('unexpected prior receipt')
 p=fail[0]
 if p['pdf_sha256']!='4bab21a4443dba2ac229cb7b59ec0891dfb94b3db567087ebcc7068c9ac62abc' or p['metadata_sha256']!='bd3fc04e7e6590c265beff569ad5f3b18d247b130b653d9377b2c6bbbb8d5123':raise ValueError('wrong prior raw transport hash')
 s=SAMPLES[SPP];rows=[];joint=[]
 for ix,scope in enumerate(SPP_SCOPES):
  den=22797618 if ix==0 else 24297618
  for j,name in enumerate(SPP_NAMES):
   nat='Külföldi' if j==1 else 'Belföldi';typ='Társaság' if j==0 else 'Intézményi'
   quantity=SPP_AMOUNTS[ix][j];pct=SPP_PCTS[ix][j];vote=SPP_VOTES[ix][j]
   ratio(quantity,den,pct)
   rows.append(dict(reported_holder_name=name,source_role='issuer_reported_'+typ,reported_nationality_code=nat,reported_activity_code=typ,shares=quantity,ownership_percentage=pct,reported_voting_pct=vote,source_scope=scope,ownership_denominator_shares=den,reported_share_class='listed_series_A_context' if ix==0 else 'issuer_all_classes_nonadditive',source_vote_denominator=None))
  joint.append(dict(source_scope=scope,reported_joint_vote_pct=('38.12','41.94','62.68')[ix],reported_joint_legal_names=list(SPP_NAMES[:2]),beneficial_owner_identity=None))
 return dict(record_id=SPP,attachment_id=s['attachment'],source=s['source'],source_url=urls(SPP)[0],attachment_url=urls(SPP)[1],reported_issuer_name=s['issuer'],issuer_registry_id=s['registry'],document_origin='Eredeti',related_source_record_id=None,publication_display_local=s['display'],publication_display_timezone=None,source_document_publication_date='2026-05-13',portfolio_as_of_date='2026-03-31',raw_metadata_sha256=p['metadata_sha256'],raw_metadata_bytes=p['metadata_bytes'],raw_pdf_sha256=p['pdf_sha256'],raw_pdf_bytes=p['pdf_bytes'],retrieved_at=OBSERVED,reported_gross_capital_shares=24297618,reported_class_A_shares=22797618,reported_class_B_shares=1500000,reported_class_nominal_currency='EUR',reported_class_nominal_value='0.1',reported_special_B_vote_multiple=10,special_vote_denominator_derived_candidate=37797618,reported_rows=rows,scope_row_denominators={s:5 for s in SPP_SCOPES},joint_voting_aggregate_observations=joint,source_validation_method='manual_exact_official_hu_and_en_indexed_witness_not_raw_pdf_parser',raw_pdf_table_parser_verified=False,indexed_witness_urls=WITNESSES,raw_hash_scope='prior failed bounded acquisition transport only; not verified raw PDF table',raw_parser_failure=p['error'],recovery_source_requests=0)
def main(inp,output):
 output.mkdir(parents=True,exist_ok=True)
 r=json.loads(inp.read_text());f=reviewed(r);res=stage(f,output/'staged')
 out=dict(source=f['source'],source_record_id=SPP,source_documents=1,source_position_observations=15,quarantine_entries=18,distinct_reported_holder_asof_groups=5,scope_row_denominators=f['scope_row_denominators'],canonical_eligible=0,canonical_merge_performed=False,raw_text_parser_verified=False,raw_parser_recovered=False,recovery_source_requests=0,source_validation_method=f['source_validation_method'],prior_failed_artifact_id=r['artifact_id'],prior_receipt_sha256=r['receipt_sha256'],source_fact_capsule=f,staged=res)
 (output/'receipt.json').write_bytes(enc(out));return out
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('prior_receipt',type=Path);p.add_argument('output',type=Path);a=p.parse_args();print(json.dumps(main(a.prior_receipt,a.output),indent=2,ensure_ascii=False))
