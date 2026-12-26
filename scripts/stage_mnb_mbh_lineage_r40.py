#!/usr/bin/env python3
"""Two issuer OAM documents, immutable revised monthly and debt issuer-summary.

Only literal nonpersonal facts. The equity table in the debt attachment is not
the bond itself; voting/indirect influence is never additive to direct shares.
"""
from __future__ import annotations
import argparse, hashlib, json, re, subprocess, tempfile, time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import stage_mnb_mbh_monthly as base
from international_ownership_stage import finalized_bundle, stable_id, VisibleTextParser

MONTHLY='K492207/2026';SUMMARY='K538105/2026'
ORIGINAL='K490542/2026';ORIGINAL_PUB='2026-10-02'
SAMPLES={MONTHLY:('941213','2026-09-30','2026-10-02','IR-2026-164'),SUMMARY:('944231','2026-09-30',None,None)}
# Override the old sample allowlist: no successful prior record may be fetched.
base.SAMPLES=SAMPLES
base.LIMIT=8*1024*1024
SOURCE='mnb_mbh_issuer_summary_direct_shareholders'
ASOF='2026-09-30';LEI='3HOQ3U74FVFED2SHZT16'
NAMES=base.HOLDERS
WITNESS=((80123046,'24.84','24.87'),(48397682,'15.01','15.02'),(36706059,'11.38','11.39'),(34300495,'10.63','10.65'),(19994628,'6.20','6.21'),(19990761,'6.20','6.21'),(16126481,'5.00','5.01'))
RELATIONS=(('Magyar Állam','15.01','Corvinus BHG Zrt.'),('FELIS Magántőkealap','6.20','Pinnacle Asset Group Zrt.'),('PLSC Ingatlankezelő Zrt.','5.32','CEE Paramount Equity Zrt.'))
PCT=r'([0-9]{1,3},\d{2})'
N=r'(\d{1,3}(?:[ .]\d{3}){2})'
PAIR=base.PAIR
def norm(s):return ' '.join(s.split())
def raw_pdf(raw,p1,p2):
 if not raw.startswith(b'%PDF-'):raise ValueError('not PDF')
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/'source.pdf';p.write_bytes(raw)
  return subprocess.run(['pdftotext','-f',str(p1),'-l',str(p2),'-layout',str(p),'-'],capture_output=True,check=True,timeout=30).stdout.decode()
def meta(k,raw):
 local,pub,origin=base.metadata(k,raw)
 p=VisibleTextParser();p.feed(raw.decode('utf-8','strict'));flat=norm(' '.join(p.values))
 if k==SUMMARY:
  if pub!='2026-10-30' or origin!='Eredeti' or 'Szenior kötvénykibocsátások végleges feltételei' not in flat or 'MBH_EUR_250_2029_U_Kotveny_SR11_-_VF_2026_10_30.pdf' not in flat:
   raise ValueError('issuer-summary exact metadata mismatch')
  return local,pub,origin,None
 # Never infer a link from same table or same as-of. Require explicit related portal ID.
 if origin not in ('Eredeti','Módosított'):raise ValueError('monthly origin mismatch')
 linked=ORIGINAL if origin=='Módosított' and ORIGINAL in flat else None
 return local,pub,origin,linked
def monthly(k,raw,mt,at):
 local,pub,origin,linked=meta(k,mt)
 f=base.parse_text(k,base.pdf_text(raw))
 if pub<f['document_signed_date']:raise ValueError('publication before signature')
 if tuple((r['reported_ownership_pct'],r['reported_voting_pct']) for r in f['reported_rows'])!=tuple(v[1:] for v in WITNESS):raise ValueError('independent monthly source tuple mismatch')
 if (f['free_float_aggregate']['reported_ownership_pct'],f['free_float_aggregate']['reported_voting_pct'])!=('20.74','20.64'):raise ValueError('float witness mismatch')
 return dict(**f,record_id=k,attachment_id=SAMPLES[k][0],source_url=base.urls(k)[0],attachment_url=base.urls(k)[1],issuer_registry_id=base.REG,attachment_language='hu-HU',publication_display_local=local,source_document_publication_date=pub,publication_display_timezone=None,document_origin=origin,raw_metadata_sha256=base.sha(mt),raw_metadata_bytes=len(mt),raw_pdf_sha256=base.sha(raw),raw_pdf_bytes=len(raw),retrieved_at=at,source_vintage_available_from=at,source_payload_kind='transformed_redacted_factual_extract',related_original_record_id=linked,known_prior_same_asof_record_id=ORIGINAL,known_prior_same_asof_document_publication_date=ORIGINAL_PUB,original_report_publication_date=ORIGINAL_PUB if linked else None,latest_position_specific_amendment_date=None,position_amendment_not_inferred=True)
def parse_summary(p5,p6):
 a=norm(p5);t=norm(p6)
 if 'MBH Bank Nyrt.' not in a or LEI not in a or 'Közvetlen részvényesek 2026. szeptember 30-án:' not in t:
  raise ValueError('issuer/asof/LEI source anchor mismatch')
 start=t.split('Közvetlen részvényesek 2026. szeptember 30-án:',1)[1]
 part=start.split('Közvetett befolyással rendelkező személyek 2026. szeptember 30-án:',1)
 if len(part)!=2:raise ValueError('indirect boundary absent')
 direct,ind=part
 if not all(h in direct for h in ('Részvényes neve','Törzsrészvény (db)','Tulajdoni arány','Szavazati jog')):raise ValueError('direct table headers missing')
 # pdftotext puts wrapped employee-scheme label on both sides of numeric cells.
 for prefix,suffix in [('MBH Bank Munkavállalói Résztulajdonosi','Program Szervezet'),('MBH Bank Munkavállalói','Résztulajdonosi Program Szervezet'),('MBH Bank Munkavállalói Résztulajdonosi Program','Szervezet')]:
  direct=re.sub(re.escape(prefix)+r'\s+'+N+r'\s+'+PAIR+r'\s+'+re.escape(suffix),NAMES[-1]+r' \1 \2 \3',direct)
 rows=[]
 for label,expected in zip(NAMES,WITNESS):
  rr=re.findall(re.escape(label)+r'\s+'+N+r'\s+'+PAIR,direct)
  if len(rr)!=1:raise ValueError('direct row absent/ambiguous')
  n,p,v=rr[0];n=int(n.replace(' ','').replace('.',''));p=p.replace(',','.');v=v.replace(',','.')
  if (n,p,v)!=expected:raise ValueError('independent source tuple mismatch')
  rows.append(dict(reported_holder_name=label,reported_shares=n,reported_ownership_pct=p,reported_voting_pct=v))
 if len(re.findall(N+r'\s+'+PAIR,direct))!=7:raise ValueError('additional direct numerical rows')
 ind=ind.split('A Kibocsátó tudomása szerint',1)[0]
 relations=[]
 for actor,pct,holder in RELATIONS:
  # Only three explicit institutional labels are retained; all natural-person
  # names and unrelated report text are excluded from derived artifacts.
  m=re.findall(re.escape(actor)+r'\s+'+PCT+r'\s*%\s+'+re.escape(holder),ind)
  if len(m)!=1 or m[0].replace(',','.')!=pct:raise ValueError('institutional indirect relation absent/ambiguous')
  relations.append(dict(reported_indirect_actor=actor,reported_indirect_influence_pct=pct,reported_direct_holder=holder,metric='reported_ownership_or_voting_influence_not_ultimate_parent_or_direct_shares',canonical_parent_id=None,nonadditive=True))
 return dict(reported_rows=rows,indirect_entity_relationships=relations,reported_issuer_lei=LEI,reported_share_class='ordinary shares (törzsrészvény)',natural_person_rows_excluded=True,threshold_scope='issuer-disclosed direct and indirect >5% list, not complete register; printed 5.00% row retained')
def summary(k,raw,mt,at):
 local,pub,origin,_=meta(k,mt)
 f=parse_summary(raw_pdf(raw,5,5),raw_pdf(raw,6,6))
 return dict(**f,record_id=k,attachment_id=SAMPLES[k][0],source_url=base.urls(k)[0],attachment_url=base.urls(k)[1],issuer_registry_id=base.REG,reported_issuer_name=base.ISSUER,attachment_language='hu-HU',portfolio_as_of_date=ASOF,publication_display_local=local,source_document_publication_date=pub,publication_display_timezone=None,document_origin=origin,raw_metadata_sha256=base.sha(mt),raw_metadata_bytes=len(mt),raw_pdf_sha256=base.sha(raw),raw_pdf_bytes=len(raw),retrieved_at=at,source_vintage_available_from=at,source_payload_kind='transformed_redacted_factual_extract',bond_instrument_not_assigned_to_equity_positions=True,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None)
def stage_summary(f,root):
 payload=base.enc(f);sid=stable_id('source',SOURCE,f['record_id'],f['raw_pdf_sha256'],f['raw_metadata_sha256'])
 doc=dict(source_document_id=sid,source=SOURCE,jurisdiction='HU',source_url=f['source_url'],source_record_id=f['record_id'],source_sha256=base.sha(payload),raw_source_sha256=f['raw_pdf_sha256'],raw_source_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],source_payload_kind=f['source_payload_kind'],
 attribution='MBH Bank issuer equity summary embedded in debt final terms via MNB OAM; transformed factual extract, no raw PDF or personal details',license_url=base.HOME,license_status='conditional accurate factual extraction, attribution, transformations disclosed, no framing or third-party raw reuse',frequency='issuer_debt_final_terms_summary_asof_snapshot',coverage_type=f['threshold_scope'],source_document_publication_date=f['source_document_publication_date'],portfolio_as_of_date=ASOF,original_public_filing_date=None,latest_position_specific_amendment_date=None,retrieved_at=f['retrieved_at'],source_vintage_available_from=f['source_vintage_available_from'],source_named_rows=7,source_row_denominator=7,reported_indirect_entity_relationships=f['indirect_entity_relationships'],natural_person_rows_excluded=True)
 secid=stable_id('reported-issuer-equity-unresolved',SOURCE,f['issuer_registry_id'])
 sec=dict(security_id=secid,reported_issuer_name=f['reported_issuer_name'],reported_issuer_registry_id=f['issuer_registry_id'],reported_issuer_lei=f['reported_issuer_lei'],reported_isin=None,reported_share_class=f['reported_share_class'],canonical_security_id=None,source_document_id=sid,resolution_status='literal_ordinary_class_no_equity_ISIN_in_ownership_table_bond_ISIN_excluded')
 ents=[];positions=[];q=[]
 for n,r in enumerate(f['reported_rows'],1):
  eid=stable_id('source-reported-holder',sid,r['reported_holder_name']);pid=stable_id('position-observation',sid,eid,secid)
  ents.append(dict(entity_id=eid,reported_name=r['reported_holder_name'],source_document_id=sid,entity_type='issuer_reported_direct_legal_holder_not_beneficial',canonical_entity_id=None,ultimate_parent_id=None))
  positions.append(dict(position_id=pid,source_document_id=sid,source_record_id=f['record_id']+':'+str(n),source=SOURCE,holder_observation_id=eid,reported_holder_name=r['reported_holder_name'],security_id=secid,reported_issuer_name=f['reported_issuer_name'],reported_issuer_lei=f['reported_issuer_lei'],reported_isin=None,reported_share_class=f['reported_share_class'],ultimate_parent_id=None,parent_rollup_status='not_verified',shares=r['reported_shares'],ownership_percentage=r['reported_ownership_pct'],reported_voting_pct=r['reported_voting_pct'],ownership_denominator_shares=None,portfolio_as_of_date=ASOF,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,source_document_publication_date=f['source_document_publication_date'],source_vintage_available_from=f['source_vintage_available_from'],market_value=None,native_currency=None,frequency=doc['frequency'],coverage_type=doc['coverage_type'],aggregation_eligibility='withheld_source_class_and_same_asof_overlap_not_beneficial'))
  q.append(dict(source_document_id=sid,position_id=pid,reason='same_date_direct_legal_holder_class_overlap_unresolved_not_beneficial'))
 for r in f['indirect_entity_relationships']:q.append(dict(source_document_id=sid,reason='indirect_influence_not_direct_or_verified_parent_nonadditive',reported_indirect_actor=r['reported_indirect_actor'],reported_direct_holder=r['reported_direct_holder']))
 b=finalized_bundle(root,SOURCE,payload,'.json',doc,positions,ents,[sec],q,f['retrieved_at'])
 m=json.loads((b/'manifest.json').read_text())
 for name,x in m['files'].items():
  v=(b/name).read_bytes();assert base.sha(v)==x['sha256'] and len(v)==x['bytes']
  if x['rows'] is not None:assert len(v.splitlines())==x['rows']
 return dict(record_id=f['record_id'],bundle=str(b.relative_to(root)),manifest_sha256=base.sha((b/'manifest.json').read_bytes()),counts=m['counts'],raw_pdf_sha256=f['raw_pdf_sha256'],raw_pdf_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],portfolio_as_of_date=ASOF,source_document_publication_date=f['source_document_publication_date'],origin=f['document_origin'])
def stage(f,root):return base.stage(f,root) if f['record_id']==MONTHLY else stage_summary(f,root)
def replay(root,r):
 with tempfile.TemporaryDirectory() as td:
  t=Path(td)
  for item in r['staged']:
   b=root/'staged'/item['bundle'];f=json.loads((b/'source.json').read_text());assert stage(f,t)==item
   assert all(n.read_bytes()==(t/item['bundle']/n.name).read_bytes() for n in b.iterdir())
 return r
def batch(root):
 root.mkdir(parents=True,exist_ok=True);receipt=root/'receipt.json'
 if receipt.exists():return replay(root,json.loads(receipt.read_text()))
 r=dict(selected_documents=2,source_requests=0,maximum_network_attempts=8,canonical_eligible=0,canonical_merge_performed=False,market_denominator=None,raw_payload_redistributed=False,staged=[],failed=[])
 start=time.monotonic()
 for key in SAMPLES:
  hashes={}
  try:
   u,v=base.urls(key);r['source_requests']+=1;mt,_=base.get(u);hashes.update(raw_metadata_sha256=base.sha(mt),raw_metadata_bytes=len(mt));meta(key,mt);time.sleep(1)
   r['source_requests']+=1;raw,at=base.get(v);hashes.update(raw_pdf_sha256=base.sha(raw),raw_pdf_bytes=len(raw))
   parser=monthly if key==MONTHLY else summary;f=parser(key,raw,mt,at);assert parser(key,raw,mt,at)==f
   r['staged'].append(stage(f,root/'staged'))
  except Exception as e:r['failed'].append(dict(record_id=key,error=type(e).__name__+': '+str(e)[:120],**hashes))
  r['elapsed_seconds']=round(time.monotonic()-start,3);receipt.write_bytes(base.enc(r));time.sleep(1)
 return replay(root,r)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);args=p.parse_args();r=batch(args.output);print(json.dumps(r));raise SystemExit(0 if not r['failed'] else 2)
