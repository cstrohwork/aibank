#!/usr/bin/env python3
"""Offline factual source-index recovery after two identical original raw PDF acquisitions failed.
No network, no reconstruction of PDF, no canonical write. Distinguish complete literal rendered
source cells from the subset independently reconciled to the raw-layout diagnostics.
"""
import argparse,json,tempfile
from pathlib import Path
from unittest.mock import patch
from stage_mnb_amundi_catalogue import REPORTS, UNIT_COUNTS, FAILED_RAW, FAILED_META, DATES, RECORD,META,MANAGER,REG,stage,sha,enc,valid_isin
import stage_mnb_amundi_catalogue as raw_adapter
INPUT=Path(__file__).parent/'international_factual_recovery/mnb-r25-source-cells.json'
EXPECTED_UNMATCHED={
 '934827':{'LU2052290272','LU2052288532','LU0568582299','LU1452600270','ES0177542018','DE000A2QP4D2','DE000A0Q4R36','IE00BYXYYN70'},
 '934828':{'LU2052290272','LU2052288532','LU1452600270','XS2849506402'},
}
RAW_BYTES={'934827':401974,'934828':385616}
def recover(x,checkpoint):
 r=next(r for r in REPORTS if r.attachment==x['attachment_id'])
 assert x['diagnostic_raw_pdf_sha256']==FAILED_RAW[r.attachment] and x['source_url'].replace('%2F','/')==r.url
 cells=x['reported_cells'];diag=x['diagnostic_literal_matches']
 assert len(cells)==r.row_count==len({v[0] for v in cells})
 assert all(valid_isin(v[0]) and len(v)==3 and all(type(n) is int and n>=0 for n in v[1:]) for v in cells)
 assert tuple(sum(v[i] for v in cells) for i in (1,2))==r.totals
 assert set(x['unmatched_diagnostic_ids'])==EXPECTED_UNMATCHED[r.attachment]=={v[0] for v in cells}-set(diag)
 rows=[]
 for isin,*values in cells:
  if isin in diag:assert diag[isin]['values']==values
  rows.append(dict(reported_security_name=diag[isin]['name'] if isin in diag else None,reported_isin=isin,reported_values=values,isin_checksum_valid=True,reported_value_evidence='direct_official_indexed_pdf_cells_and_raw_layout_diagnostic' if isin in diag else 'direct_official_indexed_pdf_cells_only_raw_layout_unresolved'))
 return dict(reported_fund_name=r.fund,reported_manager_name=MANAGER,manager_registry_id=REG,reported_unit_share_classes=[dict(reported_isin=id,reported_series=series,active=series not in r.inactive_series) for series,id in (('A',r.unit_isin),)+r.additional_unit_classes],
 reported_portfolio_dates=list(DATES),reported_fund_currency='HUF',valuation_currency='HUF',reported_fund_unit_issuance_counts=[dict(reported_unit_isin=id,reported_units_outstanding_by_date=dict(zip(DATES,v))) for id,v in UNIT_COUNTS[r.attachment].items()],
 reported_security_values=list(r.totals),reported_nav=list(r.nav),reported_rows=rows,report_prepared_date='2026-08-27',source_document_publication_date='2026-08-27',reported_fund_name_strategy_change_effective_date=None,record_id=RECORD,attachment_id=r.attachment,source_record_key=r.key,source_url=META,attachment_url=r.url,document_origin='Eredeti',publication_display_local='2026.08.27. 17:59:25',publication_display_timezone=None,
 raw_metadata_sha256=FAILED_META,raw_metadata_bytes=24262,raw_pdf_sha256=FAILED_RAW[r.attachment],raw_pdf_bytes=RAW_BYTES[r.attachment],retrieved_at=checkpoint,source_vintage_available_from=checkpoint,source_payload_kind='transformed_redacted_factual_extract_official_indexed_pdf_and_raw_layout_diagnostics',
 factual_extraction_checkpoint_at=checkpoint,indexed_pdf_access_date='2026-12-24',exact_pdf_access_time=None,raw_pdf_capture_exact_time=None,raw_pdf_capture_artifact_ids=[17741782371,17741617483],raw_pdf_sha256_basis='two identical original direct source acquisitions; raw PDFs withheld; exact web rendering byte equality not asserted',
 independently_rendered_source_cells=2*len(cells),raw_diagnostic_matched_cells=2*len(diag),raw_layout_unresolved_cells=2*len(EXPECTED_UNMATCHED[r.attachment]),source_rendering_url=x['source_url'])
def batch(root,checkpoint):
 data=json.loads(INPUT.read_text());assert {x['attachment_id'] for x in data}==set(FAILED_RAW)
 root.mkdir(parents=True,exist_ok=True)
 receipt=dict(source='mnb_amundi_hu_halfyear_catalogue',source_requests=0,maximum_network_attempts=0,prior_failed_artifacts=[17741782371,17741617483],prior_source_requests=6,canonical_eligible=0,canonical_merge_performed=False,selected_documents=2,staged=[],raw_payload_redistributed=False,market_denominator=None,source_input_sha256=sha(INPUT.read_bytes()),factual_extraction_checkpoint_at=checkpoint,raw_pdf_parser_recovered=False,source_interpretation_basis='official indexed PDF factual cells independently reconciled to reported totals, 156/168 rows additionally exact raw-layout diagnostics; 12 rows indexed only and all held')
 with patch.object(raw_adapter,'get',side_effect=AssertionError('no source calls allowed')):
  for x in data:
   f=recover(x,checkpoint);a=stage(f,root/'staged')
   a.update(indexed_pdf_cells=f['independently_rendered_source_cells'],raw_diagnostic_matched_cells=f['raw_diagnostic_matched_cells'],raw_layout_unresolved_cells=f['raw_layout_unresolved_cells'])
   with tempfile.TemporaryDirectory() as td:
    b=stage(f,Path(td));assert {k:v for k,v in a.items() if k in b}==b
    src=root/'staged'/a['bundle'];assert all(z.read_bytes()==(Path(td)/a['bundle']/z.name).read_bytes() for z in src.iterdir())
   receipt['staged'].append(a)
 assert sum(a['counts']['positions'] for a in receipt['staged'])==213
 assert sum(a['counts']['quarantined'] for a in receipt['staged'])==336
 assert sum(a['raw_diagnostic_matched_cells'] for a in receipt['staged'])==312
 raw=enc(receipt);p=root/'receipt.json'
 if p.exists():assert p.read_bytes()==raw
 else:p.write_bytes(raw)
 return receipt
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);p.add_argument('checkpoint');a=p.parse_args();batch(a.output,a.checkpoint)
