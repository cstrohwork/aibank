#!/usr/bin/env python3
"""Seventh disjoint MNB OAM Raiffeisen security table adapter.
Reported direct debt nominal only; real-property assets excluded; no lookthrough.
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
REPORTS={"934468":{"fund":"Raiffeisen Hazai Kötvény Alap","report_title_name":"Raiffeisen Hazai Kötvény Alap","fund_registry":"1111-46","filename":"Raiffeisen_Hazai_Kotveny_Alap_2026H1.pdf","classes":{"A":"HUF","B":"HUF","I":"HUF","Q":"HUF"},"valuation_currency":"HUF","currency_label":"Ft","cutoff_nav_facts":{"2025.12.31":"23 120 034 436 Ft","2026.06.30":"24 581 610 349 Ft"},"tables":{"2026-01-05":{"printed_date":"2026-01-05","actual_date":"2026-01-05","total":"22973254723","weight":"99.32","rows":["2026/D MÁK HUF HU0000403340 12 820 000,00 12 454 079,00 0,05","2026/E MÁK HUF HU0000404611 30 000 000,00 29 931 690,00 0,13","2026/H MÁK HUF HU0000406160 100 000 000,00 104 440 900,00 0,45","2027/A MÁK HUF HU0000403118 370 290 000,00 353 259 993,00 1,53","2028/A MÁK HUF HU0000402532 1 214 000 000,00 1 246 470 858,00 5,39","2028/B MÁK HUF HU0000405543 500 000 000,00 500 784 500,00 2,16","2029/A MÁK HUF HU0000404603 1 150 000 000,00 1 020 212 150,00 4,41","2030/A MÁK HUF HU0000403696 3 222 410 000,00 2 839 880 931,00 12,28","2031/A MÁK HUF HU0000403001 2 003 960 000,00 1 719 740 357,00 7,43","2032/A MÁK HUF HU0000405550 3 800 000 000,00 3 451 699 600,00 14,92","2033/A MÁK HUF HU0000404744 374 000 000,00 287 648 636,00 1,24","2034/A MÁK HUF HU0000404892 10 000 000,00 7 315 710,00 0,03","2035/A MÁK HUF HU0000406624 1 500 000 000,00 1 542 472 500,00 6,67","2038/A MÁK HUF HU0000403555 1 764 300 000,00 1 184 256 382,00 5,12","2041/A MÁK HUF HU0000404165 1 283 910 000,00 820 992 398,00 3,55","BNP 260226 HUF FR00140024H6 150 000 000,00 151 641 750,00 0,66","BNP 260505 HUF FR0014003CH9 200 000 000,00 200 426 600,00 0,87","CORDIA261107 HUF HU0000359211 33 333 336,00 32 408 636,00 0,14","D260218 HUF HU0000525142 1 000 000 000,00 992 672 000,00 4,29","EJBFN28/B HUF HU0000653431 150 000 000,00 139 673 100,00 0,60","FUTUR 310323 HUF HU0000360268 200 000 000,00 160 884 400,00 0,70","IPOTE 301009 USD XS3200121716 857 000,00 286 752 097,00 1,24","MVMEN 281003 HUF HU0000365770 300 000 000,00 303 858 900,00 1,31","MVMEN 310903 HUF HU0000360730 100 000 000,00 85 244 500,00 0,37","OJB2031/I HUF HU0000653456 225 000 000,00 183 376 125,00 0,79","OTP 271005 EUR XS2698603326 2 000 000,00 802 601 666,00 3,47","OTP 280612 EUR XS2838495542 2 600 000,00 1 051 869 445,00 4,55","RAIFF280630 HUF XS2496319810 350 000 000,00 377 347 250,00 1,63","RAIFF300523 EUR XS2822443656 1 700 000,00 706 624 078,00 3,05","REPHUN330912 EUR XS2680932907 4 000 000,00 1 676 050 644,00 7,25","RICHT 310604 HUF HU0000360441 100 000 000,00 81 854 200,00 0,35","UNICR 270222 HUF XS2447760351 150 000 000,00 155 483 550,00 0,67","WINGHOLD27/I EUR HU0000363734 1 100 000,00 462 925 098,00 2,00"],"nominals":["12 820 000,00","30 000 000,00","100 000 000,00","370 290 000,00","1 214 000 000,00","500 000 000,00","1 150 000 000,00","3 222 410 000,00","2 003 960 000,00","3 800 000 000,00","374 000 000,00","10 000 000,00","1 500 000 000,00","1 764 300 000,00","1 283 910 000,00","150 000 000,00","200 000 000,00","33 333 336,00","1 000 000 000,00","150 000 000,00","200 000 000,00","857 000,00","300 000 000,00","100 000 000,00","225 000 000,00","2 000 000,00","2 600 000,00","350 000 000,00","1 700 000,00","4 000 000,00","100 000 000,00","150 000 000,00","1 100 000,00"],"class_navs":{"A":"8 075 403 250","B":"7 728 150 006","I":"7 321 832 122","Q":"5 609 576"}},"2026-07-01":{"printed_date":"2026-07-01","actual_date":"2026-07-01","total":"21972186832","weight":"89.26","rows":["2026/D MÁK HUF HU0000403340 12 820 000 12 870 165 0,05","2026/H MÁK HUF HU0000406160 100 000 000 107 766 100 0,44","2027/A MÁK HUF HU0000403118 70 290 000 69 955 630 0,28","2028/A MÁK HUF HU0000402532 14 000 000 15 170 666 0,06","2028/B MÁK HUF HU0000405543 50 000 000 50 206 350 0,20","2029/A MÁK HUF HU0000404603 850 000 000 785 330 300 3,19","2030/A MÁK HUF HU0000403696 3 222 410 000 3 070 267 134 12,47","2031/A MÁK HUF HU0000403001 2 003 960 000 1 889 896 601 7,68","2032/A MÁK HUF HU0000405550 3 800 000 000 3 861 373 800 15,69","2033/A MÁK HUF HU0000404744 374 000 000 318 025 664 1,29","2034/A MÁK HUF HU0000404892 10 000 000 8 230 170 0,03","2035/A MÁK HUF HU0000406624 2 400 000 000 2 859 948 000 11,62","2038/A MÁK HUF HU0000403555 1 064 300 000 890 853 158 3,62","2041/A MÁK HUF HU0000404165 683 910 000 541 080 868 2,20","2051/G MÁK HUF HU0000404991 100 000 000 84 534 100 0,34","CORDIA261107 HUF HU0000359211 16 666 670 16 527 437 0,07","D260819 HUF HU0000525209 1 250 000 000 1 241 030 000 5,04","EJBFN28/B HUF HU0000653431 150 000 000 142 933 650 0,58","FUTUR 310323 HUF HU0000360268 200 000 000 172 932 600 0,70","IPOTE 301009 USD XS3200121716 857 000 273 555 903 1,11","MVMEN 281003 HUF HU0000365770 300 000 000 321 161 400 1,30","MVMEN 310903 HUF HU0000360730 100 000 000 93 150 000 0,38","OJB2031/I HUF HU0000653456 225 000 000 202 428 000 0,82","OTP 271005 EUR XS2698603326 2 000 000 747 941 229 3,04","OTP 280612 EUR XS2838495542 2 600 000 938 447 496 3,81","RAIFF280630 HUF XS2496319810 350 000 000 359 831 150 1,46","RAIFF300523 EUR XS2822443656 1 700 000 629 184 851 2,56","REPHUN330912 EUR XS2680932907 4 000 000 1 621 541 754 6,59","RICHT 310604 HUF HU0000360441 100 000 000 87 345 600 0,35","UNICR 270222 HUF XS2447760351 150 000 000 152 612 100 0,62","WINGHOLD27/I EUR HU0000363734 1 100 000 406 054 956 1,65"],"nominals":["12 820 000","100 000 000","70 290 000","14 000 000","50 000 000","850 000 000","3 222 410 000","2 003 960 000","3 800 000 000","374 000 000","10 000 000","2 400 000 000","1 064 300 000","683 910 000","100 000 000","16 666 670","1 250 000 000","150 000 000","200 000 000","857 000","300 000 000","100 000 000","225 000 000","2 000 000","2 600 000","350 000 000","1 700 000","4 000 000","100 000 000","150 000 000","1 100 000"],"class_navs":{"A":"8 529 647 682","B":"6 696 155 123","I":"9 382 546 706","Q":"7 681 181"}}}},"934469":{"fund":"Raiffeisen Ingatlan Alap","report_title_name":"Raiffeisen Ingatlan Alap","fund_registry":"1211-04","filename":"Raiffeisen_Ingatlan_Alap_2026H1.pdf","classes":{"A":"HUF","A 180":"HUF","B":"HUF","C":"HUF","D":"EUR","D 180":"EUR","L":"HUF","U":"USD","U 180":"USD"},"valuation_currency":"HUF","currency_label":"Ft","cutoff_nav_facts":{"2025.12.31":"68 359 894 626 Ft","2026.06.30":"63 194 909 968 Ft"},"tables":{"2026-01-05":{"printed_date":"2026-01-05","actual_date":"2026-01-05","total":"10382244120","weight":"15.20","rows":["2032/B MÁK HUF HU0000406087 4 000 000 000,00 4 047 412 000,00 5,92","D260218 HUF HU0000525142 2 500 000 000,00 2 481 680 000,00 3,63","EU 260109 EUR EU000A3L7AT2 10 000 000,00 3 853 152 120,00 5,64"],"nominals":["4 000 000 000,00","2 500 000 000,00","10 000 000,00"],"class_navs":{"A":"18 844 480 787","A 180":"156 203 361","B":"0","C":"11 136 868 539","D":"53 053 561,26","D 180":"225 485,96","L":"10 141 957 974","U":"22 850 032,41","U 180":"21 308,14"}},"2026-07-01":{"printed_date":"2026-07-01","actual_date":"2026-07-01","total":"9228493600","weight":"14.60","rows":["2032/B MÁK HUF HU0000406087 6 200 000 000 6 250 021 600 9,89","D260819 HUF HU0000525209 3 000 000 000 2 978 472 000 4,71"],"nominals":["6 200 000 000","3 000 000 000"],"class_navs":{"A":"18 181 669 966","A 180":"151 585 871","B":"0","C":"10 541 125 760","D":"48 249 408,22","D 180":"217 489,06","L":"10 417 563 007,00","U":"21 483 449,23","U 180":"21 502,72"}}}}}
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
 if not all(x in flat for x in (r['fund'],r['report_title_name'],r['fund_registry'],MANAGER,'2026.06.30')):raise ValueError('identity or dates mismatch')
 if a=='934468' and 'FORDULÓNAPOT KÖVETŐ ELSŐ KERESKEDÉSI NAPON' not in flat:raise ValueError('explicit next trading day basis missing')
 for date,fact in r['cutoff_nav_facts'].items():
  if not any(date in compact(line) and fact in compact(line) for line in txt.splitlines()):raise ValueError('cutoff NAV identity missing '+date)
 iv=re.split(r'IV\.\s+A befektetési alap összetétele',txt,maxsplit=1)[1]
 iv=re.split(r'V\.\s+',iv,maxsplit=1)[0]
 if not re.search(r'Nagyságrend:\s*'+re.escape(r['currency_label'])+r'\b',iv):raise ValueError('explicit Section IV denomination absent')
 section=re.split(r'II\.\s+Vagyonkimutatás',txt,maxsplit=1)[1]
 section,iii=re.split(r'(?:III|II)\.\s+A forgalomban',section,maxsplit=1)
 iii=re.split(r'IV\.\s+A befektetési alap összetétele',iii,maxsplit=1)[0]
 heading=r'BEFEKTETÉSI\s+ALAP\s+NETTÓ\s+ESZKÖZÉRTÉKE'+(r'\s+FORDULÓNAPOT\s+KÖVETŐ\s+ELSŐ\s+KERESKEDÉSI\s+NAPON\*?' if a=='934468' else r'(?=\s+2026\.)')
 scopes=re.split(heading,section)[1:]
 if len(scopes)!=2:raise ValueError('exact two Section II headings required')
 tables={};series_tables={k:[] for k in r['classes']}
 for (key,spec),scoped in zip(r['tables'].items(),scopes):
  literal=spec['printed_date'].replace('-','.')
  if not re.match(r'\s*'+re.escape(literal)+r'\.?(?:\s|$)',scoped):raise ValueError('table printed date changed '+key)
  part=re.split(r'Banki egyenlegek',scoped,maxsplit=1)[0]
  if not all(x in part for x in ('ISIN','Névérték','Eszköz érték')):raise ValueError('table headers missing')
  totalfmt=f"{int(spec['total']):,}".replace(',',' ')
  if not re.search(re.escape(totalfmt)+r'(?:,00)?\s+'+re.escape(spec['weight'].replace('.',','))+r'\b',compact(part)):raise ValueError('reported securities subtotal/weight missing')
  rows,total=parse_table(part,spec)
  for row in rows:row['reported_security_kind']='reported_debt_security_nominal_not_shares'
  cut=compact(scoped)
  for k,v in r['classes'].items():
   if k not in spec['class_navs']:
    if re.search(r'\b'+re.escape(k)+r' sorozat\s+Nettó eszközérték',cut):raise ValueError('unexpected class in earlier table '+k)
    continue
   label=r['fund']+' '+k+' sorozat'
   nv=spec['class_navs'][k]
   if not re.search(re.escape(label)+r'\s+Nettó eszközérték\s+'+re.escape(nv)+r'\s+'+v+r'\b',cut):raise ValueError('dated class NAV missing '+k+' '+key)
   series_tables[k].append(dict(table_key=key,printed_date=spec['printed_date'],verified_as_of_date=spec['actual_date'],reported_class_label=label,reported_class_nav=nv,reported_nav_currency=v))
  tables[key]=dict(rows=rows,printed_date=spec['printed_date'],portfolio_as_of_date=spec['actual_date'],reported_date_basis=('first_trading_day_after_cutoff' if a=='934468' else 'explicit_Section_II_dated_NAV_table_not_printed_next_trading_day') if spec['actual_date'] else 'printed_date_conflicts_with_section_iii_dated_nav; unresolved',reported_subtotal=spec['total'],reported_weight_pct=spec['weight'],computed_value_sum=total,rounding_residual_reported_subtotal_less_source_rows=canon(Decimal(spec['total'])-Decimal(total)))
 classes=[dict(reported_series=k,reported_currency=v,reported_isin=None,reported_table_refs=series_tables[k],reported_table_dates=[x['verified_as_of_date'] for x in series_tables[k] if x['verified_as_of_date']]) for k,v in r['classes'].items()]
 date_conflict=None;class_note=None
 # The Section IV printed classifications can repeat the same July 1 lines. Never add them.
 expected=set(r['tables']['2026-07-01']['rows'])
 iv_lines=[compact(line) for line in iv.splitlines() if re.search(r'\b'+ID+r'\b',line)]
 if set(iv_lines)!=expected:raise ValueError('Section IV repeated security set differs')
 if len(iv_lines)!=len(expected):raise ValueError('unexpected Section IV count')
 if a=='934469':
  if '2024. március 26-án nullára csökkent' not in flat or 'Ingatlanok' not in section:raise ValueError('explicit zero class history or property category absent')
  if 'Raiffeisen Ingatlan Alap L sorozat (db, USD)' not in compact(iii):raise ValueError('Section III L-class label conflict evidence absent')
  if not all(re.search(r'2026\.'+d+r'-én\s+-',compact(iii)) for d in ('01\\.05','07\\.01')):raise ValueError('Section III B-class dash evidence absent')
  class_note='Section II B source NAV zero HUF on both dates; Section III shows dashes, and source says outstanding amount decreased to zero 2024-03-26. Not inferred security positions. Section III L series label USD conflicts with Section II HUF; preserve dated HUF as reported, no conversion or aggregation. Real-property assets excluded; all classes same fund portfolio.'
 else:
  class_note='A, B, I and Q distinct source unit classes; their NAVs are not separate portfolios or securities.'
 return dict(reported_fund_name=r['fund'],reported_fund_title_name=r['report_title_name'],reported_fund_registry_id=r['fund_registry'],reported_manager_name=MANAGER,reported_manager_registry_id=REG,reported_unit_share_classes=classes,reported_fund_valuation_currency=r['valuation_currency'],reported_section_iv_currency_label=r['currency_label'],reported_section_i_aggregate_nav_currency=r['valuation_currency'],valuation_currency_evidence='Section IV denomination and Section I cutoff NAV corroborate fund valuation currency; not native instrument currency.',reported_cutoff_nav_facts=r['cutoff_nav_facts'],reported_date_conflict=date_conflict,reported_class_label_note=class_note,section_iv_repeated_line_count=len(iv_lines),section_iv_distinct_line_count=len(set(iv_lines)),tables=tables,source_report_period_end='2026-06-30',reported_date_basis='per_section_ii_table_date; conflicts unresolved',source_document_publication_date='2026-08-26')
def parsed(a,meta,pdf,at):
 return dict(**parse_text(a,pdf_text(pdf)),source_record_id=RECORD+':'+a,attachment_id=a,source_url=META,attachment_url=url(a),publication_display_local=parse_meta(meta),publication_display_timezone=None,document_origin='Eredeti',raw_pdf_sha256=sha(pdf),raw_pdf_bytes=len(pdf),raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta),retrieved_at=at,source_vintage_available_from=at,source_payload_kind='transformed_redacted_factual_extract')
def stage(f,root):
 payload=enc(f);key=f['source_record_id'];sid=stable_id('source',SOURCE,key,f['raw_pdf_sha256'],f['raw_metadata_sha256']);fund=stable_id('reported-fund',SOURCE,f['reported_fund_registry_id']);manager=stable_id('reported-manager',SOURCE,REG)
 cov='complete_reported_section_ii_transferable_security_lines_only_not_cutoff_shares_or_lookthrough'
 dates=sorted(f['tables']); common=dict(source_document_id=sid,source=SOURCE,source_document_publication_date=f['source_document_publication_date'],original_public_filing_date=None,latest_position_specific_amendment_date=None,source_vintage_available_from=f['source_vintage_available_from'],frequency='semiannual',coverage_type=cov)
 doc=dict(**common,jurisdiction='HU',source_url=META,attachment_url=f['attachment_url'],source_record_id=key,source_sha256=sha(payload),raw_source_sha256=f['raw_pdf_sha256'],raw_source_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],source_payload_kind=f['source_payload_kind'],attribution='Raiffeisen fund original report via Magyar Nemzeti Bank OAM; transformed factual extraction',license_url=HOME,license_status='conditional factual extraction; accuracy and transformation disclosure; no framing or raw redistribution',source_frequency='semiannual',portfolio_as_of_date=None,reported_portfolio_dates=sorted({t['portfolio_as_of_date'] for t in f['tables'].values() if t['portfolio_as_of_date']}),reported_source_table_dates=[dict(table_key=k,printed_date=f['tables'][k]['printed_date'],actual_date=f['tables'][k]['portfolio_as_of_date']) for k in dates],reported_date_conflict=f['reported_date_conflict'],reported_class_label_note=f['reported_class_label_note'],section_iv_repeated_line_count=f['section_iv_repeated_line_count'],section_iv_distinct_line_count=f['section_iv_distinct_line_count'],source_report_period_end=f['source_report_period_end'],reported_date_basis=f['reported_date_basis'],source_document_publication_display=f['publication_display_local'],source_document_publication_display_timezone=None,source_document_origin=f['document_origin'],retrieved_at=f['retrieved_at'],source_security_row_denominator=sum(len(t['rows']) for t in f['tables'].values()),valuation_currency_evidence=f['valuation_currency_evidence'],reported_section_iv_currency_label=f['reported_section_iv_currency_label'],reported_section_i_aggregate_nav_currency=f['reported_section_i_aggregate_nav_currency'],reported_cutoff_nav_facts=f['reported_cutoff_nav_facts'],valuation_currency=f['reported_fund_valuation_currency'])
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
   else:reason='reported_debt_nominal_not_shares_no_parent_no_lookthrough'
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
