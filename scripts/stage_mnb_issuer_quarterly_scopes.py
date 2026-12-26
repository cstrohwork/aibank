#!/usr/bin/env python3
"""Bounded MNB original quarterly issuer reports; scope-aware, nonadditive, held."""
from __future__ import annotations
import argparse,json,re,subprocess,tempfile,time,unicodedata
from pathlib import Path
from datetime import datetime,timezone
from decimal import Decimal
from international_ownership_stage import finalized_bundle,stable_id,VisibleTextParser
from stage_mnb_mbh_monthly import enc,sha,pdf_text,HOME,ROOT
from stage_mnb_otp_lineage import HEAD,NAMES,ROLES
OTP='K556021/2026';SPP='K248616/2026'
SAMPLES={
 OTP:dict(source='hu_mnb_otp_quarterly_reported_shareholders',issuer='OTP Bank Nyrt.',registry='10537914',file='OTP_20263Q_h_final.pdf',attachment='945485',asof='2026-09-30',display='2026.11.11. 0:03:59'),
 SPP:dict(source='hu_mnb_spp_quarterly_reported_shareholders',issuer='Shopper Park Plus Nyilvánosan Működő Részvénytársaság',registry='27033498',file='SPP_2026Q1_HUN.pdf',attachment='915822',asof='2026-03-31',display='2026.05.13. 17:42:22')}
LIMIT=8*1024*1024
OTP_EXPECTED=(('B','T',24000000,'8.57','9.10'),('K/B','T',14277174,'5.10','5.41'),('K','T',14140000,'5.05','5.36'),('B','T',137174,'0.05','0.05'),('B','T',16157536,'5.77','0.00'))
SPP_NAMES=('Penta CEE Holding Zrt.','Adventum Penta Co-Investment SCSp','PortfoLion Partner Magántőkealap','VIG Befektetési Alapkezelő Magyarország Zrt.','OTP Alapkezelő Zrt.')
SPP_SCOPES=('listed_series','gross_capital_all_classes','gross_capital_special_decision_votes')
SPP_LABELS=('A bevezetett sorozat(ok)ra vonatkozóan:','A teljes alaptőkére vonatkozóan:','A teljes alaptőkére vonatkozóan bizonyos')
SPP_AMOUNTS=((6340828,2349912,2458086,1480912,1320000),(7840828,2349912,2458086,1480912,1320000),(7840828,2349912,2458086,1480912,1320000))
SPP_PCTS=(('27.81','10.31','10.78','6.50','5.79'),('32.27','9.67','10.12','6.09','5.43'),('32.27','9.67','10.12','6.09','5.43'))
SPP_VOTES=(SPP_PCTS[0],SPP_PCTS[1],('56.46','6.22','6.50','3.92','3.49'))
def urls(key):
 return ROOT+'/kozzetetelek?viewid='+key,ROOT+'/downloadkozzetetel?did='+key+'&id='+SAMPLES[key]['attachment']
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
 s=SAMPLES[key];txt=raw.decode('utf-8','strict');p=VisibleTextParser();p.feed(txt);flat=' '.join(p.values)
 if not all(x in flat for x in (key,s['issuer'],s['registry'],'hu-HU','negyedéves jelentés')) or not all(x in txt for x in (s['attachment'],s['file'])):raise ValueError('portal identity/attachment mismatch')
 dates=re.findall(r'Publikálás dátuma\s*:\s*(\d{4}\.\d{2}\.\d{2}\.\s+\d{1,2}:\d{2}:\d{2})',flat)
 origins=re.findall(r'Dokumentum eredete\s*:\s*(Eredeti|Módosított)',flat)
 if dates!=[s['display']] or origins!=['Eredeti']:raise ValueError('unexpected publication/origin')
 if re.search(r'(Módosító dokumentum|Előzmény)\s*:\s*K\d+/',flat):raise ValueError('unexpected linked amendment; lineage review required')
 return dict(record_id=key,attachment_id=s['attachment'],source_url=urls(key)[0],attachment_url=urls(key)[1],source=s['source'],reported_issuer_name=s['issuer'],issuer_registry_id=s['registry'],document_origin='Eredeti',related_source_record_id=None,publication_display_local=s['display'],source_document_publication_date=datetime.strptime(s['display'],'%Y.%m.%d. %H:%M:%S').date().isoformat(),publication_display_timezone=None,raw_metadata_sha256=sha(raw),raw_metadata_bytes=len(raw))
def flattext(t):
 # Normalize only the exact source-observed embedded hyphen variant in a known corporate label.
 return ' '.join(unicodedata.normalize('NFC',t).replace('Co\x02Investment','Co-Investment').replace('Co\u00adInvestment','Co-Investment').split())
def ratio(shares,den,pct):
 if abs(Decimal(shares)*100/Decimal(den)-Decimal(pct))>Decimal('0.0051'):raise ValueError('share denominator percentage mismatch')
def otp_text(t):
 flat=flattext(t)
 if flat.count(HEAD)!=1:raise ValueError('ownership table anchor missing/ambiguous')
 before,after=flat.split(HEAD);context=before[-6500:]
 if not all(k in context for k in ('2026. első kilenc hónap','TULAJDONOSI STRUKTÚRA','szeptember 30','Teljes alaptőke')):raise ValueError('as-of or report context missing')
 if not re.search(r'ÖSSZESEN\s+100,00%\s+100,00%\s+280\.000\.010\s+100,00%\s+100,00%\s+280\.000\.010',context):raise ValueError('gross denominator mismatch')
 table,notes=after.split('2025. április 9-én',1)
 pat=r'\s+(K/B|K|B)\s+(T)\s+(\d{1,3}(?:\.\d{3})*)\s+(\d{1,2},\d{2})%\s+(\d{1,2},\d{2})%\s+[-–]'
 if len(re.findall(pat,table))!=5:raise ValueError('unexpected row count')
 rows=[]
 for name,role,expected in zip(NAMES,ROLES,OTP_EXPECTED):
  rs=re.findall(re.escape(name)+pat,table)
  if len(rs)!=1:raise ValueError('missing/ambiguous corporate row')
  a,b,s,o,v=rs[0];val=(a,b,int(s.replace('.','')),o.replace(',','.'),v.replace(',','.'))
  if val!=expected:raise ValueError('source row differs from indexed witness')
  ratio(val[2],280000010,val[3])
  rows.append(dict(reported_holder_name=name,source_role=role,reported_nationality_code=a,reported_activity_code=b,shares=val[2],ownership_percentage=val[3],reported_voting_pct=val[4],source_scope='gross_capital_reported',ownership_denominator_shares=280000010,reported_share_class=None,source_vote_denominator=None))
 if rows[1]['shares']!=rows[2]['shares']+rows[3]['shares']:raise ValueError('group components mismatch')
 if not re.search(r'2026\s+3Q\s+végére.{0,180}5,18%-ot',notes[:2500]):raise ValueError('joint influence footnote missing')
 return dict(portfolio_as_of_date='2026-09-30',reported_gross_capital_shares=280000010,reported_rows=rows,scope_row_denominators={'gross_capital_reported':5},joint_employee_scheme_vote_influence_pct='5.18',joint_employee_scheme_current_shares=None)
def spp_text(t):
 flat=flattext(t)
 # Capital-structure evidence in same document. Verify all numbers and class scope;
 # do not attribute inferred B quantities to a person or infer class ISIN.
 if not re.search(r'2026\.03\.31-én\s+22\s+797\s+618\s+db.{0,200}[„“"]A[”"]\s+sorozatú.{0,200}1\s+500\s+000\s+db.{0,220}[„“"]B[”"]\s+sorozatú',flat):
  # PDF sometimes uses opening Hungarian „ and closing ” or straight quotes; strict date and class quantities are required.
  raise ValueError('explicit capital structure/class denominator absent')
 if 'tízszeres szavazati jogot' not in flat:raise ValueError('special vote weighting absent')
 p=flat.split('Tulajdonosok és tulajdonosi jogok',1)
 if len(p)!=2 or '2026. első negyedévi eredményről' not in flat:raise ValueError('ownership/report context absent')
 table=p[1].split('Igazgatóság:',1)[0]
 starts=[table.index(label) for label in SPP_LABELS];ends=starts[1:]+[len(table)]
 if starts!=sorted(starts):raise ValueError('table scope order')
 rows=[];joint=[]
 pat=r'\s+(Belföldi|Külföldi)\s+(Társaság|Intézményi)\s+(\d{1,3}(?:\s\d{3})*)\s+(\d{1,2},\d{2})\s*%?\s+(\d{1,2},\d{2})\s*%?'
 for ix,(scope,a,b) in enumerate(zip(SPP_SCOPES,starts,ends)):
  part=table[a:b]
  if len(re.findall(pat,part))!=5:raise ValueError('extra/missing scoped row '+scope)
  den=22797618 if ix==0 else 24297618
  for j,name in enumerate(SPP_NAMES):
   rs=re.findall(re.escape(name)+pat,part)
   if len(rs)!=1:raise ValueError('ambiguous scoped holder '+scope)
   nat,typ,n,o,v=rs[0];values=(int(n.replace(' ','')),o.replace(',','.'),v.replace(',','.'))
   if values!=(SPP_AMOUNTS[ix][j],SPP_PCTS[ix][j],SPP_VOTES[ix][j]):raise ValueError('scope row mismatch '+scope)
   if (nat,typ)!=('Külföldi' if j==1 else 'Belföldi','Társaság' if j==0 else 'Intézményi'):raise ValueError('source type mismatch')
   ratio(values[0],den,values[1])
   rows.append(dict(reported_holder_name=name,source_role='issuer_reported_'+typ,reported_nationality_code=nat,reported_activity_code=typ,shares=values[0],ownership_percentage=values[1],reported_voting_pct=values[2],source_scope=scope,ownership_denominator_shares=den,reported_share_class='listed_series_A_context' if ix==0 else 'issuer_all_classes_nonadditive',source_vote_denominator=None))
  if not re.search(r'PENTA\s+CEE\s+Holding\s+Zrt\.\s+és\s+az\s+Adventum\s+PENTA\s+Co-Investment\s+SCSp\s+együtt\s+szavaz',part,re.I):raise ValueError('joint voting note absent')
  v=('38,12%','41,94%','62,68%')[ix]
  if v not in part:raise ValueError('joint vote aggregate absent')
  joint.append(dict(source_scope=scope,reported_joint_vote_pct=v.replace(',','.').rstrip('%'),reported_joint_legal_names=list(SPP_NAMES[:2]),beneficial_owner_identity=None))
 for j in range(5):
  if rows[5+j]['shares']!=rows[10+j]['shares']:raise ValueError('whole-capital overlaps disagree')
 # Note: special voting denominator is arithmetic candidate, not separately disclosed denominator.
 return dict(portfolio_as_of_date='2026-03-31',reported_gross_capital_shares=24297618,reported_class_A_shares=22797618,reported_class_B_shares=1500000,reported_class_nominal_currency='EUR',reported_class_nominal_value='0.1',reported_special_B_vote_multiple=10,special_vote_denominator_derived_candidate=37797618,reported_rows=rows,scope_row_denominators={s:5 for s in SPP_SCOPES},joint_voting_aggregate_observations=joint)
def parse(key,t):
 return otp_text(t) if key==OTP else spp_text(t)
def stage(f,root):
 src=f['source'];asof=f['portfolio_as_of_date'];sid=stable_id('source',src,f['record_id'],f['raw_pdf_sha256'],f['raw_metadata_sha256'])
 payload=enc(f)
 doc=dict(source_document_id=sid,source=src,jurisdiction='HU',source_record_id=f['record_id'],source_url=f['source_url'],source_sha256=sha(payload),raw_source_sha256=f['raw_pdf_sha256'],raw_source_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],source_payload_kind='transformed_redacted_factual_extract',attribution=f['reported_issuer_name']+' original quarterly issuer report via MNB OAM; transformed factual extract',license_url=HOME,license_status='conditional accurate attributed factual reuse; no framing or raw third-party documents',source_frequency='quarterly_issuer_report',frequency='quarterly_issuer_report',coverage_type='issuer_reported_major_shareholder_scope_not_beneficial_or_fund_portfolio',source_document_origin=f['document_origin'],related_source_record_id=None,original_public_filing_date=f['source_document_publication_date'],original_public_filing_scope='this_report_not_first_position_disclosure',source_document_publication_date=f['source_document_publication_date'],source_document_publication_display=f['publication_display_local'],source_document_publication_display_timezone=None,latest_position_specific_amendment_date=None,portfolio_as_of_date=asof,retrieved_at=f['retrieved_at'],source_vintage_available_from=f['retrieved_at'],source_scope_row_denominators=f['scope_row_denominators'],reported_gross_capital_shares=f['reported_gross_capital_shares'],market_denominator=None)
 if f.get('source_validation_method'):
  doc.update(source_validation_method=f['source_validation_method'],raw_pdf_table_parser_verified=False,source_payload_kind='transformed_indexed_official_factual_extract',raw_hash_scope='prior_failed_acquisition_transport_only_not_verified_raw_table',indexed_witness_urls=f['indexed_witness_urls'],source_vintage_available_from=f['retrieved_at'])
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
  positions.append(dict(position_id=pid,source_document_id=sid,source_record_id=f['record_id']+':'+str(i),source=src,holder_observation_id=eid,source_position_group_id=stable_id('reported-row-group',src,asof,name),reported_holder_name=name,security_id=secid,reported_issuer_name=f['reported_issuer_name'],reported_isin=None,ultimate_parent_id=None,parent_rollup_status='not_verified',reported_group_label=NAMES[1] if f['record_id']==OTP and name in NAMES[2:4] else None,portfolio_as_of_date=asof,source_document_publication_date=f['source_document_publication_date'],original_public_filing_date=f['source_document_publication_date'],original_public_filing_scope='this_report_not_first_position_disclosure',latest_position_specific_amendment_date=None,trade_date=None,source_vintage_available_from=f['retrieved_at'],shares=r['shares'],ownership_percentage=r['ownership_percentage'],ownership_denominator_shares=r['ownership_denominator_shares'],reported_voting_pct=r['reported_voting_pct'],reported_vote_denominator=r['source_vote_denominator'],native_currency=None,market_value=None,reported_share_class=r['reported_share_class'],source_scope=scope,frequency=doc['frequency'],coverage_type=doc['coverage_type'],source_role=role,aggregation_eligibility='withheld_'+reason))
  quarantines.append(dict(source_document_id=sid,position_id=pid,reason=reason))
 if f['record_id']==OTP:quarantines.append(dict(source_document_id=sid,reason='joint_employee_scheme_vote_only_footnote_not_additive',reported_voting_pct=f['joint_employee_scheme_vote_influence_pct'],shares=None))
 else:
  for x in f['joint_voting_aggregate_observations']:quarantines.append(dict(source_document_id=sid,reason='reported_joint_vote_aggregate_not_additive_no_personal_identity',**x))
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
   t=pdf_text(pdf);f=parse(key,t)
   if parse(key,t)!=f:raise ValueError('parser replay mismatch')
   capsule=dict(**base,**f,raw_pdf_sha256=sha(pdf),raw_pdf_bytes=len(pdf),retrieved_at=observed)
   r['staged'].append(stage(capsule,root/'staged'))
  except Exception as e:r['failed'].append(dict(record_id=key,error=type(e).__name__+': '+str(e)[:160],**hashes))
  r['elapsed_seconds']=round(time.monotonic()-start,3);receipt.write_bytes(enc(r));time.sleep(1)
 return r
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args()
 r=batch(a.output);print(json.dumps(r,indent=2,sort_keys=True));raise SystemExit(0 if len(r['staged'])==2 else 2)
