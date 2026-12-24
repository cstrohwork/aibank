#!/usr/bin/env python3
"""Bounded MNB OAM Raiffeisen fund-level factual security-table adapter.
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
REPORTS={
 '934471':dict(fund='Raiffeisen Közép-Kelet Európai Részvény Alap',fund_registry='1111-48',filename='Raiffeisen_Kozep-Kelet_Europai_Reszveny_Alap_2026H1.pdf',classes={'A':'HUF','B':'HUF','E':'EUR','Q':'HUF','R':'HUF'},tables={'2026-07-01':dict(total='43362391375',weight='96.78',rows=["ALE PW PLN LU2237380790 3 386 1 057 948 290 2,36","ALR PW PLN PLALIOR00045 10 291 110 544 893 0,25","AQ RO RON RO7066ZEA1R9 134 492 13 200 457 0,03","ASSECO POL. PLN PLSOFTB00016 3 014 41 628 176 0,09","AUTOWALL C HUF HU0000164504 1 658 900 19 309 596 0,04","BANCA TRANS RON ROTLVAACNOR1 4 253 220 1 117 053 792 2,49","BDX PW PLN PLBUDMX00013 2 528 153 992 705 0,34","BRD GROUPE RON ROBRDBACNOR2 207 999 505 452 338 1,13","BSK PW PLN PLBSK0000017 875 32 246 358 0,07","CDR PW PLN PLOPTTC00011 48 976 908 121 416 2,03","CEZ II CZK CZ0005112300 12 159 200 2 210 892 745 4,93","CICG EU EUR SI0031103805 878 9 352 017 0,02","CSG NA EUR NL0015073TS8 192 710 874 018 611 1,95","DIGI RO RON NL0012294474 72 494 302 769 234 0,68","DINO POLSKA PLN PLDINPL00011 2 373 556 851 238 1,24","EBS AV EUR AT0000652011 120 086 2 496 369 083 5,57","ELECTRICA SA RON ROELECACNOR5 92 737 256 744 332 0,57","ERB PW PLN PLERBUD00012 2 307 4 918 187 0,01","FONDUL PROPR RON ROFPTAACNOR5 836 980 34 503 002 0,08","GS PARK EUR EUR HU0000083696 120 32 700 105 0,07","HIDRO RON RON RO4Q0Z5RO1B6 544 920 711 892 752 1,59","HRV TEL EUR EUR HRHT00RA0005 4 837 70 927 664 0,16","KGHM POLSKA PLN PLKGHM000017 789 870 2 161 967 987 4,83","KOEI EUR EUR HRKOEIRA0009 610 223 511 076 0,50","KOMERCNI BAN CZK CZ0008019106 9 819 200 1 397 998 781 3,12","KRKG SV EUR SI0031102120 8 939 795 034 883 1,77","LKKPF EU EUR SI0031101346 2 669 101 396 244 0,23","LPP SA PLN PLLPP0000011 648 978 788 707 2,18","MBR PW PLN PLMOBRK00013 1 320 39 865 670 0,09","MED LIFE TRV RON ROMEDLACNOR6 190 500 152 934 048 0,34","MOL TRV 2017 HUF HU0000153937 10 435 500 308 890 800 0,69","MOL TRV 2017 HUF HU0000153937 42 939 500 1 271 009 200 2,84","MONETA BANK CZK CZ0008040318 365 570 996 532 122 2,22","MP GROUP T HUF HU0000093943 741 100 20 528 470 0,05","MTELEKOM HUF HU0000073507 13 586 500 360 042 250 0,80","MTELEKOM HUF HU0000073507 35 375 800 937 458 700 2,09","NLB EU EUR US66980N2036 28 272 436 149 953 0,97","NLBR SV EUR SI0021117344 2 645 211 299 131 0,47","NUCLEARE RON ROSNNEACNOR8 270 750 132 321 427 0,30","OTP DEMAT HUF HU0000061726 4 212 800 1 935 781 600 4,32","OTP DEMAT HUF HU0000061726 936 900 430 505 550 0,96","PEN PW PLN NL0010391108 24 881 2 590 455 0,01","PEO PW PLN PLPEKAO00016 91 855 1 736 587 115 3,88","PETG EU EUR SI0031102153 420 8 678 842 0,02","PETG EU EUR SI0031102153 20 644 426 585 758 0,95","PETROM BUC RON ROSNPPACNOR9 12 142 511 871 242 164 1,94","PKN PW PLN PLPKN0000018 451 086 3 775 035 453 8,43","PKO BANK PLN PLPKO0000016 356 642 3 039 466 537 6,78","PODRAVKA EUR EUR HRPODRRA0004 660 36 555 948 0,08","POSR EU EUR SI0021110513 4 410 127 453 719 0,28","POWSZECHNY PLN PLPZU0000011 32 784 1 777 585 999 3,97","RBAG CP CZK AT0000652011 29 642 614 702 754 1,37","RICHTER HUF HU0000123096 3 083 500 371 561 750 0,83","RICHTER HUF HU0000123096 13 772 700 1 659 610 350 3,70","ROMGAZ SA RON ROSNGNACNOR3 829 845 843 706 565 1,88","SPL PW PLN PLBZ00000044 282 940 1 507 031 754 3,36","TABAC CP CZK CS0008418869 240 000 62 190 720 0,14","TELEKOM SLO EUR SI0031104290 1 680 84 700 728 0,19","TRANS RON RON ROTSELACNOR9 71 900 48 571 772 0,11","TRANSGAZ RON ROTGNTACNOR8 40 578 260 938 858 0,58","VIENNA INSUR EUR AT0000908504 46 659 1 066 868 300 2,38","VIENNAINSCZK CZK AT0000908504 3 172 72 396 967 0,16","ZAB PW PLN LU2910446546 135 058 303 547 717 0,68","ZGBKF EUR EUR HRZABARA0009 4 804 39 571 317 0,09","ZVTG SV EQ EUR SI0021111651 6 444 148 716 243 0,33","ÁLL. NYOMDA HUF HU0000093257 784 000 63 040 000 0,14"])}),
 '934461':dict(fund='Raiffeisen ESG Nemzetközi Részvény Alapok Alapja',fund_registry='1111-75',filename='Raiffeisen_ESG_Nemzetkozi_Reszveny_Alapok_Alapja_2026H1.pdf',classes={'A':'HUF','B':'HUF','E':'EUR','Q':'HUF','U':'USD'},tables={'2026-01-05':dict(total='6215726652',weight='96.99',rows=['RAIFNACH VTA EUR AT0000A20EZ2 83 838,38 6 215 726 652,00 96,99']), '2026-07-01':dict(total='5497598056',weight='97.39',rows=['RAIFNACH VTA EUR AT0000A20EZ2 71 738,38 5 497 598 056,00 97,39'])})
}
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
 if not all(x in flat for x in (r['fund'],r['fund_registry'],MANAGER,'2026.06.30','FORDULÓNAPOT KÖVETŐ ELSŐ KERESKEDÉSI NAPON')):raise ValueError('identity or dates/next trading day basis mismatch')
 if not all(re.search(r'\b'+s+r' sorozat\b',flat) for s in r['classes']):raise ValueError('series absent')
 section=re.split(r'II\.\s+Vagyonkimutatás',txt,maxsplit=1)[1]
 section=re.split(r'III\.\s+A forgalomban',section,maxsplit=1)[0]
 tables={}
 for date,spec in r['tables'].items():
  literal=date.replace('-','.')+'.'
  part=section.split(literal,1)[1]
  part=re.split(r'Banki egyenlegek',part,maxsplit=1)[0]
  if not all(x in part for x in ('ISIN','Névérték','Eszköz érték')):raise ValueError('table headers missing')
  totalfmt=f"{int(spec['total']):,}".replace(',',' ')
  if totalfmt not in compact(part):raise ValueError('reported securities subtotal missing')
  rows,total=parse_table(part,spec)
  tables[date]=dict(rows=rows,reported_subtotal=spec['total'],reported_weight_pct=spec['weight'],computed_value_sum=total)
 return dict(reported_fund_name=r['fund'],reported_fund_registry_id=r['fund_registry'],reported_manager_name=MANAGER,reported_manager_registry_id=REG,reported_unit_share_classes=[dict(reported_series=k,reported_currency=v,reported_isin=None) for k,v in r['classes'].items()],tables=tables,source_report_period_end='2026-06-30',reported_date_basis='first_trading_day_after_cutoff',source_document_publication_date='2026-08-26')
def parsed(a,meta,pdf,at):
 return dict(**parse_text(a,pdf_text(pdf)),source_record_id=RECORD+':'+a,attachment_id=a,source_url=META,attachment_url=url(a),publication_display_local=parse_meta(meta),publication_display_timezone=None,document_origin='Eredeti',raw_pdf_sha256=sha(pdf),raw_pdf_bytes=len(pdf),raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta),retrieved_at=at,source_vintage_available_from=at,source_payload_kind='transformed_redacted_factual_extract')
def stage(f,root):
 payload=enc(f);key=f['source_record_id'];sid=stable_id('source',SOURCE,key,f['raw_pdf_sha256'],f['raw_metadata_sha256']);fund=stable_id('reported-fund',SOURCE,f['reported_fund_registry_id']);manager=stable_id('reported-manager',SOURCE,REG)
 cov='complete_reported_next_trading_day_transferable_security_lines_only_not_cutoff_shares_or_lookthrough'
 dates=sorted(f['tables']); common=dict(source_document_id=sid,source=SOURCE,source_document_publication_date=f['source_document_publication_date'],original_public_filing_date=None,latest_position_specific_amendment_date=None,source_vintage_available_from=f['source_vintage_available_from'],frequency='semiannual',coverage_type=cov)
 doc=dict(**common,jurisdiction='HU',source_url=META,attachment_url=f['attachment_url'],source_record_id=key,source_sha256=sha(payload),raw_source_sha256=f['raw_pdf_sha256'],raw_source_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],source_payload_kind=f['source_payload_kind'],attribution='Raiffeisen fund original report via Magyar Nemzeti Bank OAM; transformed factual extraction',license_url=HOME,license_status='conditional factual extraction; accuracy and transformation disclosure; no framing or raw redistribution',source_frequency='semiannual',portfolio_as_of_date=None,reported_portfolio_dates=dates,source_report_period_end=f['source_report_period_end'],reported_date_basis=f['reported_date_basis'],source_document_publication_display=f['publication_display_local'],source_document_publication_display_timezone=None,source_document_origin=f['document_origin'],retrieved_at=f['retrieved_at'],source_security_row_denominator=sum(len(t['rows']) for t in f['tables'].values()),valuation_currency='HUF')
 ents=[dict(entity_id=fund,reported_name=f['reported_fund_name'],reported_fund_registry_id=f['reported_fund_registry_id'],entity_type='fund_portfolio_not_share_class',source_document_id=sid,reported_manager_id=manager,reported_unit_share_classes=f['reported_unit_share_classes'],canonical_entity_id=None,ultimate_parent_id=None),dict(entity_id=manager,reported_name=MANAGER,reported_manager_registry_id=REG,entity_type='reported_fund_manager_not_owner',source_document_id=sid,canonical_entity_id=None,ultimate_parent_id=None)]
 secs=[];pos=[];hold=[];counts={}
 for date in dates:
  tab=f['tables'][date];duplicates=collections.Counter(x['reported_isin'] for x in tab['rows']);counts[date]=dict(rows=len(tab['rows']),duplicate_groups=sum(v>1 for v in duplicates.values()),duplicate_lines=sum(v for v in duplicates.values() if v>1),reported_subtotal=tab['reported_subtotal'],computed_value_sum=tab['computed_value_sum'])
  for i,row in enumerate(tab['rows'],1):
   sec=stable_id('reported-isin',row['reported_isin']) if row['isin_checksum_valid'] else stable_id('unresolved-reported-security',sid,date,str(i))
   secs.append(dict(security_id=sec,reported_name=row['reported_security_name'],reported_isin=row['reported_isin'],isin_checksum_valid=row['isin_checksum_valid'],source_document_id=sid,canonical_security_id=None))
   pid=stable_id('position-observation',sid,fund,date,str(i));duplicate=duplicates[row['reported_isin']]>1
   pos.append(dict(**common,position_id=pid,source_record_id=f'{key}:{date}:{i}',holder_observation_id=fund,holder_type='fund',reported_fund_name=f['reported_fund_name'],reported_manager_id=manager,security_id=sec,**row,portfolio_as_of_date=date,source_report_period_end=f['source_report_period_end'],reported_date_basis=f['reported_date_basis'],trade_date=None,shares=None,native_currency=row['reported_instrument_currency'],valuation_currency='HUF',market_value=None,ownership_percentage=None,ownership_denominator_shares=None,ultimate_parent_id=None,aggregation_eligibility='withheld_duplicate_nominal_value_fund_level_no_rollup_or_lookthrough',source_duplicate_isin=duplicate))
   reason='duplicate_reported_isin_distinct_source_lines_no_additive_rollup' if duplicate else ('source_isin_checksum_failed' if not row['isin_checksum_valid'] else 'reported_nominal_not_shares_no_parent_no_lookthrough')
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
 r=dict(source=SOURCE,selected_documents=2,catalogue_report_links=17,selected_table_denominator=3,source_requests=0,maximum_network_attempts=6,canonical_eligible=0,canonical_merge_performed=False,raw_payload_redistributed=False,market_denominator=None,license_url=HOME,staged=[],failed=[]);start=time.monotonic();meta=None
 try:
  r['source_requests']+=1;meta,_=get(META);r.update(raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta));parse_meta(meta)
 except Exception as e:r['failed'].append(dict(source='metadata',error=type(e).__name__+': '+str(e)[:240]));meta=None
 if meta is not None:
  for a in REPORTS:
   digests={}
   try:
    time.sleep(1);r['source_requests']+=1;pdf,at=get(url(a));digests=dict(raw_pdf_sha256=sha(pdf),raw_pdf_bytes=len(pdf));f=parsed(a,meta,pdf,at);r['staged'].append(stage(f,root/'staged'))
   except Exception as e:r['failed'].append(dict(attachment_id=a,error=type(e).__name__+': '+str(e)[:240],**digests))
   r['elapsed_seconds']=round(time.monotonic()-start,3);p.write_bytes(enc(r))
 r['elapsed_seconds']=round(time.monotonic()-start,3);p.write_bytes(enc(r));return r
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=batch(a.output);print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(2 if r['failed'] or len(r['staged'])!=2 else 0)
