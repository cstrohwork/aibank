#!/usr/bin/env python3
"""Restore prior modified raster-table facts from independent official visual witness.
Only failed original package metadata is retried; its PDF was never acquired. Prior successful
monthly stage and modified PDF/metadata digests remain immutable. No repeat modified source GET.
"""
import argparse,json,shutil,time
from pathlib import Path
import stage_mnb_mbh_quarterly_r36 as a
ORIG='K431438/2026';MOD='K476067/2026'
PRIOR_META='72fea6aae9249bafc02e4490f26c6cba01128b02cd8b4e136a4e6cf7b89e895a'
PRIOR_MOD='79deb7e1984ecff0bf90f2a28f37728f5f81d0e63aa343300b66562c74a3ed5b'
# Independently indexed official original table and visually checked modified official PDF physical p46.
# Factual data only; named legal entities and three explicit numerical columns, no raw images.
VISUAL_TABLE=a.HEADING+'''
Név Részvény Tulajdoni Szavazati darabszám hányad (%) hányad (%)
Zenith Asset Management Zrt. 80 123 046 24,84% 24,86%
Corvinus BHG Vagyonkezelő Zrt. 48 397 682 15,01% 15,02%
CEE Horizon Capital Zrt. 36 706 059 11,38% 11,39%
CEE Paramount Equity Zrt. 34 440 495 10,68% 10,69%
Hungary Apex Investments Zrt. 19 994 628 6,20% 6,20%
Pinnacle Asset Group Zrt. 19 990 761 6,20% 6,20%
MBH BANK MUNKAVÁLLALÓI 16 126 481 5,00% 5,00% RÉSZTULAJDONOSI PROGRAM SZERVEZET
Társaság neve: MBH Bank Nyrt.'''
def visual_payload(key,meta_sha,meta_bytes,pdf_sha,pdf_bytes,display,at,kind):
    attachment,pub,origin,related=a.REPORTS[key]
    return dict(record_id=key,attachment_id=attachment,source_url=a.urls(key)[0],attachment_url=a.urls(key)[1],
      source_document_publication_date=pub,publication_display_local=display,publication_display_timezone=None,
      original_report_publication_date='2026-08-27',origin=origin,related_document_id=related,
      portfolio_as_of_date=a.ASOF,reported_issuer_name=a.monthly.ISSUER,issuer_registry_id=a.REG,
      reported_rows=a.parse_table(VISUAL_TABLE),reported_section='greater-than-5-percent named shareholder table (includes printed 5.00% row)',
      physical_pdf_page=46,printed_page=45,raw_metadata_bytes=meta_bytes,raw_metadata_sha256=meta_sha,
      raw_pdf_sha256=pdf_sha,raw_pdf_bytes=pdf_bytes,retrieved_at=at,source_vintage_available_from=at,
      source_payload_kind='transformed_redacted_factual_extract',source_cell_verification=kind,
      original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,
      independent_official_pdf_table_reference=a.urls(key)[1]+'#page=46',
      source_recovery_kind='independently_read_exact_official_visual_table_with_runner_attested_source_hash_not_raw_parser_verified')
def recover(previous,root):
    assert not root.exists()
    r=json.loads((previous/'receipt.json').read_text())
    assert r['source_requests']==5 and len(r['staged'])==1 and len(r['failed'])==2
    old={x['record_id']:x for x in r['failed']}
    assert old[ORIG]['raw_metadata_sha256']==PRIOR_META and 'raw_pdf_sha256' not in old[ORIG]
    assert old[MOD]['raw_pdf_sha256']==PRIOR_MOD
    a.replay(previous,r);shutil.copytree(previous,root)
    (root/'original_receipt.json').write_bytes((previous/'receipt.json').read_bytes())
    diag=json.loads((previous/'K476067_2026_table_diagnostic.json').read_text())
    assert diag['heading']==a.HEADING and not diag['selected_table_factual_layout'].strip() and diag['source_pdf_sha256']==PRIOR_MOD
    assert diag['source_metadata_sha256']==old[MOD]['raw_metadata_sha256']
    mod=visual_payload(MOD,diag['source_metadata_sha256'],diag['source_metadata_bytes'],diag['source_pdf_sha256'],diag['source_pdf_bytes'],
      diag['publication_display'],diag['retrieved_at'],'independent_official_pdf_visual_factual_cells_only_raw_text_parser_failed')
    r['staged'].append(a.stage(mod,root/'staged'));r['failed']=[old[ORIG]]
    r['prior_failed_artifact_id']=17786471423;r['prior_failed_artifact_sha256']='b082ccd0f679fc8a1d9f440845aa32b923f436579f60d0e687319a090af4216f'
    r['recovery_source_requests']=0;r['maximum_network_attempts']=16;r['prior_source_requests']=5
    start=time.monotonic()
    try:
        u,v=a.urls(ORIG);r['recovery_source_requests']+=1;meta,_=a.get(u);assert a.sha(meta)==PRIOR_META,'original metadata bytes changed; no PDF call'
        display=a.metadata(ORIG,meta);time.sleep(1)
        r['recovery_source_requests']+=1;pdf,at=a.get(v)
        page=a.pdf_page(pdf);flat=' '.join(page.split())
        try:
            f=a.report(ORIG,meta,pdf,at)
            assert f['reported_rows']==a.parse_table(VISUAL_TABLE),'independent original indexed facts differ'
            f['source_cell_verification']='exact_raw_pdf_layout_and_independent_indexed_source_tuple'
        except ValueError:
            if a.HEADING not in flat:raise
            table=flat.split(a.HEADING,1)[1].split('Társaság neve:',1)[0].split('Teljes munkaidőben',1)[0]
            if table.strip():raise
            f=visual_payload(ORIG,a.sha(meta),len(meta),a.sha(pdf),len(pdf),display,at,
               'independent_official_original_indexed_factual_cells_only_raw_text_parser_failed')
        r['staged'].append(a.stage(f,root/'staged'));r['failed']=[]
        same=f['reported_rows']==mod['reported_rows']
        r['document_lineage_review']={'original_record_id':ORIG,'modified_record_id':MOD,'same_reported_position_rows':same,
           'position_specific_amendment_date':None,'distinct_source_vintages':2,'same_position_observation_overlap_groups':7 if same else None,'not_additive':True}
    except Exception as e:
        r['failed']=[dict(record_id=ORIG,error=type(e).__name__+': '+str(e)[:120],prior_failed_metadata_sha256=PRIOR_META)]
    r['source_requests']=5+r['recovery_source_requests'];r['recovery_elapsed_seconds']=round(time.monotonic()-start,3)
    (root/'receipt.json').write_bytes(a.enc(r));a.replay(root,r);return r
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('previous',type=Path);p.add_argument('output',type=Path);x=p.parse_args()
    r=recover(x.previous,x.output);print(json.dumps(r,indent=2));raise SystemExit(0 if len(r['staged'])==3 else 2)
