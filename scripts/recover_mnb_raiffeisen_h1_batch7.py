#!/usr/bin/env python3
"""Source-free recovery for 934469 using the pinned bounded factual diagnostic.
The official independently indexed PDF corroborates identity, Section II date headings,
and labels absent in the restricted diagnostic; this does NOT claim full raw-PDF replay.
"""
import argparse, collections, json, re, shutil
from pathlib import Path
import stage_mnb_raiffeisen_h1_batch7 as a
from stage_mnb_amundi_h1 import sha,enc
DIAG='671eb40329b6d4ce47f960fc10a540cb89f0ece39fe41bd172d31ac17379d72a'
RECEIPT='4771f6f26e6a36f05722cef31a8413ec5ab2b4e9d5888436a747baf078f4542b'
A='934469'
RAW='0b6a95d4fb905c2bba1be0ec34ebc378791ab8739e28974d3d3ce569bba4c63e'
META='9b4508b24f449b52ecc8461b83cbb3b5a04b0b1549a75e905f608e53c14201e3'
def recover(src,out):
 receipt_raw=(src/'receipt.json').read_bytes();diag_raw=(src/'diagnostic_934469.json').read_bytes()
 if sha(receipt_raw)!=RECEIPT or sha(diag_raw)!=DIAG:raise ValueError('wrong pinned receipt or diagnostic')
 old=json.loads(receipt_raw);d=json.loads(diag_raw)
 if old['source_requests']!=3 or len(old['staged'])!=1 or old['staged'][0]['attachment_id']!='934468':raise ValueError('original receipt scope mismatch')
 if len(old['failed'])!=1 or old['failed'][0]['attachment_id']!=A or old['failed'][0]['raw_pdf_sha256']!=RAW:raise ValueError('prior failure mismatch')
 if d['raw_pdf_sha256']!=RAW or d['raw_pdf_bytes']!=455327 or d['raw_metadata_sha256']!=META or d['raw_metadata_bytes']!=26644:raise ValueError('immutable source identity mismatch')
 r=a.REPORTS[A];lines=d['lines'];compact=[a.compact(x) for x in lines]
 first,second,third=compact.index('2026.01.05.'),compact.index('2026.07.01.'),compact.index('Raiffeisen Ingatlan Alap A sorozat (db, HUF)')
 iv=compact.index('Nagyságrend: Ft')
 if not first<second<third<iv:raise ValueError('physical date and section extent mismatch')
 if not all(x in compact[third:iv] for x in ('Raiffeisen Ingatlan Alap B sorozat (db, HUF)','Raiffeisen Ingatlan Alap L sorozat (db, USD)','Forgalomban lévő befektetési jegyek 2026.01.05-én -','Forgalomban lévő befektetési jegyek 2026.07.01-én -','Portfolió összesített nettó eszközértéke 2026.07.01-én -')):raise ValueError('dated class evidence missing')
 expected=set(r['tables']['2026-07-01']['rows'])
 ivsec=[x for x in compact[iv:] if re.search(r'\b'+a.ID+r'\b',x)]
 if set(ivsec)!=expected or len(ivsec)!=len(expected):raise ValueError('Section IV repeat mismatch')
 date_note='explicit_Section_II_dated_NAV_table_not_printed_next_trading_day'
 tables={};series={k:[] for k in r['classes']}
 for (key,spec),lo,hi in zip(r['tables'].items(),(first,second),(second,third)):
  facts=compact[lo:hi];physical='\n'.join(lines[lo:hi]);totalfmt=f"{int(spec['total']):,}".replace(',',' ')
  if 'Átruházható értékpapírok '+totalfmt+' '+spec['weight'].replace('.',',') not in facts:raise ValueError('subtotal mismatch')
  rows,total=a.parse_table(physical,spec)
  for row in rows:row['reported_security_kind']='reported_debt_security_nominal_not_shares'
  nav=[x for x in facts if x.startswith('Nettó eszközérték ')]
  if nav!=['Nettó eszközérték '+spec['class_navs'][k]+' '+v for k,v in r['classes'].items()]:raise ValueError('ordered class NAV mismatch')
  for k,v in r['classes'].items():
   label=r['fund']+' '+k+' sorozat'
   series[k].append(dict(table_key=key,printed_date=spec['printed_date'],verified_as_of_date=spec['actual_date'],reported_class_label=label,reported_class_nav=spec['class_navs'][k],reported_nav_currency=v,source_label_evidence='diagnostic and independently indexed official PDF' if label in facts else 'independently indexed official PDF; ordered raw diagnostic NAV corroborates value'))
  tables[key]=dict(rows=rows,printed_date=spec['printed_date'],portfolio_as_of_date=spec['actual_date'],reported_date_basis=date_note,reported_subtotal=spec['total'],reported_weight_pct=spec['weight'],computed_value_sum=total,rounding_residual_reported_subtotal_less_source_rows=a.canon(a.Decimal(spec['total'])-a.Decimal(total)))
 classes=[dict(reported_series=k,reported_currency=v,reported_isin=None,reported_table_refs=series[k],reported_table_dates=[x['verified_as_of_date'] for x in series[k]]) for k,v in r['classes'].items()]
 f=dict(reported_fund_name=r['fund'],reported_fund_title_name=r['report_title_name'],reported_fund_registry_id=r['fund_registry'],reported_manager_name=a.MANAGER,reported_manager_registry_id=a.REG,reported_unit_share_classes=classes,reported_fund_valuation_currency='HUF',reported_section_iv_currency_label='Ft',reported_section_i_aggregate_nav_currency='HUF',valuation_currency_evidence='Section IV printed Ft in raw diagnostic and independently indexed Section I cutoff NAV HUF; per-instrument currencies distinct.',reported_cutoff_nav_facts=r['cutoff_nav_facts'],reported_date_conflict=None,reported_class_label_note='Source Section II B class NAV zero both dates; Section III actual dashes and independent source statement prior outstanding units fell to zero 2024-03-26. Section III L label USD conflicts with Section II and IV HUF; preserve dated HUF as reported, no conversion or class aggregation. No real property positions.',section_iv_repeated_line_count=len(ivsec),section_iv_distinct_line_count=len(set(ivsec)),tables=tables,source_report_period_end='2026-06-30',reported_date_basis=date_note,source_document_publication_date='2026-08-26',source_record_id=a.RECORD+':'+A,attachment_id=A,source_url=a.META,attachment_url=a.url(A),publication_display_local=a.PUB,publication_display_timezone=None,document_origin='Eredeti',raw_pdf_sha256=RAW,raw_pdf_bytes=d['raw_pdf_bytes'],raw_metadata_sha256=META,raw_metadata_bytes=d['raw_metadata_bytes'],retrieved_at=d['retrieved_at'],source_vintage_available_from=d['retrieved_at'],source_payload_kind='transformed_factual_diagnostic_with_independent_official_pdf_index',
 recovery_evidence=dict(original_artifact_id=17773732039,diagnostic_sha256=DIAG,receipt_sha256=RECEIPT,source_requests=0,raw_pdf_parser_recovered=False,independent_official_url=a.url(A),source_heading='BEFEKTETÉSI ALAP NETTÓ ESZKÖZÉRTÉKE',source_identity_and_cutoff_NAV_from_independently_indexed_official_PDF=True))
 out.mkdir(parents=True,exist_ok=True)
 # Preserve already verified 934468 exact bytes rather than reinterpret.
 prior=old['staged'][0];pb=src/'staged'/prior['bundle'];dest=out/'staged'/prior['bundle']
 if a.stage(json.loads((pb/'source.json').read_text()),out/'staged')!=prior:raise ValueError('prior stage replay differs')
 if any(x.read_bytes()!=(dest/x.name).read_bytes() for x in pb.iterdir()):raise ValueError('prior stage files differ')
 new=a.stage(f,out/'staged')
 if new['counts']['positions']!=5 or new['counts']['quarantined']!=5:raise ValueError('corrected size')
 status=dict(**{k:v for k,v in old.items() if k not in ('failed','staged')},failed=[],staged=[prior,new],prior_failed_artifact_id=17773732039,prior_failure=old['failed'][0],prior_receipt_sha256=RECEIPT,recovery_diagnostic_sha256=DIAG,recovery_source_requests=0,raw_pdf_parser_recovered=False,independent_official_pdf_index_crosscheck=True,prior_stage_files_unchanged=7,position_observations=69,quarantine_entries=69)
 (out/'receipt.json').write_bytes(enc(status))
 return status
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('original',type=Path);p.add_argument('output',type=Path);v=p.parse_args();print(json.dumps(recover(v.original,v.output),ensure_ascii=False,indent=2))
