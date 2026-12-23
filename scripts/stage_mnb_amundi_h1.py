#!/usr/bin/env python3
"""MNB OAM fund-level reported security values, no underlying quantities inferred.
Only one predetermined Hungarian-original report; redacted factual extraction, no raw redistribution.
"""
from __future__ import annotations
import argparse, hashlib, json, re, subprocess, tempfile, time
from datetime import datetime, timezone
from pathlib import Path
from international_ownership_stage import finalized_bundle, stable_id, VisibleTextParser
SOURCE='mnb_amundi_hu_index_fund_halfyear'
ROOT='https://kozzetetelek.mnb.hu'
RECORD='K433089/2026'
ATTACH='934807'
META=ROOT+'/kozzetetelek?viewid='+RECORD
PDF=ROOT+'/downloadkozzetetel?did='+RECORD+'&id='+ATTACH
HOME=ROOT+'/en/kezdooldal'
FUND='Amundi Magyar Indexkövető Részvény Alap'
MANAGER='Amundi Befektetési Alapkezelő Zrt.'
REG='11893176'
DATES=('2025-12-31','2026-06-30')
TOTALS=(6812058028,9117833013)
NAV=(6880051616,9165171972)
CLASS_IDS=('HU0000701842','HU0000712633','HU0000709811')
LIMIT=4*1024*1024
def sha(b):return hashlib.sha256(b).hexdigest()
def enc(obj):return (json.dumps(obj,sort_keys=True,ensure_ascii=False)+'\n').encode()
def get(url):
 if url not in (META,PDF):raise ValueError('URL not allowlisted')
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/'source'
  q=subprocess.run(['curl','--silent','--show-error','--max-time','40','--max-filesize',str(LIMIT),'--retry','1','--retry-delay','2','--retry-max-time','60','--write-out','%{http_code}','--output',str(p),url],capture_output=True,text=True,timeout=100)
  if q.returncode or q.stdout.strip()!='200':raise ValueError('source request failed '+q.stdout.strip())
  b=p.read_bytes()
  if not 0<len(b)<=LIMIT:raise ValueError('source missing/oversized')
  return b,datetime.now(timezone.utc).isoformat()
def parse_meta(raw):
 s=raw.decode('utf-8','strict')
 p=VisibleTextParser();p.feed(s);f=' '.join(p.values)
 if not all(x in f for x in (RECORD,REG,'Amundi','2026.I.féléves','hu-HU','Eredeti')) or ATTACH not in s or 'Amundi_Indexkoveto_Reszveny_Alap_Feleves_jelentes_20260630.pdf' not in f:raise ValueError('portal identity, original or attachment mismatch')
 dates=re.findall(r'Publikálás dátuma\s*:\s*(\d{4}\.\d{2}\.\d{2}\.\s+\d{2}:\d{2}:\d{2})',f)
 if len(dates)!=1 or not dates[0].startswith('2026.08.27.'):raise ValueError('publication display mismatch')
 # 7 report files and one notice verified from portal; not a fund universe.
 links=re.findall(r'Amundi_[^\s<>]+_Feleves_jelentes_20260630\.pdf',f)
 if len(set(links))!=7:raise ValueError('catalogue count changed')
 return dates[0]
def pdf_text(raw):
 if not raw.startswith(b'%PDF-'):raise ValueError('not PDF')
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/'source.pdf';p.write_bytes(raw)
  return subprocess.run(['pdftotext','-layout',str(p),'-'],capture_output=True,check=True,timeout=30).stdout.decode('utf-8')
def valid_isin(x):
 if not re.fullmatch(r'[A-Z]{2}[A-Z0-9]{9}[0-9]',x):return False
 n=''.join(str(int(c,36)) if c.isalpha() else c for c in x)
 return sum(sum(divmod(int(v)*(2 if i%2 else 1),10)) for i,v in enumerate(reversed(n)))%10==0
def integer(s):return int(re.sub(r'\s+','',s))
def parse_text(txt):
 txt=txt.replace('\u00a0',' ').replace('\u202f',' ')
 flat=' '.join(txt.split())
 if not all(x in flat for x in (FUND,MANAGER,'2026. augusztus 27.','2025.12.31','2026.06.30','Érték (HUF)','magyar forint',*CLASS_IDS)):raise ValueError('report identity/dates/currency/classes mismatch')
 sec=re.split(r'IV\.\s+Az\s+értékpapírállomány\s+összetétele\s*:',txt,maxsplit=1)
 if len(sec)!=2:raise ValueError('security table start absent')
 table=re.split(r'Megjegyzés\s*:',sec[1],maxsplit=1)[0]
 if not all(x in table for x in ('ISIN','2025.12.31','2026.06.30')):raise ValueError('table date headings absent')
 rows=[]
 # Layout preserves the two amount columns separated by >=2 spaces; single spaces are thousands separators.
 amt=r'(?:0|[1-9][0-9]{0,2}(?: [0-9]{3})*|[1-9][0-9]*)'
 pat=re.compile(r'^\s*(.+?)\s+([A-Z]{2}[A-Z0-9]{9}[0-9])\s+('+amt+r')\s{2,}('+amt+r')(?:\s{2,}.*)?\s*$')
 # Strict one row/ISIN, no hidden omission. The table is explicitly reconciled to asset statement totals.
 for line in table.splitlines():
  if re.search(r'\b[A-Z]{2}[A-Z0-9]{9}[0-9]\b',line):
   m=pat.fullmatch(line)
   if not m:raise ValueError('unrecognized security numeric layout: '+repr(line.strip())[:150])
   name,isin,x,y=m.groups()
   if not any(c.isalpha() for c in name):raise ValueError("missing security name")
   rows.append(dict(reported_security_name=' '.join(name.split()),reported_isin=isin,reported_values=[integer(x),integer(y)],isin_checksum_valid=valid_isin(isin)))
 if len(rows)!=19 or len({r['reported_isin'] for r in rows})!=19:raise ValueError('expected 19 distinct table lines')
 for i,(nav,tot) in enumerate(zip(NAV,TOTALS)):
  if sum(r['reported_values'][i] for r in rows)!=tot:raise ValueError('security values not reconciled')
  if f'{tot:,}'.replace(',',' ') not in flat or f'{nav:,}'.replace(',',' ') not in flat:raise ValueError('reported NAV/total absent')
 if [sum(r['reported_values'][i]==0 for r in rows) for i in (0,1)]!=[3,1]:raise ValueError('explicit zero cell count mismatch')
 return dict(reported_fund_name=FUND,reported_manager_name=MANAGER,manager_registry_id=REG,
  reported_unit_share_classes=[dict(reported_isin=c,reported_series=s,active=(s!='C')) for c,s in zip(CLASS_IDS,'ACI')],
  reported_portfolio_dates=list(DATES),reported_fund_currency='HUF',valuation_currency='HUF',
  reported_security_values=list(TOTALS),reported_nav=list(NAV),reported_rows=rows,
  report_prepared_date='2026-08-27',source_document_publication_date='2026-08-27')
def parsed(meta,pdf,received):
 pub=parse_meta(meta)
 return dict(**parse_text(pdf_text(pdf)),record_id=RECORD,attachment_id=ATTACH,source_url=META,attachment_url=PDF,document_origin='Eredeti',publication_display_local=pub,publication_display_timezone=None,raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta),raw_pdf_sha256=sha(pdf),raw_pdf_bytes=len(pdf),retrieved_at=received,source_vintage_available_from=received,source_payload_kind='transformed_redacted_factual_extract')
def stage(f,root):
 payload=enc(f);sid=stable_id('source',SOURCE,RECORD,f['raw_pdf_sha256'],f['raw_metadata_sha256'])
 fund=stable_id('reported-fund',SOURCE,REG,FUND);manager=stable_id('reported-manager',SOURCE,REG,MANAGER)
 cov='complete_reported_security_value_table_only_not_full_asset_lookthrough_or_quantity'
 doc=dict(source_document_id=sid,source=SOURCE,jurisdiction='HU',source_url=META,source_record_id=RECORD,
  source_sha256=sha(payload),raw_source_sha256=f['raw_pdf_sha256'],raw_source_bytes=f['raw_pdf_bytes'],
  raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],source_payload_kind=f['source_payload_kind'],
  attribution='Amundi Befektetési Alapkezelő Zrt. half-yearly original report via Magyar Nemzeti Bank OAM; transformed factual extract',
  license_url=HOME,license_status='conditional factual extraction; accuracy, attribution and transformation disclosure, no framing, raw third-party PDF withheld',
  source_frequency='semiannual',frequency='semiannual',coverage_type=cov,portfolio_as_of_date=None,reported_portfolio_dates=f['reported_portfolio_dates'],
  retrieved_at=f['retrieved_at'],source_vintage_available_from=f['source_vintage_available_from'],report_prepared_date=f['report_prepared_date'],
  source_document_publication_date=f['source_document_publication_date'],source_document_publication_display=f['publication_display_local'],source_document_publication_display_timezone=None,
  original_public_filing_date=None,latest_position_specific_amendment_date=None,source_document_origin=f['document_origin'],
  source_security_row_denominator=19,source_value_cell_denominator=38,reported_security_values=f['reported_security_values'],reported_nav=f['reported_nav'],valuation_currency='HUF')
 ents=[dict(entity_id=fund,reported_name=FUND,entity_type='fund_portfolio_not_share_class',source_document_id=sid,reported_manager_id=manager,reported_unit_share_classes=f['reported_unit_share_classes'],canonical_entity_id=None,ultimate_parent_id=None),
       dict(entity_id=manager,reported_name=MANAGER,reported_manager_registry_id=REG,entity_type='reported_fund_manager_not_owner',source_document_id=sid,canonical_entity_id=None,ultimate_parent_id=None)]
 secs=[];pos=[];hold=[];date_counts={}
 for n,r in enumerate(f['reported_rows'],1):
  sec=stable_id('reported-isin',r['reported_isin']) if r['isin_checksum_valid'] else stable_id('unresolved-reported-security',sid,str(n))
  secs.append(dict(security_id=sec,reported_name=r['reported_security_name'],reported_isin=r['reported_isin'],isin_checksum_valid=r['isin_checksum_valid'],source_document_id=sid,canonical_security_id=None))
  for date,value in zip(DATES,r['reported_values']):
   date_counts.setdefault(date,dict(source_cells=0,positions=0,zero_cells=0,quarantined=0));c=date_counts[date];c['source_cells']+=1
   if value==0:
    c['zero_cells']+=1;c['quarantined']+=1
    hold.append(dict(source_document_id=sid,security_id=sec,portfolio_as_of_date=date,reason='explicit_reported_zero_valuation_not_a_positive_position_or_share_count',reported_value_amount=0,valuation_currency='HUF'));continue
   pid=stable_id('position-observation',sid,fund,sec,date)
   p=dict(position_id=pid,source_document_id=sid,source_record_id=f'{RECORD}:{n}:{date}',source=SOURCE,holder_observation_id=fund,holder_type='fund',reported_fund_name=FUND,reported_manager_id=manager,
    security_id=sec,reported_security_name=r['reported_security_name'],reported_isin=r['reported_isin'],reported_isin_checksum_valid=r['isin_checksum_valid'],
    portfolio_as_of_date=date,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,
    source_document_publication_date=f['source_document_publication_date'],source_vintage_available_from=f['source_vintage_available_from'],shares=None,
    reported_value_amount=value,valuation_currency='HUF',market_value=None,native_currency=None,ownership_percentage=None,ownership_denominator_shares=None,
    fund_currency='HUF',reported_fund_nav=f['reported_nav'][DATES.index(date)],frequency='semiannual',coverage_type=cov,ultimate_parent_id=None,
    aggregation_eligibility='withheld_fund_share_class_security_and_manager_overlap_and_value_basis_unverified')
   pos.append(p);c['positions']+=1;c['quarantined']+=1
   hold.append(dict(source_document_id=sid,position_id=pid,reason='fund_level_reported_valuation_no_shares_no_parent_or_cross_source_reconciliation' if r['isin_checksum_valid'] else 'source_reported_isin_checksum_failed_no_inferred_correction'))
 b=finalized_bundle(root,SOURCE,payload,'.json',doc,pos,ents,secs,hold,f['retrieved_at'])
 m=json.loads((b/'manifest.json').read_text())
 for name,raw in {'source.json':payload,'source_documents.jsonl':enc(doc),'positions.jsonl':b''.join(map(enc,pos)),'entities.jsonl':b''.join(map(enc,ents)),'securities.jsonl':b''.join(map(enc,secs)),'quarantine.jsonl':b''.join(map(enc,hold))}.items():
  if (b/name).read_bytes()!=raw or m['files'][name]['sha256']!=sha(raw):raise ValueError('immutable replay mismatch')
 return dict(record_id=RECORD,bundle=str(b.relative_to(root)),manifest_sha256=sha((b/'manifest.json').read_bytes()),counts=m['counts'],date_counts=date_counts,valid_isins=sum(r['isin_checksum_valid'] for r in f['reported_rows']),raw_pdf_sha256=f['raw_pdf_sha256'],raw_pdf_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],source_document_publication_date=f['source_document_publication_date'])
def batch(root):
 root.mkdir(parents=True,exist_ok=True);p=root/'receipt.json'
 if p.exists():
  r=json.loads(p.read_text());f=json.loads((root/'staged'/r['staged']['bundle']/'source.json').read_text())
  assert stage(f,root/'staged')==r['staged'];return r
 r=dict(source=SOURCE,selected_documents=1,catalogue_report_links=7,source_requests=0,maximum_network_attempts=4,canonical_eligible=0,canonical_merge_performed=False,raw_payload_redistributed=False,market_denominator=None,license_url=HOME,failed=[])
 start=time.monotonic()
 try:
  r['source_requests']+=1;meta,_=get(META);r.update(raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta));parse_meta(meta);time.sleep(1)
  r['source_requests']+=1;pdf,at=get(PDF);r.update(raw_pdf_sha256=sha(pdf),raw_pdf_bytes=len(pdf))
  try:
   f=parsed(meta,pdf,at);assert parsed(meta,pdf,at)==f
  except Exception:
   text=pdf_text(pdf)
   lines=[]
   for line in text.splitlines():
    if re.search(r'\b[A-Z]{2}[A-Z0-9]{9}[0-9]\b',line) and not any(x in line for x in CLASS_IDS):
     lines.append(line.strip()[:200])
   (root/'diagnostic_security_cells.json').write_bytes(enc(dict(kind='bounded_layout_diagnostic_securities_only',raw_pdf_sha256=sha(pdf),lines=lines[:30])))
   raise
  r['staged']=stage(f,root/'staged')
 except Exception as e:r['failed'].append(type(e).__name__+': '+str(e)[:220])
 r['elapsed_seconds']=round(time.monotonic()-start,3);p.write_bytes(enc(r));return r
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=batch(a.output);print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(2 if r['failed'] else 0)
