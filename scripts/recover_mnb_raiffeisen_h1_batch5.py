#!/usr/bin/env python3
"""Recover the 934467 factual extract from the exact retained r31 diagnostic.
No external acquisition, no reconstruction of a missing raw PDF. The initial raw
parser passed identities, source table/number/nominal splits and class checks;
it failed a restricted date witness inflection. Recheck retained facts against
the independent indexed original, and do not assign the disputed second date.
"""
import argparse,json,shutil,re
from pathlib import Path
from decimal import Decimal
from unittest.mock import patch
import stage_mnb_raiffeisen_h1_batch5 as a

ARTIFACT=17765292724
RECEIPT_SHA='fbe9bfe53e6c394ddfab8764a946d6649b5dd73331cfef08096f90abad357531'
DIAGNOSTIC_SHA='a77ee7bb2f4dd1d925f92fd5a9e7e65c49dce43e03a3e11519f9f564c8e1c9f4'
RAW_SHA='31bcfef2674ca62d9400d3a9f0ed0e3cf0065334c36190ef5350c68091253024'
META_SHA='9b4508b24f449b52ecc8461b83cbb3b5a04b0b1549a75e905f608e53c14201e3'
def require(ok,msg):
 if not ok:raise ValueError(msg)
def recover_facts(d):
 r=a.REPORTS['934467'];lines=d['lines'];flat=a.compact(' '.join(lines))
 require(d['raw_pdf_sha256']==RAW_SHA and d['raw_pdf_bytes']==332566 and d['raw_metadata_sha256']==META_SHA and d['raw_metadata_bytes']==26644,'raw receipt mismatch')
 for date,fact in r['cutoff_nav_facts'].items():
  require(any(date in line and fact in a.compact(line) for line in lines),'cutoff NAV mismatch')
 starts=[i for i,line in enumerate(lines) if 'FORDULÓNAPOT KÖVETŐ ELSŐ KERESKEDÉSI NAPON' in line]
 require(len(starts)==2,'expected two physical Section II headings')
 iv_start=next(i for i,line in enumerate(lines) if line=='Nagyságrend: Ft')
 require(iv_start>starts[-1],'IV order')
 tables={};refs=[]
 for i,((key,spec),start) in enumerate(zip(r['tables'].items(),starts)):
  end=starts[i+1] if i==0 else iv_start
  scoped=lines[start:end];require(scoped[1].strip()=='2026.01.05.','printed date mismatch')
  require(a.compact(scoped[2])=='Átruházható értékpapírok '+f"{int(spec['total']):,}".replace(',',' ')+' '+spec['weight'].replace('.',','),'subtotal witness mismatch')
  rawrows=[line for line in scoped if re.search(r'\b'+a.ID+r'\b',line)]
  rows,total=a.parse_table('\n'.join(rawrows),spec)
  for row in rows:row['reported_security_kind']='mixed_transferable_security_type_not_independently_resolved'
  nav='3 400 260 327' if i==0 else '3 509 709 269'
  require(any(a.compact(scoped[j])==r['fund']+' I sorozat' and a.compact(scoped[j+1])=='Nettó eszközérték '+nav+' HUF' for j in range(len(scoped)-1)),'class NAV source witness mismatch')
  refs.append(dict(table_key=key,printed_date=spec['printed_date'],verified_as_of_date=spec['actual_date']))
  tables[key]=dict(rows=rows,printed_date=spec['printed_date'],portfolio_as_of_date=spec['actual_date'],reported_date_basis='first_trading_day_after_cutoff' if spec['actual_date'] else 'printed_date_conflicts_with_section_iii_dated_nav; unresolved',reported_subtotal=spec['total'],reported_weight_pct=spec['weight'],computed_value_sum=total,rounding_residual_reported_subtotal_less_source_rows=a.canon(Decimal(spec['total'])-Decimal(total)))
 require(any(re.fullmatch(r'Portfolió összesített nettó eszközértéke 2026\.07\.01-(?:j)?én 3 509 709 269',a.compact(x)) for x in lines),'dated Section III NAV missing')
 iv_end=next(i for i,line in enumerate(lines) if i>iv_start and line.startswith('Nettó eszközérték /'))
 iv_rows=[a.compact(line) for line in lines[iv_start:iv_end] if re.search(r'\b'+a.ID+r'\b',line)]
 require(len(iv_rows)==58 and set(iv_rows)==set(r['tables']['undated_table_2']['rows']),'IV repeated category rows differ')
 dc=dict(table_key='undated_table_2',printed_date='2026-01-05',separate_section_iii_nav_date='2026-07-01',separate_section_iii_nav_huf='3509709269',section_ii_class_nav_huf='3509709269',section_iv_repeat_distinct_security_lines=30,portfolio_as_of_date=None,reason='January 5 heading duplicated; July 1 NAV corroborates candidate but no unambiguous security table date; no inferred as-of.')
 return dict(reported_fund_name=r['fund'],reported_fund_title_name=r['report_title_name'],reported_fund_registry_id=r['fund_registry'],reported_manager_name=a.MANAGER,reported_manager_registry_id=a.REG,reported_unit_share_classes=[dict(reported_series='I',reported_currency='HUF',reported_isin=None,reported_table_refs=refs,reported_table_dates=['2026-01-05'])],reported_fund_valuation_currency='HUF',reported_section_iv_currency_label='Ft',reported_section_i_aggregate_nav_currency='HUF',valuation_currency_evidence='Section IV denomination and Section I cutoff NAV corroborate fund valuation currency; not native instrument currency.',reported_cutoff_nav_facts=r['cutoff_nav_facts'],reported_date_conflict=dc,reported_class_label_note=None,tables=tables,source_report_period_end='2026-06-30',reported_date_basis='per_section_ii_table_date; conflicts unresolved',source_document_publication_date='2026-08-26',source_record_id=a.RECORD+':934467',attachment_id='934467',source_url=a.META,attachment_url=a.url('934467'),publication_display_local=a.PUB,publication_display_timezone=None,document_origin='Eredeti',raw_pdf_sha256=d['raw_pdf_sha256'],raw_pdf_bytes=d['raw_pdf_bytes'],raw_metadata_sha256=d['raw_metadata_sha256'],raw_metadata_bytes=d['raw_metadata_bytes'],retrieved_at=d['retrieved_at'],source_vintage_available_from=d['retrieved_at'],source_payload_kind='transformed_factual_extract_from_retained_raw_layout_diagnostic',interpretation_recovery=dict(prior_artifact_id=ARTIFACT,diagnostic_sha256=DIAGNOSTIC_SHA,prior_receipt_sha256=RECEIPT_SHA,raw_pdf_redistributed=False,raw_pdf_parser_recovered=False,source_requests=0,prior_raw_parser_guard='Initial raw parser passed exact fund identity, metadata, cutoff, currency, rows/nominals and dated class checks before suffix witness failure; factual diagnostic independently checked against indexed original; no raw PDF reconstructed.'))
def recover(p,out):
 require(a.sha((p/'receipt.json').read_bytes())==RECEIPT_SHA,'prior receipt digest')
 dp=p/'diagnostic_934467.json';require(a.sha(dp.read_bytes())==DIAGNOSTIC_SHA,'prior diagnostic digest')
 r=json.loads((p/'receipt.json').read_text());require(r['source_requests']==3 and len(r['staged'])==1 and r['staged'][0]['attachment_id']=='934460' and len(r['failed'])==1 and r['failed'][0]['attachment_id']=='934467' and r['failed'][0]['raw_pdf_sha256']==RAW_SHA and r['failed'][0]['error']=='ValueError: conflicting date NAV witness missing','prior exact failure state')
 require(not out.exists(),'fresh output required')
 shutil.copytree(p,out)
 prior=r['staged'][0];pb=out/'staged'/prior['bundle'];require(a.sha((pb/'manifest.json').read_bytes())==prior['manifest_sha256'],'prior manifest changed')
 with patch.object(a,'get',side_effect=AssertionError('external source prohibited')):
  require(a.stage(json.loads((pb/'source.json').read_text()),out/'staged')==prior,'prior stage replay mismatch')
  d=json.loads(dp.read_text());f=recover_facts(d);new=a.stage(f,out/'staged');require(a.stage(f,out/'staged')==new,'new stage replay mismatch')
 r.update(prior_artifact_id=ARTIFACT,prior_source_requests=r['source_requests'],prior_failure=r['failed'],source_requests=0,failed=[],offline_recovery_source_requests=0,raw_pdf_parser_recovered=False,raw_vintage_unchanged=True,prior_manifest_unchanged=True,diagnostic_sha256=DIAGNOSTIC_SHA,diagnostic_independent_source_rows=46,section_iv_repeated_rows_not_added=58)
 r['staged'].append(new)
 shutil.copyfile(out/'receipt.json',out/'prior_receipt.json');(out/'receipt.json').write_bytes(a.enc(r))
 require(sum(x['counts']['positions'] for x in r['staged'])==48,'wrong position count')
 require(sum(x['counts']['quarantined'] for x in r['staged'])==48,'wrong quarantine count')
 require(all(x.read_bytes()==(p/'staged'/prior['bundle']/x.name).read_bytes() for x in pb.iterdir()),'prior bytes changed')
 require(not list(out.rglob('*.pdf')) and not list(out.rglob('*.html')),'raw payload forbidden')
 return r

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('prior',type=Path);p.add_argument('output',type=Path);args=p.parse_args();print(json.dumps(recover(args.prior,args.output),indent=2,ensure_ascii=False))
