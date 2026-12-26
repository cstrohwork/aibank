#!/usr/bin/env python3
"""Bounded Hungarian OAM issuer report lineage, source facts only, #75 held stage."""
from __future__ import annotations
import argparse,json,re,subprocess,tempfile,time,unicodedata
from pathlib import Path
from datetime import datetime,timezone
from decimal import Decimal
from international_ownership_stage import finalized_bundle,stable_id,VisibleTextParser
from stage_mnb_mbh_monthly import enc,sha,pdf_text,HOME,ROOT
SOURCE='hu_mnb_otp_quarterly_reported_shareholders'
ISSUER='OTP Bank Nyrt.'
REG='10537914'
ASOF='2026-06-30'
ORIG='K395251/2026'
MOD='K395254/2026'
SAMPLES={ORIG:('931831','Eredeti',MOD,'2026.08.05. 0:03:21'),MOD:('931837','Módosított',ORIG,'2026.08.05. 0:15:48')}
HEAD='AZ 5%-NÁL NAGYOBB TULAJDONOSOK FELSOROLÁSA, BEMUTATÁSA (AZ IDŐSZAK VÉGÉN)'
NAMES=('MOL Magyar Olaj- és Gázipari Nyrt.','Groupama cégcsoport','Groupama Gan Vie SA','Groupama Biztosító Zrt.','OTP Bank Nyrt.')
ROLES=('reported_corporate_holder','source_reported_group_aggregate','reported_corporate_holder_group_component','reported_corporate_holder_group_component','issuer_treasury')
EXPECTED=(('B','T',24000000,'8.57','9.08'),('K/B','T',14273359,'5.10','5.40'),('K','T',14140000,'5.05','5.35'),('B','T',133359,'0.05','0.05'),('B','T',15739328,'5.62','0.00'))
LIMIT=8*1024*1024
def urls(key):
 return ROOT+'/kozzetetelek?viewid='+key,ROOT+'/downloadkozzetetel?did='+key+'&id='+SAMPLES[key][0]
def get(url):
 if url not in {u for key in SAMPLES for u in urls(key)}:raise ValueError('nonallowlisted source')
 with tempfile.TemporaryDirectory() as td:
  path=Path(td)/'raw'
  p=subprocess.run(['curl','--silent','--show-error','--max-time','30','--max-filesize',str(LIMIT),'--retry','1','--retry-max-time','45','--retry-delay','2','--write-out','%{http_code}','--output',str(path),url],capture_output=True,text=True,timeout=80)
  if p.returncode or p.stdout.strip()!='200':raise ValueError('source HTTP/curl '+p.stdout.strip()+'/'+str(p.returncode))
  raw=path.read_bytes()
  if not 0<len(raw)<=LIMIT:raise ValueError('source size')
 return raw,datetime.now(timezone.utc).isoformat()
def metadata(key,raw):
 attachment,origin,related,display=SAMPLES[key]
 s=raw.decode('utf-8','strict');p=VisibleTextParser();p.feed(s);flat=' '.join(p.values)
 if not all(x in flat for x in (key,ISSUER,REG,'hu-HU',related)) or not all(x in s for x in (attachment,'OTP_20262Q_h_final.pdf')):
  raise ValueError('portal identity/relationship/attachment mismatch')
 dates=re.findall(r'Publikálás dátuma\s*:\s*(\d{4}\.\d{2}\.\d{2}\.\s+\d{1,2}:\d{2}:\d{2})',flat)
 origins=re.findall(r'Dokumentum eredete\s*:\s*(Eredeti|Módosított)',flat)
 if dates!=[display] or origins!=[origin]:raise ValueError('unexpected publication/origin')
 # Relationship must be visible in the label-adjacent source; not merely URL metadata.
 label='Módosító dokumentum' if key==ORIG else 'Előzmény'
 if not re.search(re.escape(label)+r'\s*:\s*'+re.escape(related),flat):raise ValueError('missing explicit linked report')
 return dict(record_id=key,attachment_id=attachment,source_url=urls(key)[0],attachment_url=urls(key)[1],
  issuer_registry_id=REG,document_origin=origin,related_source_record_id=related,publication_display_local=display,
  source_document_publication_date=datetime.strptime(display,'%Y.%m.%d. %H:%M:%S').date().isoformat(),
  publication_display_timezone=None,raw_metadata_sha256=sha(raw),raw_metadata_bytes=len(raw))
def parse_text(text):
 # Use only explicitly anchored ownership page; never export elsewhere in report.
 flat=' '.join(unicodedata.normalize('NFC',text).split())
 if flat.count(HEAD)!=1:raise ValueError('ownership table anchor missing/ambiguous')
 before,after=flat.split(HEAD)
 context=before[-6500:]
 if not all(k in context for k in ('2026. első félév','TULAJDONOSI STRUKTÚRA','június 30','Teljes alaptőke')):
  raise ValueError('as-of or report context missing')
 if not re.search(r'ÖSSZESEN\s+100,00%\s+100,00%\s+280\.000\.010\s+100,00%\s+100,00%\s+280\.000\.010',context):
  raise ValueError('reported gross denominator mismatch')
 section=after.split('2025. április 9-én',1)
 if len(section)!=2:raise ValueError('footnote boundary missing')
 table,notes=section
 pat=r'\s+(K/B|K|B)\s+(T)\s+(\d{1,3}(?:\.\d{3})*)\s+(\d{1,2},\d{2})%\s+(\d{1,2},\d{2})%\s+[-–]'
 if len(re.findall(pat,table))!=5:raise ValueError('unexpected row count')
 rows=[]
 for name,role,expected in zip(NAMES,ROLES,EXPECTED):
  rs=re.findall(re.escape(name)+pat,table)
  if len(rs)!=1:raise ValueError('missing/ambiguous row '+name)
  nation,t,s,o,v=rs[0];value=(nation,t,int(s.replace('.','')),o.replace(',','.'),v.replace(',','.'))
  if value!=expected:raise ValueError('source row differs from independently indexed witness')
  if abs(Decimal(value[2])*100/Decimal(280000010)-Decimal(value[3]))>Decimal('0.0051'):raise ValueError('gross percentage mismatch')
  rows.append(dict(reported_holder_name=name,source_role=role,reported_nationality_code=nation,reported_activity_code=t,shares=value[2],ownership_percentage=value[3],reported_voting_pct=value[4]))
 if rows[1]['shares']!=rows[2]['shares']+rows[3]['shares']:raise ValueError('group component total mismatch')
 if not re.search(r'2026\s+2Q\s+végére.{0,180}5,17%-ot',notes[:2500]):raise ValueError('joint influence footnote missing')
 return dict(portfolio_as_of_date=ASOF,reported_issuer_name=ISSUER,reported_gross_capital_shares=280000010,reported_rows=rows,
  joint_employee_scheme_vote_influence_pct='5.17',joint_employee_scheme_current_shares=None)
def stage(f,root):
 payload=enc(f);sid=stable_id('source',SOURCE,f['record_id'],f['raw_pdf_sha256'],f['raw_metadata_sha256'])
 doc=dict(source_document_id=sid,source=SOURCE,jurisdiction='HU',source_record_id=f['record_id'],source_url=f['source_url'],
  source_sha256=sha(payload),raw_source_sha256=f['raw_pdf_sha256'],raw_source_bytes=f['raw_pdf_bytes'],
  raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],source_payload_kind='transformed_redacted_factual_extract',
  attribution='OTP Bank issuer report via Magyar Nemzeti Bank OAM; transformed factual extract',license_url=HOME,
  license_status='conditional accurate attributed factual reuse; no framing or raw third-party documents',source_frequency='quarterly_issuer_report',
  frequency='quarterly_issuer_report',coverage_type='issuer_major_shareholder_table_not_beneficial_or_portfolio',
  source_document_origin=f['document_origin'],related_source_record_id=f['related_source_record_id'],
  report_original_source_record_id=ORIG,report_amended_source_record_id=MOD,source_document_publication_date=f['source_document_publication_date'],
  source_document_publication_display=f['publication_display_local'],source_document_publication_display_timezone=None,
  original_public_filing_date='2026-08-05',original_public_filing_scope='this_report_not_first_position_disclosure',
  latest_position_specific_amendment_date=None,portfolio_as_of_date=ASOF,retrieved_at=f['retrieved_at'],
  source_vintage_available_from=f['retrieved_at'],reported_gross_capital_shares=f['reported_gross_capital_shares'],
  source_named_row_denominator=5,market_denominator=None)
 secid=stable_id('reported-issuer-equity-unresolved',SOURCE,REG)
 secs=[dict(security_id=secid,reported_issuer_name=ISSUER,reported_issuer_registry_id=REG,reported_isin=None,reported_share_class=None,
  canonical_security_id=None,source_document_id=sid,resolution_status='security_share_class_not_verified')]
 pos=[];ents=[];quarantine=[]
 for i,r in enumerate(f['reported_rows'],1):
  eid=stable_id('reported-holder',sid,r['reported_holder_name']);pid=stable_id('position-observation',sid,eid,secid)
  role=r['source_role']
  reason={'source_reported_group_aggregate':'group_aggregate_overlaps_reported_components','issuer_treasury':'issuer_treasury_not_institutional_holding'}.get(role,'issuer_reported_corporate_holder_beneficial_security_identity_unverified')
  ents.append(dict(entity_id=eid,reported_name=r['reported_holder_name'],entity_type=role,source_document_id=sid,
   canonical_entity_id=None,ultimate_parent_id=None))
  pos.append(dict(position_id=pid,source_document_id=sid,source_record_id=f['record_id']+':'+str(i),source=SOURCE,holder_observation_id=eid,
   source_position_group_id=stable_id('reported-row-group',SOURCE,ASOF,r['reported_holder_name']),reported_holder_name=r['reported_holder_name'],
   security_id=secid,reported_issuer_name=ISSUER,reported_isin=None,reported_share_class=None,ultimate_parent_id=None,
   reported_group_label=NAMES[1] if i in (3,4) else None,parent_rollup_status='source_group_relationship_only_no_canonical_parent',
   portfolio_as_of_date=ASOF,source_document_publication_date=f['source_document_publication_date'],original_public_filing_date='2026-08-05',
   original_public_filing_scope='this_report_not_first_position_disclosure',source_vintage_available_from=f['retrieved_at'],
   latest_position_specific_amendment_date=None,trade_date=None,shares=r['shares'],ownership_percentage=r['ownership_percentage'],
   ownership_denominator_shares=f['reported_gross_capital_shares'],reported_voting_pct=r['reported_voting_pct'],market_value=None,native_currency=None,
   frequency=doc['frequency'],coverage_type=doc['coverage_type'],source_role=role,aggregation_eligibility='withheld_'+reason))
  quarantine.append(dict(source_document_id=sid,position_id=pid,reason=reason))
 quarantine.append(dict(source_document_id=sid,reason='joint_employee_scheme_vote_only_footnote_not_additive',reported_voting_pct=f['joint_employee_scheme_vote_influence_pct'],shares=None))
 b=finalized_bundle(root,SOURCE,payload,'.json',doc,pos,ents,secs,quarantine,f['retrieved_at'])
 m=json.loads((b/'manifest.json').read_text())
 for n,r in {'source.json':payload,'source_documents.jsonl':enc(doc),'positions.jsonl':b''.join(enc(x) for x in pos),'entities.jsonl':b''.join(enc(x) for x in ents),'securities.jsonl':b''.join(enc(x) for x in secs),'quarantine.jsonl':b''.join(enc(x) for x in quarantine)}.items():
  if (b/n).read_bytes()!=r or m['files'][n]['sha256']!=sha(r):raise ValueError('immutable replay mismatch')
 return dict(record_id=f['record_id'],bundle=str(b.relative_to(root)),manifest_sha256=sha((b/'manifest.json').read_bytes()),counts=m['counts'],
  raw_pdf_sha256=f['raw_pdf_sha256'],raw_pdf_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],
  raw_metadata_bytes=f['raw_metadata_bytes'],portfolio_as_of_date=ASOF,publication_display_local=f['publication_display_local'],origin=f['document_origin'])
def batch(root):
 root.mkdir(parents=True,exist_ok=True);receipt=root/'receipt.json'
 if receipt.exists():
  r=json.loads(receipt.read_text())
  for item in r['staged']:
   f=json.loads((root/'staged'/item['bundle']/'source.json').read_text())
   if stage(f,root/'staged')!=item:raise ValueError('replay differs')
  return r
 r=dict(source=SOURCE,selected_documents=2,market_denominator=None,canonical_eligible=0,canonical_merge_performed=False,
  raw_payload_redistributed=False,license_url=HOME,source_requests=0,maximum_network_attempts=8,staged=[],failed=[])
 start=time.monotonic();facts=[]
 for key in SAMPLES:
  hashes={}
  try:
   a,b=urls(key);r['source_requests']+=1;meta,_=get(a);hashes.update(metadata_sha256=sha(meta),metadata_bytes=len(meta))
   base=metadata(key,meta);time.sleep(1)
   r['source_requests']+=1;pdf,observed=get(b);hashes.update(pdf_sha256=sha(pdf),pdf_bytes=len(pdf))
   p=pdf_text(pdf);table=parse_text(p)
   if parse_text(p)!=table:raise ValueError('parser replay differs')
   f=dict(**base,**table,raw_pdf_sha256=sha(pdf),raw_pdf_bytes=len(pdf),retrieved_at=observed)
   r['staged'].append(stage(f,root/'staged'));facts.append(table)
  except Exception as e:r['failed'].append(dict(record_id=key,error=type(e).__name__+': '+str(e)[:150],**hashes))
  r['elapsed_seconds']=round(time.monotonic()-start,2);receipt.write_bytes(enc(r));time.sleep(1)
 r['explicit_document_lineage_verified']=len(facts)==2
 r['same_report_rows_verified']=len(facts)==2 and facts[0]==facts[1]
 r['source_row_groups']=5 if facts else 0
 r['corporate_reported_groups']=3 if facts else 0
 r['position_specific_amendments_verified']=0
 receipt.write_bytes(enc(r));return r
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args()
 r=batch(a.output);print(json.dumps(r,indent=2,sort_keys=True));raise SystemExit(0 if r.get('same_report_rows_verified') else 2)
