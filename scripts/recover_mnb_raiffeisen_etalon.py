#!/usr/bin/env python3
"""Recover exact pinned bounded raw-layout diagnostic; zero source calls."""
import argparse,json,zipfile,tempfile
from pathlib import Path
import stage_mnb_raiffeisen_etalon as a
from stage_mnb_amundi_h1 import sha,enc
ARTIFACT=17782725658
ZIP_SHA='b01fb85b501d7c8e6821d55835d6fd299ae520c18badf9d369b6c1297dbfacae'
RAW_PDF='6985031eaf5a0a71a08586caf6463b8975fc03dc1e772fb4ce9318676cb9a1bf'
RAW_META='9b4508b24f449b52ecc8461b83cbb3b5a04b0b1549a75e905f608e53c14201e3'
def recover(archive,root):
 if archive.is_dir():
  rb=(archive/'receipt.json').read_bytes();db=(archive/'diagnostic_934464.json').read_bytes()
 else:
  raw=archive.read_bytes()
  if sha(raw)!=ZIP_SHA or len(raw)!=9267:raise ValueError('pinned archive mismatch')
  with zipfile.ZipFile(archive) as z:
   if z.testzip() is not None:raise ValueError('ZIP CRC mismatch')
   names=z.namelist()
   rn=next(x for x in names if x.endswith('receipt.json'));dn=next(x for x in names if x.endswith('diagnostic_934464.json'))
   rb=z.read(rn);db=z.read(dn)
 if sha(rb)!='56b2edf945c48f95db426086374ff274ef8ee50bfd2d7cdbd1153759e8d8baf6' or sha(db)!='a8214172ff5408926a3a1b5855f0f165d5b38e66eec462899afbf00bd76b8daf':raise ValueError('pinned receipt and diagnostic hash mismatch')
 r=json.loads(rb);d=json.loads(db)
 if r['source_requests']!=2 or r['staged'] or len(r['failed'])!=1 or r['failed'][0]['error']!='ValueError: dated NAV missing 2026-07-01 U':raise ValueError('unexpected source failure')
 if d['raw_pdf_sha256']!=RAW_PDF or d['raw_metadata_sha256']!=RAW_META or d['raw_pdf_bytes']!=399620 or d['raw_metadata_bytes']!=26644 or len(d['lines'])!=379:raise ValueError('diagnostic raw evidence mismatch')
 f=a.parse_text('\n'.join(d['lines']))
 f.update(source_record_id=a.RECORD+':'+a.AID,attachment_id=a.AID,source_url=a.META,attachment_url=a.common.url(a.AID),publication_display_local=a.common.PUB,publication_display_timezone=None,document_origin='Eredeti',raw_pdf_sha256=d['raw_pdf_sha256'],raw_pdf_bytes=d['raw_pdf_bytes'],raw_metadata_sha256=d['raw_metadata_sha256'],raw_metadata_bytes=d['raw_metadata_bytes'],retrieved_at=d['retrieved_at'],source_vintage_available_from=d['retrieved_at'],source_payload_kind='transformed_redacted_factual_extract_from_pinned_original_pdf_layout_diagnostic',source_recovery_kind='source_free_exact_bounded_raw_layout_diagnostic',source_recovery_artifact=ARTIFACT,source_recovery_artifact_sha256=ZIP_SHA,diagnostic_sha256=sha(db))
 root.mkdir(parents=True,exist_ok=True)
 st=a.stage(f,root/'staged')
 with tempfile.TemporaryDirectory() as td:
  p=Path(td);assert a.stage(f,p)==st
  b=root/'staged'/st['bundle'];assert all(x.read_bytes()==(p/st['bundle']/x.name).read_bytes() for x in b.iterdir())
 out=dict(r,staged=[st],failed=[],recovery_source_requests=0,raw_pdf_parser_recovered=False,layout_diagnostic_recovered=True,prior_failed_artifact_id=ARTIFACT,prior_failed_artifact_sha256=ZIP_SHA,prior_receipt_sha256=sha(rb),diagnostic_sha256=sha(db),diagnostic_rows=len(d['lines']),source_documents=1,position_observations=189,quarantine_entries=189,section_iv_lines=f['section_iv_repeated_line_count'],section_iv_distinct_lines=f['section_iv_distinct_line_count'],section_iv_residuals=f['section_iv_aggregate_residuals'],reported_july_qualification=f['reported_july_qualification'],independent_index_differences=f['independent_index_differences'],reported_unit_share_classes=f['reported_unit_share_classes'])
 (root/'receipt.json').write_bytes(enc(out))
 return out
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('archive',type=Path);p.add_argument('output',type=Path);x=p.parse_args();print(json.dumps(recover(x.archive,x.output),ensure_ascii=False,indent=2))
