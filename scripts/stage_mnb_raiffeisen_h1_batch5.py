#!/usr/bin/env python3
"""Fifth disjoint MNB OAM Raiffeisen mixed transferable-security table adapter.
Explicit conflicting source portfolio date held; direct fund-unit grain no lookthrough.
Section II uses the first trading day AFTER period cutoff. Never infer shares,
trades, underlying fund exposure, class/firm rollups, or cutoff-date holdings.
"""
import argparse, collections, json, re, subprocess, tempfile, time
from decimal import Decimal
from datetime import datetime, timezone
from pathlib import Path
from international_ownership_stage import finalized_bundle, stable_id, VisibleTextParser
from stage_mnb_amundi_h1 import sha, enc, pdf_text, valid_isin
SOURCE='mnb_raiffeisen_h1_fund_securities'
ROOT='https://kozzetetelek.mnb.hu'
RECORD='K430441/2026'
META=ROOT+'/kozzetetelek?viewid='+RECORD
HOME=ROOT+'/en/kezdooldal'
MANAGER='Raiffeisen Befektetési Alapkezelő Zrt.'
REG='11467058'
PUB='2026.08.26. 13:55:44'
LIMIT=4*1024*1024
REPORTS={"934460":{"fund":"Raiffeisen ESG Konzervatív Vegyes Alapok Alapja","report_title_name":"Raiffeisen ESG Konzervatív Vegyes Alapok Alapja","fund_registry":"1111-248","filename":"Raiffeisen_ESG_Konzervativ_Vegyes_Alapok_Alapja__2026H1.pdf","classes":{"A":"HUF","E":"EUR","F":"EUR","U":"USD"},"valuation_currency":"EUR","currency_label":"EUR","cutoff_nav_facts":{"2025.12.31":"6 447 440 €","2026.06.30.":"5 021 924 €"},"tables":{"2026-01-05":{"printed_date":"2026-01-05","actual_date":"2026-01-05","total":"6163419","weight":"95.53","rows":["RCM NHS IVTA EUR AT0000A20F02 51 885,00 6 163 419,15 95,53"],"nominals":["51 885,00"]},"2026-07-01":{"printed_date":"2026-07-01","actual_date":"2026-07-01","total":"4913266","weight":"98.05","rows":["RCM NHS IVTA EUR AT0000A20F02 39 955 4 913 266 98,05"],"nominals":["39 955"]}}},"934467":{"fund":"Raiffeisen Genezis Abszolút Hozamú Származtatott Alap","report_title_name":"Raiffeisen Genezis Abszolút Hozamú Származtatott Alap","fund_registry":"1111-908","filename":"Raiffeisen_Genezis_Abszolut_Hozamu_Szarmaztatott_Alap_2026H1.pdf","classes":{"I":"HUF"},"valuation_currency":"HUF","currency_label":"Ft","cutoff_nav_facts":{"2025.12.31.":"3 398 977 728 Ft","2026.06.30.":"3 510 473 413 Ft"},"tables":{"2026-01-05":{"printed_date":"2026-01-05","actual_date":"2026-01-05","total":"1925432516","weight":"56.63","rows":["BT 281207 EUR XS2724401588 100 000,00 41 490 622,00 1,22","COTEEN290315 USD US127097AK92 200 000,00 66 789 987,00 1,96","EMLC LN USD IE00BDS67326 6 810,00 153 326 013,00 4,51","EQT 300601 USD US26884LBB45 200 000,00 72 843 425,00 2,14","EUUN 351212 EUR EU000A4D8KD2 150 000,00 58 826 242,00 1,73","EXIM 290516 EUR XS2719137965 400 000,00 171 211 021,00 5,04","LQDA LN USD IE00BYXYYJ35 72 730,00 151 222 181,00 4,45","MFB202910/1 HUF HU0000361035 230 000 000,00 215 622 700,00 6,34","MNB260108 HUF HU0000626924 330 000 000,00 329 914 200,00 9,70","MVMEN 270912 HUF HU0000365705 50 000 000,00 50 777 850,00 1,49","MVMEN 281003 HUF HU0000365770 50 000 000,00 50 643 150,00 1,49","OTP 280612 EUR XS2838495542 300 000,00 121 369 551,00 3,57","POLA360825 PLN PL0000117024 1 700 000,00 153 311 784,00 4,51","RAIFF300523 EUR XS2822443656 100 000,00 41 566 122,00 1,22","ROM300916USD USD XS3114901336 200 000,00 70 185 390,00 2,06","USTRE 320115 USD US91282CDX65 500 000,00 176 332 278,00 5,19"],"nominals":["100 000,00","200 000,00","6 810,00","200 000,00","150 000,00","400 000,00","72 730,00","230 000 000,00","330 000 000,00","50 000 000,00","50 000 000,00","300 000,00","1 700 000,00","100 000,00","200 000,00","500 000,00"]},"undated_table_2":{"printed_date":"2026-01-05","actual_date":None,"total":"2743835359","weight":"78.18","rows":["BT 281207 EUR XS2724401588 100 000 38 831 037 1,11","COTEEN290315 USD US127097AK92 200 000 62 656 171 1,79","EMLC LN USD IE00BDS67326 6 810 147 642 610 4,21","EQT 300601 USD US26884LBB45 200 000 67 669 103 1,93","EUUN 351212 EUR EU000A4D8KD2 150 000 55 012 654 1,57","EXIM 290516 EUR XS2719137965 400 000 152 333 776 4,34","KFW 360104 EUR DE000A460C98 400 000 143 191 381 4,08","LQDA LN USD IE00BYXYYJ35 72 730 144 343 165 4,11","MEX 360516 EUR XS3265540909 200 000 72 741 295 2,07","MFB202910/1 HUF HU0000361035 230 000 000 230 749 110 6,57","MFB203002/1 HUF HU0000366323 50 000 000 52 749 200 1,50","MFB300627 EUR XS3081701362 120 000 43 845 792 1,25","MFBEU290628 EUR HU0000366422 50 000 17 673 377 0,50","MFBEU300327 EUR HU0000366398 100 000 35 453 766 1,01","MNB260702 HUF HU0000627195 340 000 000 340 000 000 9,69","MVMEN 270912 HUF HU0000365705 50 000 000 52 973 600 1,51","MVMEN 281003 HUF HU0000365770 50 000 000 53 526 900 1,53","OTP 280612 EUR XS2838495542 300 000 108 282 403 3,09","OTP 320203 EUR XS3281761901 200 000 71 543 924 2,04","OTP 350730 USD XS2988670878 200 000 67 144 414 1,91","POLA360825 PLN PL0000117024 1 700 000 145 034 903 4,13","RAIFF300523 EUR XS2822443656 100 000 37 010 874 1,05","REPHUN330526 EUR XS3269554690 300 000 110 281 583 3,14","REPHUN380325 EUR XS3269555234 200 000 76 347 680 2,18","ROM300916USD USD XS3114901336 200 000 63 640 796 1,81","ROM360704 USD XS3307981491 200 000 60 854 815 1,73","ROMGAZ291007 EUR XS2914558593 120 000 44 967 523 1,28","TUR360317 USD US900123AY60 150 000 47 416 961 1,35","USTRE 320115 USD US91282CDX65 500 000 169 357 701 4,83","WINGHOLD29/I EUR HU0000366281 85 000 30 558 845 0,87"],"nominals":["100 000","200 000","6 810","200 000","150 000","400 000","400 000","72 730","200 000","230 000 000","50 000 000","120 000","50 000","100 000","340 000 000","50 000 000","50 000 000","300 000","200 000","200 000","1 700 000","100 000","300 000","200 000","200 000","200 000","120 000","150 000","500 000","85 000"]}}}}
def url(a):return ROOT+'/downloadkozzetetel?did='+RECORD+'&id='+a
def get(u):
 if u not in {META,*map(url,REPORTS)}:raise ValueError('URL not allowlisted')
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/'source'
  q=subprocess.run(['curl','--silent','--show-error','--max-time','40','--max-filesize',str(LIMIT),'--retry','1','--retry-delay','2','--retry-max-time','60','--write-out','%{http_code}','--output',str(p),u],capture_output=True,text=True,timeout=100)
  if q.returncode or q.stdout.strip()!='200':raise ValueError('source request failed '+q.stdout.strip())
  b=p.read_bytes()
  if not 0<len(b)<=LIMIT:raise ValueError('source missing/oversized')
  return b,datetime.now(timezone.utc).isoformat()
def compact(t):return ' '.join(t.replace('\u00a0',' ').replace('\u202f',' ').split())
def parse_meta(raw):
 s=raw.decode('utf-8','strict');p=VisibleTextParser();p.feed(s);f=compact(' '.join(p.values))
 if not all(x in f for x in (RECORD,REG,'Raiffeisen','2026 féléves jelentések','Eredeti',PUB)):raise ValueError('metadata identity or original/publication mismatch')
 for a,r in REPORTS.items():
  if a not in s or r['filename'] not in f:raise ValueError('attachment mismatch '+a)
 names=set(re.findall(r'Raiffeisen_[^\s<>]+_2026H1\.pdf',f))
 if len(names)!=17:raise ValueError('catalogue report denominator mismatch '+str(len(names)))
 return PUB
def number(s):return Decimal(s.replace(' ','').replace(',','.'))
def canon(n):return format(n,'f')
ID=r'[A-Z]{2}[A-Z0-9]{9}[0-9]'
AMT=r'[0-9]+(?: [0-9]{3})*(?:,[0-9]+)?'
ROW=re.compile(r'^\s*(.+?)\s+([A-Z]{3})\s+('+ID+r')\s+('+AMT+r')\s{2,}('+AMT+r')\s{2,}([0-9]+,[0-9]+)\s*$')
def parse_table(table,spec):
 rows=[];observed=[]
 for line in table.splitlines():
  if not re.search(r'\b'+ID+r'\b',line):continue
  m=ROW.fullmatch(line)
  if not m:raise ValueError('unrecognized numeric layout '+compact(line)[:180])
  name,ccy,isin,n,v,w=m.groups()
  observed.append(compact(line))
  rows.append(dict(reported_security_name=compact(name),reported_isin=isin,isin_checksum_valid=valid_isin(isin),reported_instrument_currency=ccy,reported_nominal_amount=canon(number(n)),reported_value_amount=canon(number(v)),reported_portfolio_weight_pct=canon(number(w))))
 if [x['reported_nominal_amount'] for x in rows]!=[canon(number(x)) for x in spec['nominals']]:raise ValueError('independent nominal split mismatch')
 if observed!=spec['rows']:raise ValueError('independent indexed row comparison mismatch '+str(len(rows))+' expected '+str(len(spec['rows'])))
 total=sum(Decimal(x['reported_value_amount']) for x in rows)
 if abs(total-Decimal(spec['total']))>len(rows):raise ValueError('security total mismatch')
 return rows,canon(total)
def parse_text(a,txt):
 r=REPORTS[a];txt=txt.replace('\u00a0',' ').replace('\u202f',' ');flat=compact(txt)
 if not all(x in flat for x in (r['fund'],r['report_title_name'],r['fund_registry'],MANAGER,'2026.06.30','FORDULÓNAPOT KÖVETŐ ELSŐ KERESKEDÉSI NAPON')):raise ValueError('identity or dates/next trading day basis mismatch')
 for date,fact in r['cutoff_nav_facts'].items():
  if not any(date in compact(line) and fact in compact(line) for line in txt.splitlines()):raise ValueError('cutoff NAV identity missing '+date)
 iv=re.split(r'IV\.\s+A befektetési alap összetétele',txt,maxsplit=1)[1]
 iv=re.split(r'V\.\s+',iv,maxsplit=1)[0]
 if not re.search(r'Nagyságrend:\s*'+re.escape(r['currency_label'])+r'\b',iv):raise ValueError('explicit Section IV denomination absent')
 section=re.split(r'II\.\s+Vagyonkimutatás',txt,maxsplit=1)[1]
 section,iii=re.split(r'III\.\s+A forgalomban',section,maxsplit=1)
 iii=re.split(r'IV\.\s+A befektetési alap összetétele',iii,maxsplit=1)[0]
 heading=r'BEFEKTETÉSI\s+ALAP\s+NETTÓ\s+ESZKÖZÉRTÉKE\s+FORDULÓNAPOT\s+KÖVETŐ\s+ELSŐ\s+KERESKEDÉSI\s+NAPON\*?'
 scopes=re.split(heading,section)[1:]
 if len(scopes)!=2:raise ValueError('exact two Section II headings required')
 tables={};series_tables={k:[] for k in r['classes']}
 for (key,spec),scoped in zip(r['tables'].items(),scopes):
  literal=spec['printed_date'].replace('-','.')
  if not re.match(r'\s*'+re.escape(literal)+r'\.?(?:\s|$)',scoped):raise ValueError('table printed date changed '+key)
  part=re.split(r'Banki egyenlegek',scoped,maxsplit=1)[0]
  if not all(x in part for x in ('ISIN','Névérték','Eszköz érték')):raise ValueError('table headers missing')
  totalfmt=f"{int(spec['total']):,}".replace(',',' ')
  if totalfmt+' '+spec['weight'].replace('.',',') not in compact(part):raise ValueError('reported securities subtotal/weight missing')
  rows,total=parse_table(part,spec)
  for row in rows:
   if a=='934460':
    if row['reported_isin']!='AT0000A20F02' or 'Raiffeisen Nachhaltigkeit Solide' not in flat:raise ValueError('underlying fund-unit evidence absent')
    row['reported_security_kind']='reported_fund_unit';row['reported_underlying_fund_name']='Raiffeisen Nachhaltigkeit Solide'
   else:row['reported_security_kind']='mixed_transferable_security_type_not_independently_resolved'
  cut=compact(scoped)
  for k,v in r['classes'].items():
   m=re.search(r'\b'+re.escape(k)+r' sorozat\s+Nettó eszközérték\s+[\d ,]+\s+'+v+r'\b',cut)
   if not m:raise ValueError('dated source class/currency missing '+k+' '+key)
   series_tables[k].append(dict(table_key=key,printed_date=spec['printed_date'],verified_as_of_date=spec['actual_date']))
  tables[key]=dict(rows=rows,printed_date=spec['printed_date'],portfolio_as_of_date=spec['actual_date'],reported_date_basis='first_trading_day_after_cutoff' if spec['actual_date'] else 'printed_date_conflicts_with_section_iii_dated_nav; unresolved',reported_subtotal=spec['total'],reported_weight_pct=spec['weight'],computed_value_sum=total,rounding_residual_reported_subtotal_less_source_rows=canon(Decimal(spec['total'])-Decimal(total)))
 classes=[dict(reported_series=k,reported_currency=v,reported_isin=None,reported_table_refs=series_tables[k],reported_table_dates=[x['verified_as_of_date'] for x in series_tables[k] if x['verified_as_of_date']]) for k,v in r['classes'].items()]
 date_conflict=None;class_note=None
 if a=='934467':
  # Second physical Section II table repeats Jan 5 despite Section III July 1 NAV and Section IV repeated security lines.
  if not re.search(r'Portfolió összesített nettó eszközértéke 2026\.07\.01-(?:j)?én\s+3 509 709 269',compact(iii)) or 'Nettó eszközérték 3 509 709 269 HUF' not in compact(scopes[1]):raise ValueError('conflicting date NAV witness missing')
  expected=set(r['tables']['undated_table_2']['rows'])
  iv_rows=set(compact(line) for line in iv.splitlines() if re.search(r'\b'+ID+r'\b',line))
  if iv_rows!=expected:raise ValueError('Section IV repeated security set differs')
  date_conflict=dict(table_key='undated_table_2',printed_date='2026-01-05',separate_section_iii_nav_date='2026-07-01',separate_section_iii_nav_huf='3509709269',section_ii_class_nav_huf='3509709269',section_iv_repeat_distinct_security_lines=len(iv_rows),portfolio_as_of_date=None,reason='January 5 heading duplicated; July 1 NAV corroborates candidate but no unambiguous security table date; no inferred as-of.')
 if a=='934460':
  if 'Raiffeisen Nemzetközi Kötvény Alapok Alapja U sorozat' not in compact(iv):raise ValueError('source Section IV U label mismatch witness absent')
  class_note='Section IV U class label names a different fund; Section II class headings identify actual fund and currencies; no U alias/parent inferred. Strategy mentions 3 underlying ISINs but only AT0000A20F02 occurs in Section II.'
 return dict(reported_fund_name=r['fund'],reported_fund_title_name=r['report_title_name'],reported_fund_registry_id=r['fund_registry'],reported_manager_name=MANAGER,reported_manager_registry_id=REG,reported_unit_share_classes=classes,reported_fund_valuation_currency=r['valuation_currency'],reported_section_iv_currency_label=r['currency_label'],reported_section_i_aggregate_nav_currency=r['valuation_currency'],valuation_currency_evidence='Section IV denomination and Section I cutoff NAV corroborate fund valuation currency; not native instrument currency.',reported_cutoff_nav_facts=r['cutoff_nav_facts'],reported_date_conflict=date_conflict,reported_class_label_note=class_note,tables=tables,source_report_period_end='2026-06-30',reported_date_basis='per_section_ii_table_date; conflicts unresolved',source_document_publication_date='2026-08-26')
def parsed(a,meta,pdf,at):
 return dict(**parse_text(a,pdf_text(pdf)),source_record_id=RECORD+':'+a,attachment_id=a,source_url=META,attachment_url=url(a),publication_display_local=parse_meta(meta),publication_display_timezone=None,document_origin='Eredeti',raw_pdf_sha256=sha(pdf),raw_pdf_bytes=len(pdf),raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta),retrieved_at=at,source_vintage_available_from=at,source_payload_kind='transformed_redacted_factual_extract')
def stage(f,root):
 payload=enc(f);key=f['source_record_id'];sid=stable_id('source',SOURCE,key,f['raw_pdf_sha256'],f['raw_metadata_sha256']);fund=stable_id('reported-fund',SOURCE,f['reported_fund_registry_id']);manager=stable_id('reported-manager',SOURCE,REG)
 cov='complete_reported_section_ii_transferable_security_lines_only_date_conflict_held_not_cutoff_shares_or_lookthrough'
 dates=sorted(f['tables']); common=dict(source_document_id=sid,source=SOURCE,source_document_publication_date=f['source_document_publication_date'],original_public_filing_date=None,latest_position_specific_amendment_date=None,source_vintage_available_from=f['source_vintage_available_from'],frequency='semiannual',coverage_type=cov)
 doc=dict(**common,jurisdiction='HU',source_url=META,attachment_url=f['attachment_url'],source_record_id=key,source_sha256=sha(payload),raw_source_sha256=f['raw_pdf_sha256'],raw_source_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],source_payload_kind=f['source_payload_kind'],attribution='Raiffeisen fund original report via Magyar Nemzeti Bank OAM; transformed factual extraction',license_url=HOME,license_status='conditional factual extraction; accuracy and transformation disclosure; no framing or raw redistribution',source_frequency='semiannual',portfolio_as_of_date=None,reported_portfolio_dates=sorted({t['portfolio_as_of_date'] for t in f['tables'].values() if t['portfolio_as_of_date']}),reported_source_table_dates=[dict(table_key=k,printed_date=f['tables'][k]['printed_date'],actual_date=f['tables'][k]['portfolio_as_of_date']) for k in dates],reported_date_conflict=f['reported_date_conflict'],reported_class_label_note=f['reported_class_label_note'],source_report_period_end=f['source_report_period_end'],reported_date_basis=f['reported_date_basis'],source_document_publication_display=f['publication_display_local'],source_document_publication_display_timezone=None,source_document_origin=f['document_origin'],retrieved_at=f['retrieved_at'],source_security_row_denominator=sum(len(t['rows']) for t in f['tables'].values()),valuation_currency_evidence=f['valuation_currency_evidence'],reported_section_iv_currency_label=f['reported_section_iv_currency_label'],reported_section_i_aggregate_nav_currency=f['reported_section_i_aggregate_nav_currency'],reported_cutoff_nav_facts=f['reported_cutoff_nav_facts'],valuation_currency=f['reported_fund_valuation_currency'])
 ents=[dict(entity_id=fund,reported_name=f['reported_fund_name'],reported_fund_registry_id=f['reported_fund_registry_id'],entity_type='fund_portfolio_not_share_class',reported_report_title_name=f['reported_fund_title_name'],source_document_id=sid,reported_manager_id=manager,reported_unit_share_classes=f['reported_unit_share_classes'],canonical_entity_id=None,ultimate_parent_id=None),dict(entity_id=manager,reported_name=MANAGER,reported_manager_registry_id=REG,entity_type='reported_fund_manager_not_owner',source_document_id=sid,canonical_entity_id=None,ultimate_parent_id=None)]
 secs=[];pos=[];hold=[];counts={}
 for date in dates:
  tab=f['tables'][date];duplicates=collections.Counter(x['reported_isin'] for x in tab['rows']);counts[date]=dict(rows=len(tab['rows']),duplicate_groups=sum(v>1 for v in duplicates.values()),duplicate_lines=sum(v for v in duplicates.values() if v>1),printed_date=tab['printed_date'],portfolio_as_of_date=tab['portfolio_as_of_date'],reported_subtotal=tab['reported_subtotal'],computed_value_sum=tab['computed_value_sum'],rounding_residual=tab['rounding_residual_reported_subtotal_less_source_rows'],valuation_currency=f['reported_fund_valuation_currency'])
  for i,row in enumerate(tab['rows'],1):
   sec=stable_id('reported-isin',row['reported_isin']) if row['isin_checksum_valid'] else stable_id('unresolved-reported-security',sid,date,str(i))
   secs.append(dict(security_id=sec,reported_name=row['reported_security_name'],reported_isin=row['reported_isin'],isin_checksum_valid=row['isin_checksum_valid'],source_document_id=sid,canonical_security_id=None))
   pid=stable_id('position-observation',sid,fund,date,str(i));duplicate=duplicates[row['reported_isin']]>1
   pos.append(dict(**common,position_id=pid,source_record_id=f'{key}:{date}:{i}',holder_observation_id=fund,holder_type='fund',reported_fund_name=f['reported_fund_name'],reported_manager_id=manager,security_id=sec,**row,portfolio_as_of_date=tab['portfolio_as_of_date'],source_table_key=date,reported_portfolio_date_display=tab['printed_date'],source_report_period_end=f['source_report_period_end'],reported_date_basis=tab['reported_date_basis'],trade_date=None,shares=None,native_currency=row['reported_instrument_currency'],valuation_currency=f['reported_fund_valuation_currency'],market_value=None,ownership_percentage=None,ownership_denominator_shares=None,ultimate_parent_id=None,aggregation_eligibility='withheld_duplicate_nominal_value_fund_level_no_rollup_or_lookthrough',source_duplicate_isin=duplicate))
   if tab['portfolio_as_of_date'] is None:reason='source_portfolio_as_of_date_conflict_no_temporal_assignment'
   elif not row['isin_checksum_valid']:reason='source_isin_checksum_failed'
   elif duplicate:reason='duplicate_reported_isin_distinct_source_lines_no_additive_rollup'
   elif row['reported_security_kind']=='reported_fund_unit':reason='reported_fund_unit_no_lookthrough_no_rollup'
   else:reason='mixed_transferable_security_nominal_not_shares_no_parent_no_lookthrough'
   hold.append(dict(source_document_id=sid,position_id=pid,reason=reason))
 b=finalized_bundle(root,SOURCE,payload,'.json',doc,pos,ents,secs,hold,f['retrieved_at']);m=json.loads((b/'manifest.json').read_text())
 for name,raw in {'source.json':payload,'source_documents.jsonl':enc(doc),'positions.jsonl':b''.join(map(enc,pos)),'entities.jsonl':b''.join(map(enc,ents)),'securities.jsonl':b''.join(map(enc,secs)),'quarantine.jsonl':b''.join(map(enc,hold))}.items():
  if (b/name).read_bytes()!=raw or m['files'][name]['sha256']!=sha(raw):raise ValueError('immutable stage mismatch')
 return dict(source_record_id=key,attachment_id=f['attachment_id'],bundle=str(b.relative_to(root)),manifest_sha256=sha((b/'manifest.json').read_bytes()),counts=m['counts'],date_counts=counts,raw_pdf_sha256=f['raw_pdf_sha256'],raw_pdf_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'])
def batch(root):
 root.mkdir(parents=True,exist_ok=True);p=root/'receipt.json'
 if p.exists():
  receipt=json.loads(p.read_text())
  for s in receipt['staged']:
   f=json.loads((root/'staged'/s['bundle']/'source.json').read_text())
   if stage(f,root/'staged')!=s:raise ValueError('offline replay mismatch')
  return receipt
 r=dict(source=SOURCE,selected_documents=2,catalogue_report_links=17,selected_table_denominator=4,source_requests=0,maximum_network_attempts=6,canonical_eligible=0,canonical_merge_performed=False,raw_payload_redistributed=False,market_denominator=None,license_url=HOME,staged=[],failed=[]);start=time.monotonic();meta=None
 try:
  r['source_requests']+=1;meta,_=get(META);r.update(raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta));parse_meta(meta)
 except Exception as e:r['failed'].append(dict(source='metadata',error=type(e).__name__+': '+str(e)[:240]));meta=None
 if meta is not None:
  for a in REPORTS:
   digests={}
   try:
    time.sleep(1);r['source_requests']+=1;pdf,at=get(url(a));digests=dict(raw_pdf_sha256=sha(pdf),raw_pdf_bytes=len(pdf))
    try:
     f=parsed(a,meta,pdf,at)
    except Exception:
     # Bounded layout diagnostics, factual security lines/dated class and denomination markers only.
     txt=pdf_text(pdf);facts=[]
     for line in txt.splitlines():
      if re.search(r'\b'+ID+r'\b',line) or re.search(r'202[56]\.\d{2}\.\d{2}|Nagyságrend:|\b[A-Z]{1,2} sorozat\b|^\s*Nettó eszközérték\s+\d|FORDULÓNAPOT KÖVETŐ|Átruházható értékpapírok|Portfolió összesített nettó eszközértéke',line):
       facts.append(line.strip()[:220])
     (root/f'diagnostic_{a}.json').write_bytes(enc(dict(kind='bounded_factual_security_layout_diagnostic',raw_pdf_sha256=digests['raw_pdf_sha256'],raw_pdf_bytes=digests['raw_pdf_bytes'],raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta),retrieved_at=at,lines=facts[:280])))
     raise
    r['staged'].append(stage(f,root/'staged'))
   except Exception as e:r['failed'].append(dict(attachment_id=a,error=type(e).__name__+': '+str(e)[:240],**digests))
   r['elapsed_seconds']=round(time.monotonic()-start,3);p.write_bytes(enc(r))
 r['elapsed_seconds']=round(time.monotonic()-start,3);p.write_bytes(enc(r));return r
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=batch(a.output);print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(2 if r['failed'] or len(r['staged'])!=2 else 0)
