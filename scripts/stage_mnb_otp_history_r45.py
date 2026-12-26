#!/usr/bin/env python3
"""Two exact published OTP historical issuer reports; source-only facts, no beneficial attribution."""
from __future__ import annotations
import argparse,json,re,time,subprocess,tempfile,unicodedata
from pathlib import Path
from datetime import datetime,timezone
from decimal import Decimal
from international_ownership_stage import finalized_bundle,stable_id,VisibleTextParser
from stage_mnb_mbh_monthly import enc,sha,pdf_text,HOME,ROOT
SOURCE='hu_mnb_otp_quarterly_reported_shareholders'
ISSUER='OTP Bank Nyrt.'
REG='10537914'
HU='K535565/2025';EN='K127413/2026'
HU_HEAD='AZ 5%-NÁL NAGYOBB TULAJDONOSOK FELSOROLÁSA, BEMUTATÁSA (AZ IDŐSZAK VÉGÉN)'
EN_HEAD='SHAREHOLDERS WITH OVER/AROUND 5% STAKE (AS AT THE END OF PERIOD)'
HU_NAMES=('MOL Magyar Olaj- és Gázipari Nyrt.','Groupama cégcsoport','Groupama Gan Vie SA','Groupama Biztosító Zrt.')
EN_NAMES=('MOL (Hungarian Oil and Gas Company Plc.)','Groupama Group','Groupama Gan Vie SA','Groupama Biztosító Ltd.','OTP Bank Plc.')
ROLES=('reported_corporate_holder','source_reported_group_aggregate','reported_corporate_holder_group_component','reported_corporate_holder_group_component','issuer_treasury')
SAMPLES={
 HU:dict(att='885429',asof='2025-09-30',lang='hu',frequency='quarterly_issuer_report',window=('2025-10-01','2025-12-31'),names=HU_NAMES,head=HU_HEAD,expected=(('B','T',24000000,'8.57','8.97'),('K/B','T',14269102,'5.10','5.33'),('K','T',14140000,'5.05','5.28'),('B','T',129102,'0.05','0.05')),joint='5.11',treasury=12405462),
 EN:dict(att='901572',asof='2025-12-31',lang='en',frequency='annual_results_report',window=('2026-01-01','2026-04-30'),names=EN_NAMES,head=EN_HEAD,expected=(('D','C',24000000,'8.57','9.04'),('F/D','C',14268600,'5.10','5.37'),('F','C',14140000,'5.05','5.32'),('D','C',128600,'0.05','0.05'),('D','C',14416678,'5.15','0.00')),joint='5.15',treasury=None)}
LIMIT=8*1024*1024
def urls(key):
 return ROOT+'/kozzetetelek?viewid='+key,ROOT+'/downloadkozzetetel?did='+key+'&id='+SAMPLES[key]['att']
def get(url):
 if url not in {u for k in SAMPLES for u in urls(k)}:raise ValueError('nonallowlisted source')
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/'raw'
  c=subprocess.run(['curl','--silent','--show-error','--max-time','30','--max-filesize',str(LIMIT),'--retry','1','--retry-max-time','45','--retry-delay','2','--write-out','%{http_code}','--output',str(p),url],capture_output=True,text=True,timeout=80)
  if c.returncode or c.stdout.strip()!='200':raise ValueError('source HTTP/curl '+c.stdout.strip()+'/'+str(c.returncode))
  raw=p.read_bytes()
  if not 0<len(raw)<=LIMIT:raise ValueError('source size')
 return raw,datetime.now(timezone.utc).isoformat()
def metadata(key,raw):
 x=SAMPLES[key];s=raw.decode('utf-8','strict');p=VisibleTextParser();p.feed(s);flat=' '.join(p.values)
 if not all(n in flat for n in (key,ISSUER,REG)) or x['att'] not in s or not re.search(r'(?:negyedéves|éves|féléves)\s+jelentés',flat,re.I):raise ValueError('portal source identity/category/attachment mismatch')
 lang=r'\bhu(?:-[A-Z]{2})?\b|magyar' if key==HU else r'\ben(?:-[A-Z]{2})?\b|angol'
 if not re.search(lang,flat,re.I):raise ValueError('portal language mismatch')
 dates=re.findall(r'Publikálás dátuma\s*:\s*(\d{4}\.\d{2}\.\d{2}\.\s+\d{1,2}:\d{2}:\d{2})',flat)
 origins=re.findall(r'Dokumentum eredete\s*:\s*(Eredeti|Módosított)',flat)
 if len(dates)!=1 or len(origins)!=1:raise ValueError('ambiguous publication/origin')
 pub=datetime.strptime(dates[0],'%Y.%m.%d. %H:%M:%S').date().isoformat()
 if not x['window'][0]<=pub<=x['window'][1]:raise ValueError('publication outside report window')
 links=re.findall(r'(?:Módosító dokumentum|Előzmény)\s*:\s*(K\d+/\d{4})',flat)
 if len(set(links))>1 or (origins[0]=='Módosított' and len(links)!=1):raise ValueError('lineage unresolved')
 return dict(record_id=key,attachment_id=x['att'],source_url=urls(key)[0],attachment_url=urls(key)[1],source=SOURCE,reported_issuer_name=ISSUER,issuer_registry_id=REG,document_origin=origins[0],related_source_record_id=links[0] if links else None,original_public_filing_date=pub if origins[0]=='Eredeti' else None,publication_display_local=dates[0],source_document_publication_date=pub,publication_display_timezone=None,raw_metadata_sha256=sha(raw),raw_metadata_bytes=len(raw),frequency=x['frequency'])
def parse_text(key,text):
 x=SAMPLES[key];flat=' '.join(unicodedata.normalize('NFC',text).split());head=x['head']
 if flat.count(head)!=1:raise ValueError('ownership table anchor ambiguous')
 before,after=flat.split(head);context=before[-8000:]
 if key==HU:
  tokens=('2025. első kilenc hónap','TULAJDONOSI STRUKTÚRA','szeptember 30','Teljes alaptőke')
  gross=r'ÖSSZESEN\s+100,00%\s+100,00%\s+280\.000\.010\s+100,00%\s+100,00%\s+280\.000\.010'
  boundary='2025. április 9-én'
  pat=r'\s+(K/B|K|B)\s+(T)\s+(\d{1,3}(?:\.\d{3})*)\s+(\d{1,2},\d{2})%\s+(\d{1,2},\d{2})%\s+[-–]'
  foot=r'2025\s+3Q\s+végére.{0,180}5,11%-ot'
 else:
  tokens=('SUMMARY OF THE FULL-YEAR 2025 RESULTS','OWNERSHIP STRUCTURE, SHAREHOLDING AND VOTING PROPORTION','31 December 2025','Total registered capital')
  gross=r'TOTAL\s+100\.00%\s+100\.00%\s+280,000,010\s+100\.00%\s+100\.00%\s+280,000,010'
  boundary='As a result of transactions concluded on April 9, 2025'
  pat=r'\s+(F/D|F|D)\s+(C)\s+(\d{1,3}(?:,\d{3})*)\s+(\d{1,2}\.\d{2})%\s+(\d{1,2}\.\d{2})%'
  foot=r'At the end of 4Q 2025, their combined voting right reached 5\.15%'
 if not all(n.casefold() in context.casefold() for n in tokens) or not re.search(gross,context):raise ValueError('report/as-of/gross scope mismatch')
 parts=after.split(boundary,1)
 if len(parts)!=2:raise ValueError('footnote boundary absent')
 table,notes=parts
 if len(re.findall(pat,table))!=len(x['names']):raise ValueError('unexpected row count')
 rows=[]
 for name,role,expected in zip(x['names'],ROLES,x['expected']):
  rs=re.findall(re.escape(name)+pat,table)
  if len(rs)!=1:raise ValueError('ambiguous holder row')
  a,b,n,o,v=rs[0];val=(a,b,int(n.replace('.','').replace(',','')),o.replace(',','.'),v.replace(',','.'))
  if val!=expected:raise ValueError('indexed factual witness discrepancy')
  if abs(Decimal(val[2])*100/Decimal(280000010)-Decimal(val[3]))>Decimal('0.0051'):raise ValueError('gross denominator mismatch')
  rows.append(dict(reported_holder_name=name,source_role=role,reported_nationality_code=a,reported_activity_code=b,shares=val[2],ownership_percentage=val[3],reported_voting_pct=val[4],source_scope='gross_capital_reported',ownership_denominator_shares=280000010,reported_share_class=None,source_vote_denominator=None))
 if rows[1]['shares']!=rows[2]['shares']+rows[3]['shares']:raise ValueError('group components mismatch')
 if not re.search(foot,notes[:2700]):raise ValueError('joint vote-only footnote missing')
 if key==HU and not re.search(r'Saját részvények\S*\s+2,52%\s+0,00%\s+7\.049\.823\s+4,43%\s+0,00%\s+12\.405\.462',context):raise ValueError('treasury context mismatch')
 return dict(portfolio_as_of_date=x['asof'],reported_gross_capital_shares=280000010,reported_rows=rows,scope_row_denominators={'gross_capital_reported':len(rows)},joint_employee_scheme_vote_influence_pct=x['joint'],joint_employee_scheme_current_shares=None,treasury_context_only_shares=x['treasury'])
def stage(f,root):
 src=f['source'];asof=f['portfolio_as_of_date'];sid=stable_id('source',src,f['record_id'],f['raw_pdf_sha256'],f['raw_metadata_sha256'])
 payload=enc(f)
 doc=dict(source_document_id=sid,source=src,jurisdiction='HU',source_record_id=f['record_id'],source_url=f['source_url'],source_sha256=sha(payload),raw_source_sha256=f['raw_pdf_sha256'],raw_source_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],source_payload_kind='transformed_redacted_factual_extract',attribution=f['reported_issuer_name']+' original quarterly issuer report via MNB OAM; transformed factual extract',license_url=HOME,license_status='conditional accurate attributed factual reuse; no framing or raw third-party documents',source_frequency=f['frequency'],frequency=f['frequency'],coverage_type='issuer_reported_major_shareholder_scope_not_beneficial_or_fund_portfolio',source_document_origin=f['document_origin'],related_source_record_id=f['related_source_record_id'],original_public_filing_date=f['original_public_filing_date'],original_public_filing_scope='this_report_not_first_position_disclosure',source_document_publication_date=f['source_document_publication_date'],source_document_publication_display=f['publication_display_local'],source_document_publication_display_timezone=None,latest_position_specific_amendment_date=None,portfolio_as_of_date=asof,retrieved_at=f['retrieved_at'],source_vintage_available_from=f['retrieved_at'],source_scope_row_denominators=f['scope_row_denominators'],reported_gross_capital_shares=f['reported_gross_capital_shares'],market_denominator=None)
 # Distinct reported scopes, not additive securities. Group IDs intentionally separate from scope-level position IDs.
 ents={};secs={};positions=[];quarantines=[]
 for i,r in enumerate(f['reported_rows'],1):
  name=r['reported_holder_name'];scope=r['source_scope'];eid=stable_id('reported-holder',sid,name)
  secid=stable_id('reported-issuer-equity-unresolved',src,f['issuer_registry_id'],scope)
  pid=stable_id('position-observation',sid,eid,secid)
  role=r['source_role'];reason={'source_reported_group_aggregate':'group_aggregate_overlaps_reported_components','issuer_treasury':'issuer_treasury_not_institutional_holding'}.get(role,'source_reported_scope_and_holder_identity_not_canonical')
  if len(f['scope_row_denominators'])>1:reason='overlapping_listed_gross_and_special_vote_scopes_no_addition'
  ents[eid]=dict(entity_id=eid,reported_name=name,entity_type=role,canonical_entity_id=None,ultimate_parent_id=None,source_document_id=sid)
  secs[secid]=dict(security_id=secid,reported_issuer_name=f['reported_issuer_name'],reported_issuer_registry_id=f['issuer_registry_id'],reported_isin=None,reported_share_class=r['reported_share_class'],reported_scope=scope,canonical_security_id=None,source_document_id=sid,resolution_status='unresolved_reported_scope_no_canonical_security')
  positions.append(dict(position_id=pid,source_document_id=sid,source_record_id=f['record_id']+':'+str(i),source=src,holder_observation_id=eid,source_position_group_id=stable_id('reported-row-group',src,asof,name),reported_holder_name=name,security_id=secid,reported_issuer_name=f['reported_issuer_name'],reported_isin=None,ultimate_parent_id=None,parent_rollup_status='not_verified',reported_group_label=f['reported_rows'][1]['reported_holder_name'] if role=='reported_corporate_holder_group_component' else None,portfolio_as_of_date=asof,source_document_publication_date=f['source_document_publication_date'],original_public_filing_date=f['original_public_filing_date'],original_public_filing_scope='this_report_not_first_position_disclosure',latest_position_specific_amendment_date=None,trade_date=None,source_vintage_available_from=f['retrieved_at'],shares=r['shares'],ownership_percentage=r['ownership_percentage'],ownership_denominator_shares=r['ownership_denominator_shares'],reported_voting_pct=r['reported_voting_pct'],reported_vote_denominator=r['source_vote_denominator'],native_currency=None,market_value=None,reported_share_class=r['reported_share_class'],source_scope=scope,frequency=doc['frequency'],coverage_type=doc['coverage_type'],source_role=role,aggregation_eligibility='withheld_'+reason))
  quarantines.append(dict(source_document_id=sid,position_id=pid,reason=reason))
 quarantines.append(dict(source_document_id=sid,reason='joint_employee_scheme_vote_only_footnote_not_additive',reported_voting_pct=f['joint_employee_scheme_vote_influence_pct'],shares=None))
 if f.get('treasury_context_only_shares') is not None:quarantines.append(dict(source_document_id=sid,reason='issuer_treasury_context_not_named_shareholder_table',shares=f['treasury_context_only_shares'],reported_voting_pct='0.00'))
 es=list(ents.values());ss=list(secs.values())
 b=finalized_bundle(root,src,payload,'.json',doc,positions,es,ss,quarantines,f['retrieved_at'])
 m=json.loads((b/'manifest.json').read_text())
 for n,r in {'source.json':payload,'source_documents.jsonl':enc(doc),'positions.jsonl':b''.join(enc(x) for x in positions),'entities.jsonl':b''.join(enc(x) for x in es),'securities.jsonl':b''.join(enc(x) for x in ss),'quarantine.jsonl':b''.join(enc(x) for x in quarantines)}.items():
  if (b/n).read_bytes()!=r or m['files'][n]['sha256']!=sha(r):raise ValueError('immutable replay mismatch')
 return dict(record_id=f['record_id'],source=src,bundle=str(b.relative_to(root)),manifest_sha256=sha((b/'manifest.json').read_bytes()),counts=m['counts'],raw_pdf_sha256=f['raw_pdf_sha256'],raw_pdf_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],portfolio_as_of_date=asof,source_document_publication_date=f['source_document_publication_date'],publication_display_local=f['publication_display_local'],source_scope_row_denominators=f['scope_row_denominators'],distinct_holder_scope_groups=len(ents))
def batch(root):
 root.mkdir(parents=True,exist_ok=True);receipt=root/'receipt.json'
 if receipt.exists():
  r=json.loads(receipt.read_text())
  for i in r['staged']:
   f=json.loads((root/'staged'/i['bundle']/'source.json').read_text())
   if stage(f,root/'staged')!=i:raise ValueError('replay mismatch')
  return r
 r=dict(selected_documents=2,maximum_network_attempts=8,source_requests=0,market_denominator=None,canonical_eligible=0,canonical_merge_performed=False,raw_payload_redistributed=False,license_url=HOME,staged=[],failed=[])
 start=time.monotonic()
 for key in SAMPLES:
  hashes={}
  try:
   a,b=urls(key);r['source_requests']+=1;meta,_=get(a);hashes.update(metadata_sha256=sha(meta),metadata_bytes=len(meta))
   base=metadata(key,meta);time.sleep(1)
   r['source_requests']+=1;pdf,observed=get(b);hashes.update(pdf_sha256=sha(pdf),pdf_bytes=len(pdf))
   t=pdf_text(pdf);f=parse_text(key,t)
   if parse_text(key,t)!=f:raise ValueError('parser replay mismatch')
   capsule=dict(**base,**f,raw_pdf_sha256=sha(pdf),raw_pdf_bytes=len(pdf),retrieved_at=observed)
   r['staged'].append(stage(capsule,root/'staged'))
  except Exception as e:r['failed'].append(dict(record_id=key,error=type(e).__name__+': '+str(e)[:160],**hashes))
  r['elapsed_seconds']=round(time.monotonic()-start,3);receipt.write_bytes(enc(r));time.sleep(1)
 return r
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args()
 r=batch(a.output);print(json.dumps(r,indent=2,sort_keys=True));raise SystemExit(0 if len(r['staged'])==2 else 2)
