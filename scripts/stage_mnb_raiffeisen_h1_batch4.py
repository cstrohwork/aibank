#!/usr/bin/env python3
"""Fourth disjoint MNB OAM Raiffeisen mixed transferable-security table adapter.
Explicit conflicting valuation currency held; named fund-unit grain and no lookthrough.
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
REPORTS={"934462":{"fund":"Raiffeisen ESG Rövid Kötvény Alapok Alapja","report_title_name":"Raiffeisen ESG Rövid Kötvény Alapok Alapja","fund_registry":"1111-868","filename":"Raiffeisen_ESG_Rovid_Kotveny_Alapok_Alapja__2026H1.pdf","classes":{"A":"HUF","E":"EUR","U":"USD"},"valuation_currency":None,"currency_label":"EUR","cutoff_nav_facts":{"2025.12.31.":"12 372 894 608 Ft","2026.06.30.":"10 655 159 137 Ft"},"tables":{"2026-01-05":{"total":"11829530412","weight":"95.54","rows":["RCM NCHLT BO EUR AT0000A31LJ8 279 903,00 11 829 530 412,00 95,54"]},"2026-07-01":{"total":"10188094392","weight":"95.54","rows":["RCM NCHLT BO EUR AT0000A31LJ8 259 353,00 10 188 094 392,00 95,54"]}}},"934465":{"fund":"Raiffeisen Euró Prémium Rövid Kötvény Alap","report_title_name":"Raiffeisen Euró Prémium Rövid Kötvény Alap","fund_registry":"1111-372","filename":"Raiffeisen_Euro_Premium_Rovid_Kotveny_Alap_2026H1.pdf","classes":{},"valuation_currency":"EUR","currency_label":"EUR","cutoff_nav_facts":{"2025.12.31":"268 065 288 €","2026.06.30.":"287 922 278 €"},"tables":{"2026-01-05":{"total":"265330845","weight":"98.81","rows":["BCR 270519 EUR AT0000A34CN3 1 500 000 1 603 361 0,60","BT 270427 EUR XS2616733981 1 000 000 1 082 107 0,40","BT 281207 EUR XS2724401588 461 000 496 294 0,18","EU 260109 EUR EU000A3L7AT2 28 000 000 27 993 840 10,42","EU 260306 EUR EU000A4D7LB6 20 000 000 19 933 400 7,42","EU 260508 EUR EU000A4EAKP3 15 000 000 14 897 250 5,55","EU 260605 EUR EU000A4EB337 25 000 000 24 789 000 9,23","EXIM 290516 EUR XS2719137965 14 450 000 16 048 257 5,98","FRA 260114 EUR FR0128983980 12 000 000 11 992 200 4,47","FRA 260506 EUR FR0129287282 20 000 000 19 859 800 7,40","MFBEU270629 EUR HU0000362934 8 000 000 8 523 760 3,17","MOL271008 EUR XS2232045463 2 100 000 2 060 012 0,77","NOVAKR280403 EUR XS2793675534 400 000 424 187 0,16","OTP 271005 EUR XS2698603326 1 000 000 1 041 258 0,39","OTP 280612 EUR XS2838495542 11 065 000 11 615 240 4,33","OTP 290131 EUR XS2754491640 3 250 000 3 526 861 1,31","RAIFF300523 EUR XS2822443656 1 100 000 1 186 371 0,44","RBICRO 2706 EUR XS2630490394 3 500 000 3 739 649 1,39","REPAUS260129 EUR AT0000A3MUB5 12 000 000 11 982 840 4,46","REPAUS260326 EUR AT0000A3MUC3 12 000 000 11 949 720 4,45","REPAUS260430 EUR AT0000A3PPH5 22 000 000 21 859 200 8,14","REPHUN260428 EUR XS2161992198 5 000 000 5 025 535 1,87","REPHUN270222 EUR XS2558594391 11 000 000 11 823 075 4,40","REPHUN280921 EUR XS2386583145 28 428 000 26 403 159 9,83","REPHUN290725 EUR XS2753429047 4 300 000 4 491 707 1,67","WINGHOLD27/I EUR HU0000363734 900 000 982 763 0,37"]},"2026-07-01":{"total":"263810025","weight":"91.70","rows":["BT 281207 EUR XS2724401588 461 000 504 186 0,18","BT 300930 EUR XS2908597433 1 000 000 1 061 203 0,37","BT 320527 EUR XS3348713390 3 000 000 3 022 485 1,05","EU 260904 EUR EU000A4EF4A1 22 000 000 21 910 680 7,62","EU 261106 EUR EU000A4EJ3Q5 17 000 000 16 859 920 5,86","EU 270604 EUR EU000A4EVJR7 32 000 000 31 256 000 10,86","EXIM 290516 EUR XS2719137965 14 450 000 15 499 388 5,39","FRA 260729 EUR FR0129437549 20 000 000 19 966 000 6,94","FRA 261118 EUR FR0129570596 20 000 000 19 814 200 6,89","MFBEU270401 EUR HU0000366471 10 000 000 10 013 960 3,48","MFBEU270629 EUR HU0000362934 8 000 000 8 174 488 2,84","MFBEU290628 EUR HU0000366422 750 000 746 657 0,26","MFBEU300327 EUR HU0000366398 3 000 000 2 995 671 1,04","MOL271008 EUR XS2232045463 2 100 000 2 076 379 0,72","MVMEN 271118 EUR XS2407028435 8 967 000 8 716 498 3,03","NOVAKR280403 EUR XS2793675534 400 000 409 329 0,14","OTP 271005 EUR XS2698603326 1 000 000 1 053 290 0,37","OTP 280612 EUR XS2838495542 11 065 000 11 248 602 3,91","OTP 290131 EUR XS2754491640 3 250 000 3 401 889 1,18","OTP 301016 EUR XS2917468618 650 000 681 571 0,24","OTP 320203 EUR XS3281761901 2 000 000 2 015 038 0,70","RAIFF300523 EUR XS2822443656 1 100 000 1 146 654 0,40","REPAUS260730 EUR AT0000A3QTP8 12 000 000 11 979 480 4,16","REPAUS261029 EUR AT0000A3TF04 20 000 000 19 846 400 6,90","REPHUN270222 EUR XS2558594391 11 000 000 11 353 001 3,95","REPHUN280921 EUR XS2386583145 28 428 000 26 673 680 9,27","REPHUN290725 EUR XS2753429047 4 300 000 4 566 686 1,59","REPHUN301118 EUR XS2259191273 6 000 000 5 363 292 1,86","REPHUN330526 EUR XS3269554690 500 000 517 681 0,18","WINGHOLD27/I EUR HU0000363734 900 000 935 718 0,33"]}}}}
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
 if observed!=spec['rows']:raise ValueError('independent indexed row comparison mismatch '+str(len(rows))+' expected '+str(len(spec['rows'])))
 total=sum(Decimal(x['reported_value_amount']) for x in rows)
 if abs(total-Decimal(spec['total']))>len(rows):raise ValueError('security total mismatch')
 return rows,canon(total)
def parse_text(a,txt):
 r=REPORTS[a];txt=txt.replace('\u00a0',' ').replace('\u202f',' ');flat=compact(txt)
 if not all(x in flat for x in (r['fund'],r['report_title_name'],r['fund_registry'],MANAGER,'2026.06.30','FORDULÓNAPOT KÖVETŐ ELSŐ KERESKEDÉSI NAPON')):raise ValueError('identity or dates/next trading day basis mismatch')
 for date,fact in r['cutoff_nav_facts'].items():
  if not any(date in compact(line) and fact in compact(line) for line in txt.splitlines()):raise ValueError('cutoff NAV source identity missing '+date)
 iv=re.split(r'IV\.\s+A befektetési alap összetétele',txt,maxsplit=1)[1]
 iv=re.split(r'V\.\s+',iv,maxsplit=1)[0]
 if not re.search(r'Nagyságrend:\s*'+re.escape(r['currency_label'])+r'\b',iv):raise ValueError('explicit Section IV denomination absent')
 section=re.split(r'II\.\s+Vagyonkimutatás',txt,maxsplit=1)[1]
 section=re.split(r'III\.\s+A forgalomban',section,maxsplit=1)[0]
 tables={};series_dates={k:[] for k in r['classes']}
 dates=list(r['tables'])
 for j,(date,spec) in enumerate(r['tables'].items()):
  literal=date.replace('-','.')+'.'
  scoped=section.split(literal,1)[1]
  if j+1<len(dates):scoped=scoped.split(dates[j+1].replace('-','.')+'.',1)[0]
  part=re.split(r'Banki egyenlegek',scoped,maxsplit=1)[0]
  if not all(x in part for x in ('ISIN','Névérték','Eszköz érték')):raise ValueError('table headers missing')
  totalfmt=f"{int(spec['total']):,}".replace(',',' ')
  if totalfmt not in compact(part):raise ValueError('reported securities subtotal missing')
  rows,total=parse_table(part,spec)
  for row in rows:
   if a=='934462':
    if row['reported_isin']!='AT0000A31LJ8' or 'Raiffeisen Nachhaltigkeit ShortTerm' not in flat:raise ValueError('underlying fund-unit evidence absent')
    row['reported_security_kind']='reported_fund_unit'
    row['reported_underlying_fund_name']='Raiffeisen Nachhaltigkeit ShortTerm'
   else:row['reported_security_kind']='mixed_transferable_security_type_not_independently_resolved'
  # Check actual class headings in each table tail, not an assumed class portfolio.
  cut=compact(scoped)
  for k,v in r['classes'].items():
   m=re.search(r'\b'+re.escape(k)+r' sorozat\s+Nettó eszközérték\s+[\d ,]+\s+'+v+r'\b',cut)
   if m:series_dates[k].append(date)
   else:raise ValueError('dated source class/currency missing '+k+' '+date)
  tables[date]=dict(rows=rows,reported_subtotal=spec['total'],reported_weight_pct=spec['weight'],computed_value_sum=total,rounding_residual_reported_subtotal_less_source_rows=canon(Decimal(spec['total'])-Decimal(total)))
  if a=='934465' and not re.search(r'Nettó eszközérték EUR\s+[\d ]+\s+EUR',cut):raise ValueError('unlabelled fund EUR NAV missing')
 classes=[dict(reported_series=k,reported_currency=v,reported_isin=None,reported_table_dates=series_dates[k]) for k,v in r['classes'].items()]
 if a=='934462' and not ('Raiffeisen Nachhaltigkeit ShortTerm' in flat and 'AT0000A31LJ8' in flat):raise ValueError('fund-unit name or ISIN missing')
 return dict(reported_fund_name=r['fund'],reported_fund_title_name=r['report_title_name'],reported_fund_registry_id=r['fund_registry'],reported_manager_name=MANAGER,reported_manager_registry_id=REG,reported_unit_share_classes=classes,reported_fund_valuation_currency=r['valuation_currency'],reported_section_iv_currency_label=r['currency_label'],reported_section_i_aggregate_nav_currency=('HUF' if a=='934462' else 'EUR'),valuation_currency_evidence=('Conflicting source denominations: Section IV EUR label but Section I aggregate cutoff NAV denominated HUF and Section II amount/percentage scale; valuation currency unresolved, no value aggregation.' if a=='934462' else 'Section IV EUR label and Section I EUR aggregate cutoff NAV corroborate portfolio denomination; no cutoff positions inferred.'),reported_cutoff_nav_facts=r['cutoff_nav_facts'],tables=tables,source_report_period_end='2026-06-30',reported_date_basis='first_trading_day_after_cutoff',source_document_publication_date='2026-08-26')
def parsed(a,meta,pdf,at):
 return dict(**parse_text(a,pdf_text(pdf)),source_record_id=RECORD+':'+a,attachment_id=a,source_url=META,attachment_url=url(a),publication_display_local=parse_meta(meta),publication_display_timezone=None,document_origin='Eredeti',raw_pdf_sha256=sha(pdf),raw_pdf_bytes=len(pdf),raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta),retrieved_at=at,source_vintage_available_from=at,source_payload_kind='transformed_redacted_factual_extract')
def stage(f,root):
 payload=enc(f);key=f['source_record_id'];sid=stable_id('source',SOURCE,key,f['raw_pdf_sha256'],f['raw_metadata_sha256']);fund=stable_id('reported-fund',SOURCE,f['reported_fund_registry_id']);manager=stable_id('reported-manager',SOURCE,REG)
 cov='complete_reported_next_trading_day_transferable_security_lines_only_not_cutoff_shares_or_lookthrough'
 dates=sorted(f['tables']); common=dict(source_document_id=sid,source=SOURCE,source_document_publication_date=f['source_document_publication_date'],original_public_filing_date=None,latest_position_specific_amendment_date=None,source_vintage_available_from=f['source_vintage_available_from'],frequency='semiannual',coverage_type=cov)
 doc=dict(**common,jurisdiction='HU',source_url=META,attachment_url=f['attachment_url'],source_record_id=key,source_sha256=sha(payload),raw_source_sha256=f['raw_pdf_sha256'],raw_source_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],source_payload_kind=f['source_payload_kind'],attribution='Raiffeisen fund original report via Magyar Nemzeti Bank OAM; transformed factual extraction',license_url=HOME,license_status='conditional factual extraction; accuracy and transformation disclosure; no framing or raw redistribution',source_frequency='semiannual',portfolio_as_of_date=None,reported_portfolio_dates=dates,source_report_period_end=f['source_report_period_end'],reported_date_basis=f['reported_date_basis'],source_document_publication_display=f['publication_display_local'],source_document_publication_display_timezone=None,source_document_origin=f['document_origin'],retrieved_at=f['retrieved_at'],source_security_row_denominator=sum(len(t['rows']) for t in f['tables'].values()),valuation_currency_evidence=f['valuation_currency_evidence'],reported_section_iv_currency_label=f['reported_section_iv_currency_label'],reported_section_i_aggregate_nav_currency=f['reported_section_i_aggregate_nav_currency'],reported_cutoff_nav_facts=f['reported_cutoff_nav_facts'],valuation_currency=f['reported_fund_valuation_currency'])
 ents=[dict(entity_id=fund,reported_name=f['reported_fund_name'],reported_fund_registry_id=f['reported_fund_registry_id'],entity_type='fund_portfolio_not_share_class',reported_report_title_name=f['reported_fund_title_name'],source_document_id=sid,reported_manager_id=manager,reported_unit_share_classes=f['reported_unit_share_classes'],canonical_entity_id=None,ultimate_parent_id=None),dict(entity_id=manager,reported_name=MANAGER,reported_manager_registry_id=REG,entity_type='reported_fund_manager_not_owner',source_document_id=sid,canonical_entity_id=None,ultimate_parent_id=None)]
 secs=[];pos=[];hold=[];counts={}
 for date in dates:
  tab=f['tables'][date];duplicates=collections.Counter(x['reported_isin'] for x in tab['rows']);counts[date]=dict(rows=len(tab['rows']),duplicate_groups=sum(v>1 for v in duplicates.values()),duplicate_lines=sum(v for v in duplicates.values() if v>1),reported_subtotal=tab['reported_subtotal'],computed_value_sum=tab['computed_value_sum'],rounding_residual=tab['rounding_residual_reported_subtotal_less_source_rows'],valuation_currency=f['reported_fund_valuation_currency'])
  for i,row in enumerate(tab['rows'],1):
   sec=stable_id('reported-isin',row['reported_isin']) if row['isin_checksum_valid'] else stable_id('unresolved-reported-security',sid,date,str(i))
   secs.append(dict(security_id=sec,reported_name=row['reported_security_name'],reported_isin=row['reported_isin'],isin_checksum_valid=row['isin_checksum_valid'],source_document_id=sid,canonical_security_id=None))
   pid=stable_id('position-observation',sid,fund,date,str(i));duplicate=duplicates[row['reported_isin']]>1
   pos.append(dict(**common,position_id=pid,source_record_id=f'{key}:{date}:{i}',holder_observation_id=fund,holder_type='fund',reported_fund_name=f['reported_fund_name'],reported_manager_id=manager,security_id=sec,**row,portfolio_as_of_date=date,source_report_period_end=f['source_report_period_end'],reported_date_basis=f['reported_date_basis'],trade_date=None,shares=None,native_currency=row['reported_instrument_currency'],valuation_currency=f['reported_fund_valuation_currency'],market_value=None,ownership_percentage=None,ownership_denominator_shares=None,ultimate_parent_id=None,aggregation_eligibility='withheld_duplicate_nominal_value_fund_level_no_rollup_or_lookthrough',source_duplicate_isin=duplicate))
   reason='duplicate_reported_isin_distinct_source_lines_no_additive_rollup' if duplicate else ('source_isin_checksum_failed' if not row['isin_checksum_valid'] else ('source_currency_conflict_fund_unit_no_lookthrough_no_value_rollup' if f['reported_fund_valuation_currency'] is None else 'mixed_transferable_security_nominal_not_shares_no_parent_no_lookthrough'))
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
      if re.search(r'\b'+ID+r'\b',line) or re.search(r'202[56]\.\d{2}\.\d{2}\.|Nagyságrend:|\b[A-Z]{1,2} sorozat\b|^\s*Nettó eszközérték\s+\d',line):
       facts.append(line.strip()[:220])
     (root/f'diagnostic_{a}.json').write_bytes(enc(dict(kind='bounded_factual_security_layout_diagnostic',raw_pdf_sha256=digests['raw_pdf_sha256'],lines=facts[:280])))
     raise
    r['staged'].append(stage(f,root/'staged'))
   except Exception as e:r['failed'].append(dict(attachment_id=a,error=type(e).__name__+': '+str(e)[:240],**digests))
   r['elapsed_seconds']=round(time.monotonic()-start,3);p.write_bytes(enc(r))
 r['elapsed_seconds']=round(time.monotonic()-start,3);p.write_bytes(enc(r));return r
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=batch(a.output);print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(2 if r['failed'] or len(r['staged'])!=2 else 0)
