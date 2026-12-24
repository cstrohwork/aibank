#!/usr/bin/env python3
"""Sixth disjoint MNB OAM Raiffeisen security table adapter.
Reported direct bond nominal and direct ETF units held; no lookthrough.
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
REPORTS={"934470":{"fund":"Raiffeisen Kamat Prémium Rövid Kötvény Alap","report_title_name":"Raiffeisen Kamat Prémium Rövid Kötvény Alap","fund_registry":"1111-59","filename":"Raiffeisen_Kamat_Premium_Rovid_Kotveny_Alap_2026H1.pdf","classes":{"A":"HUF","Q":"HUF"},"valuation_currency":"HUF","currency_label":"Ft","cutoff_nav_facts":{"2025.12.31.":"199 329 267 452 Ft","2026.06.30.":"183 954 344 565 Ft"},"tables":{"2026-01-05":{"printed_date":"2026-01-05","actual_date":"2026-01-05","total":"191591579046","weight":"96.02","rows":["EU 260306 EUR EU000A4D7LB6 72 000 000,00 27 656 396 496,00 13,86","EU 260605 EUR EU000A4EB337 50 000 000,00 19 107 361 200,00 9,58","FRA 260114 EUR FR0128983980 100 000 000,00 38 514 949 000,00 19,30","FRA 260506 EUR FR0129287282 55 000 000,00 21 048 409 030,00 10,55","MNB260108 HUF HU0000626924 15 000 000 000,00 14 996 100 000,00 7,52","REPAUS260129 EUR AT0000A3MUB5 100 000 000,00 38 484 887 800,00 19,29","REPAUS260430 EUR AT0000A3PPH5 83 000 000,00 31 783 475 520,00 15,93"],"nominals":["72 000 000,00","50 000 000,00","100 000 000,00","55 000 000,00","15 000 000 000,00","100 000 000,00","83 000 000,00"],"class_navs":{"A":"199 540 114 092"}},"2026-07-01":{"printed_date":"2026-07-01","actual_date":"2026-07-01","total":"176242806131","weight":"95.93","rows":["EU 260904 EUR EU000A4EF4A1 60 000 000 21 216 509 820 11,55","EU 261106 EUR EU000A4EJ3Q5 50 000 000 17 606 219 400 9,58","EU 270604 EUR EU000A4EVJR7 53 000 000 18 380 139 638 10,00","FRA 260729 EUR FR0129437549 45 000 000 15 950 088 675 8,68","FRA 261118 EUR FR0129570596 56 000 000 19 698 088 788 10,72","MNB260702 HUF HU0000627195 18 000 000 000 18 000 000 000 9,80","REPAUS260730 EUR AT0000A3QTP8 100 000 000 35 444 286 450 19,29","REPAUS261029 EUR AT0000A3TF04 85 000 000 29 947 473 360 16,30"],"nominals":["60 000 000","50 000 000","53 000 000","45 000 000","56 000 000","18 000 000 000","100 000 000","85 000 000"],"class_navs":{"A":"183 711 834 597","Q":"40 152,00"}}}},"934476":{"fund":"Raiffeisen Nyersanyag Alapok Alapja","report_title_name":"Raiffeisen Nyersanyag Alapok Alapja","fund_registry":"1111-154","filename":"Raiffeisen_Nyersanyag_Alapok_Alapja_2026H1.pdf","classes":{"A":"HUF","B":"HUF"},"valuation_currency":"HUF","currency_label":"Ft","cutoff_nav_facts":{"2025.12.31":"1 627 659 566","2026.06.30.":"1 553 812 847"},"tables":{"2026-01-05":{"printed_date":"2026-01-05","actual_date":"2026-01-05","total":"1501981145","weight":"93.21","rows":["CRBU GY EUR LU1829218749 40 148,00 422 413 970,00 26,22","XAAG GY EUR IE00BYXYX521 46 075,00 573 028 232,00 35,56","XSVT GY EUR LU0460391732 31 383,00 506 538 943,00 31,44"],"nominals":["40 148,00","46 075,00","31 383,00"],"class_navs":{"A":"1 572 494 885","B":"38 848 252"}},"2026-07-01":{"printed_date":"2026-07-01","actual_date":"2026-07-01","total":"1506216386","weight":"95.61","rows":["CRBU GY EUR LU1829218749 34 848 411 642 470 26,13","XAAG GY EUR IE00BYXYX521 43 675 576 930 821 36,62","XSVT GY EUR LU0460391732 31 283 517 643 095 32,86"],"nominals":["34 848","43 675","31 283"],"class_navs":{"A":"1 538 682 073","B":"36 746 525"}}}}}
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
 section,iii=re.split(r'(?:III|II)\.\s+A forgalomban',section,maxsplit=1)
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
   if a=='934476':
    if '2026. július 01-én tartott befektetési alapok' not in flat or row['reported_isin'] not in txt.split('1. számú melléklet')[-1]:raise ValueError('fund-unit annex evidence absent')
    row['reported_security_kind']='reported_fund_unit'
   else:row['reported_security_kind']='reported_debt_security_nominal_not_shares'
  cut=compact(scoped)
  for k,v in r['classes'].items():
   if k not in spec['class_navs']:
    if re.search(r'\b'+re.escape(k)+r' sorozat\s+Nettó eszközérték',cut):raise ValueError('unexpected class in earlier table '+k)
    continue
   label=r['fund'] if a=='934470' and key=='2026-01-05' else r['fund']+' '+k+' sorozat'
   nv=spec['class_navs'][k]
   if not re.search(re.escape(label)+r'\s+Nettó eszközérték\s+'+re.escape(nv)+r'\s+'+v+r'\b',cut):raise ValueError('dated class NAV missing '+k+' '+key)
   series_tables[k].append(dict(table_key=key,printed_date=spec['printed_date'],verified_as_of_date=spec['actual_date'],reported_class_label=label,reported_class_nav=nv,reported_nav_currency=v))
  tables[key]=dict(rows=rows,printed_date=spec['printed_date'],portfolio_as_of_date=spec['actual_date'],reported_date_basis='first_trading_day_after_cutoff' if spec['actual_date'] else 'printed_date_conflicts_with_section_iii_dated_nav; unresolved',reported_subtotal=spec['total'],reported_weight_pct=spec['weight'],computed_value_sum=total,rounding_residual_reported_subtotal_less_source_rows=canon(Decimal(spec['total'])-Decimal(total)))
 classes=[dict(reported_series=k,reported_currency=v,reported_isin=None,reported_table_refs=series_tables[k],reported_table_dates=[x['verified_as_of_date'] for x in series_tables[k] if x['verified_as_of_date']]) for k,v in r['classes'].items()]
 date_conflict=None;class_note=None
 # The Section IV printed classifications can repeat the same July 1 lines. Never add them.
 expected=set(r['tables']['2026-07-01']['rows'])
 iv_lines=[compact(line) for line in iv.splitlines() if re.search(r'\b'+ID+r'\b',line)]
 if set(iv_lines)!=expected:raise ValueError('Section IV repeated security set differs')
 if len(iv_lines)!=(16 if a=='934470' else 3):raise ValueError('unexpected Section IV count')
 if a=='934470':
  if '2026. május 27' not in flat or not re.search(r'2026\.07\.01-(?:j)?én\s+183 711 834 597',compact(iii)):raise ValueError('new class lineage or dated NAV evidence missing')
  if not re.search(r'2026\.07\.01-(?:j)?én\s+40 152',compact(iii)):raise ValueError('new class July NAV missing')
  class_note='A original unnamed before Q launch on 2026-05-27; January table printed fund name without class label. A and Q July class NAVs not separate portfolios. Source misnumbers following class activity section II rather than III.'
 else:
  class_note='A and B source classes distinct; class NAVs not positions. Commodity ETF units are direct reported holdings, not lookthrough of underlying commodities or equities.'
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
