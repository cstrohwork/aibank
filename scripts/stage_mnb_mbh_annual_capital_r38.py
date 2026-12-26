#!/usr/bin/env python3
"""Bounded MNB issuer annual ownership table / capital denominator source stage.

Original/modified annual reports remain distinct immutable document versions.
No raw PDFs/HTML, no individual persons or contact details redistributed. Capital
snapshots are reference evidence, not investor positions. No canonical writes.
"""
from __future__ import annotations
import argparse, hashlib, json, re, subprocess, tempfile, time
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from international_ownership_stage import finalized_bundle, stable_id, valid_isin, VisibleTextParser

ROOT='https://kozzetetelek.mnb.hu'
LICENSE=ROOT+'/en/kezdooldal'
REG='10011922'
ISSUER='MBH Bank Nyrt.'
ANNUAL='mnb_mbh_annual_issuer_ownership'
CAPITAL='mnb_mbh_issuer_capital_denominator'
ANNUALS={
 'K180315/2026':('906065','2025-12-31','2026-04-02','Eredeti','K210489/2026','hu-HU'),
 'K210489/2026':('909449','2025-12-31','2026-04-21','Módosított','K180315/2026','hu-HU'),
}
CAPITALS={
 'K176952/2026':('905358','2026-03-31','2026-04-01','Eredeti',None,'hu-HU'),
 'K330407/2026':('926109','2026-06-30','2026-07-01','Eredeti',None,'en-GB'),
}
SAMPLES={**ANNUALS,**CAPITALS}
NAMES=('Zenith Asset Management Zrt.','Corvinus BHG Zrt.','CEE Horizon Capital Zrt.','CEE Paramount Equity Zrt.','Hungary Apex Investments Zrt.','Pinnacle Asset Group Zrt.','MBH Bank MRP Szervezet')
HEADING='alábbiak szerint alakult 2025. december 31-én:'
Q=r'(\d{1,3}(?:[ .]\d{3})+|\d{1,3})'
P=r'(\d{1,3}(?:[,.]\d{1,2})?)\s*%'
FOUR=r'(\d{1,3}(?:[ .]\d{3}){2})\s+(\d{1,3}(?:[ .]\d{3}){3})\s+'+P+r'\s+'+P
def enc(x):return (json.dumps(x,sort_keys=True,ensure_ascii=False)+'\n').encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()
def flat(s):return ' '.join(s.split())
def num(s):return int(s.replace(' ','').replace('.',''))
def pct(s):return format(Decimal(s.replace(',','.')).quantize(Decimal('.01')),'f')
def ratio(n,d):return format((Decimal(n)*100/Decimal(d)).quantize(Decimal('.01'),rounding=ROUND_HALF_UP),'f')
def urls(k):
 return ROOT+'/kozzetetelek?viewid='+k,ROOT+'/downloadkozzetetel?did='+k+'&id='+SAMPLES[k][0]
def get(u):
 if u not in {v for k in SAMPLES for v in urls(k)}:raise ValueError('URL not approved')
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/'raw'
  x=subprocess.run(['curl','--silent','--show-error','--max-time','30','--max-filesize',str(8*1024*1024),'--retry','1','--retry-max-time','45','--retry-delay','2','--write-out','%{http_code}','--output',str(p),u],capture_output=True,text=True,timeout=80)
  if x.returncode or x.stdout.strip()!='200':raise ValueError('source HTTP/curl failure '+x.stdout.strip()+':'+str(x.returncode))
  raw=p.read_bytes()
  if not 0<len(raw)<=8*1024*1024:raise ValueError('bounded source size failure')
  return raw,now()
def metadata(k,raw):
 aid,asof,pub,origin,related,lang=SAMPLES[k]
 s=raw.decode('utf-8','strict');p=VisibleTextParser();p.feed(s);f=flat(' '.join(p.values))
 if not all(x in f for x in (k,'MBH Bank',REG,lang)) or aid not in s:raise ValueError('identity / attachment mismatch')
 if related and related not in f:raise ValueError('publication lineage link mismatch')
 if k in ANNUALS and 'éves rendes közgyűlésének dokumentumai' not in f:raise ValueError('AGM scope mismatch')
 if k in CAPITALS and 'szavazati jogok száma és alaptőke nagysága' not in f.casefold():raise ValueError('capital subject mismatch')
 ds=re.findall(r'Publikálás dátuma\s*:\s*(\d{4}\.\d{2}\.\d{2}\.\s+\d{1,2}:\d{2}:\d{2})',f)
 vs=re.findall(r'Dokumentum eredete\s*:\s*(Eredeti|Módosított)',f)
 if len(ds)!=1 or vs!=[origin] or datetime.strptime(ds[0],'%Y.%m.%d. %H:%M:%S').date().isoformat()!=pub:raise ValueError('publication date/origin mismatch')
 return ds[0]
def pdf(raw,p1,p2):
 if not raw.startswith(b'%PDF-'):raise ValueError('not PDF')
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/'f.pdf';p.write_bytes(raw)
  return subprocess.run(['pdftotext','-f',str(p1),'-l',str(p2),'-layout',str(p),'-'],capture_output=True,check=True,timeout=30).stdout.decode()
def rows_annual(txt,indirect):
 t=flat(txt)
 if t.count(HEADING)!=1 or '2025. december 31.' not in t or 'MBH Bank Nyrt.' not in t:raise ValueError('annual issuer/asof heading absent')
 tab=t.split(HEADING,1)[1].split('*A leányvállalat',1)[0]
 if not all(x in tab for x in ('Tulajdonos','darabszáma','össznévértéke (Ft)','Tulajdoni','Szavazati')):raise ValueError('annual table headers mismatch')
 def one(name):
  matches=re.findall(re.escape(name)+r'\s*\**\s+'+FOUR,tab)
  if len(matches)!=1:raise ValueError('annual table named row missing/ambiguous')
  a,b,c,d=matches[0]
  return dict(reported_holder_name=name,reported_shares=num(a),reported_nominal_value_huf=num(b),reported_ownership_pct=pct(c),reported_voting_pct=pct(d))
 rows=[one(n) for n in NAMES];free=one('Közkézhányad mértéke');total=one('Összesen')
 if len(re.findall(FOUR,tab))!=9 or len(re.findall(P,tab))!=18:raise ValueError('unexpected numeric lines in selected annual table')
 if total['reported_ownership_pct']!='100.00' or total['reported_voting_pct']!='100.00':raise ValueError('total pct invalid')
 for row in [*rows,free,total]:
  if row['reported_shares']<=0 or row['reported_nominal_value_huf']!=row['reported_shares']*1000 or ratio(row['reported_shares'],total['reported_shares'])!=row['reported_ownership_pct']:raise ValueError('quantity/nominal/ownership ratio mismatch')
 for a in ('reported_shares','reported_nominal_value_huf'):
  if sum(x[a] for x in [*rows,free])!=total[a]:raise ValueError('annual denominator mismatch')
 for a in ('reported_ownership_pct','reported_voting_pct'):
  if abs(sum(Decimal(x[a]) for x in [*rows,free])-100)>Decimal('.04'):raise ValueError('pct sum mismatch')
 # Only public institutional relationships; natural-person names or links not exported.
 x=flat(indirect)
 if 'Közvetett befolyással rendelkező személyek 2025. december 31-én' not in x:raise ValueError('indirect scope not found')
 rel=[]
 for n,target in (('Magyar Állam','Corvinus BHG Zrt.'),('PLSC Ingatlankezelő Zrt.','CEE Paramount Equity Zrt.')):
  m=re.findall(re.escape(n)+r'\s*[3]?\s*'+P+r'\s+'+re.escape(target),x)
  if len(m)!=1:raise ValueError('institutional indirect influence row missing/ambiguous')
  rel.append(dict(reported_indirect_actor=n,reported_direct_holder=target,reported_indirect_influence_pct=pct(m[0]),metric='ownership_or_voting_influence_not_direct_shares',nonadditive=True,canonical_parent_id=None))
 return dict(reported_rows=rows,free_float_aggregate=free,reported_total=total,indirect_entity_context=rel,natural_person_rows_excluded=True,free_float_includes_reported_indirect_legal_entities=True,source_differentiates_legal_and_ifrs_treasury_treatment=True)
def capital(k,txt):
 Q=r'(\d{1,3}(?:\.\d{3})+|\d+)(?![\d.])'
 t=flat(txt); hu=SAMPLES[k][-1]=='hu-HU'
 date=('2026. március 31-én' if hu else '30 June 2026')
 name=('MBH Bank Nyrt.' if hu else 'MBH Bank Plc.')
 if t.count(date)<2 or name not in t:raise ValueError('capital issuer/asof mismatch')
 # Source explicitly prints the class, legal issued count, votes and two treasury compartments.
 class_pat=r'„A” sorozatú törzsrészvény' if hu else r'Series „A” ordinary shares'
 p=r'HU0000139761\s+'+Q+r'\s+'+Q+r'\s+'+Q
 matches=re.findall(class_pat+r'\s+'+p,t)
 if len(matches)!=1 or not valid_isin('HU0000139761'):raise ValueError('capital share class absent/ambiguous')
 nominal,issued,total=map(num,matches[0])
 v=re.findall(class_pat+r'\s+'+Q+r'\s+'+Q+r'\s+(\d+)\s+'+Q,t)
 if len(v)!=1:raise ValueError('capital votes row mismatch')
 issued2,eligible,per,votes=map(num,v[0])
 c1=r'\(Társasági szinten\)' if hu else r'\(Company\)'
 c2=r'\(Leányvállalatok\)' if hu else r'\(Subsidiaries\)'
 a=re.findall(c1+r'\s*'+Q,t);b=re.findall(c2+r'\s*'+Q,t)
 total_label='ÖSSZESEN:' if hu else 'TOTAL'
 m=re.findall(re.escape(total_label)+r'\s+'+Q+r'\s+'+Q+r'\s+'+Q+r'\s+'+Q,t)
 if len(a)!=1 or len(b)!=1 or len(m)!=1:raise ValueError('treasury or total cells missing')
 company=num(a[0]);subs=num(b[0]);ti,te,tv,tt=map(num,m[0])
 if not (nominal*issued==total and issued==issued2==ti and eligible==te and votes==tv==eligible*per and 0<=company+subs==tt<=issued):raise ValueError('capital arithmetic mismatch')
 return dict(reported_isin='HU0000139761',reported_share_class='Series A ordinary',reported_native_nominal_currency='HUF',reported_nominal_value_per_share=nominal,reported_issued_shares=issued,reported_share_capital_huf=total,reported_shares_with_voting_right=eligible,reported_votes_per_share=per,reported_total_voting_rights=votes,reported_company_treasury_shares=company,reported_subsidiary_treasury_shares=subs,reported_total_treasury_shares=tt,net_voting_denominator_verified=None)
def parsed(k,meta,raw,at):
 display=metadata(k,meta);aid,asof,pub,origin,related,lang=SAMPLES[k]
 # Never retain whole raw report/PDF/contact data.
 data=rows_annual(pdf(raw,13,13),pdf(raw,14,14)) if k in ANNUALS else capital(k,pdf(raw,1,1))
 return dict(record_id=k,attachment_id=aid,source_url=urls(k)[0],attachment_url=urls(k)[1],source_document_publication_date=pub,publication_display_local=display,publication_display_timezone=None,origin=origin,related_document_id=related,attachment_language=lang,reported_issuer_registry_id=REG,reported_issuer_name=ISSUER,actual_as_of_date=asof,original_report_publication_date='2026-04-02' if k in ANNUALS else None,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta),raw_pdf_sha256=sha(raw),raw_pdf_bytes=len(raw),retrieved_at=at,source_vintage_available_from=at,source_payload_kind='transformed_redacted_factual_extract',facts=data)
def stage(f,root):
 annual=f['record_id'] in ANNUALS;source=ANNUAL if annual else CAPITAL;data=f['facts'];p=enc(f)
 sid=stable_id('source',source,f['record_id'],f['raw_pdf_sha256'],f['raw_metadata_sha256'])
 frequency='annual_financial_report' if annual else 'monthly_issuer_share_capital'
 coverage='issuer_reported_named_shareholders_not_beneficial_or_complete_census' if annual else 'issuer_reported_capital_reference_not_holding'
 doc=dict(source_document_id=sid,source=source,source_url=f['source_url'],source_record_id=f['record_id'],jurisdiction='HU',
  source_sha256=sha(p),raw_source_sha256=f['raw_pdf_sha256'],raw_source_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],
  source_payload_kind=f['source_payload_kind'],attribution='MBH Bank through Magyar Nemzeti Bank OAM; transformed factual extract',license_url=LICENSE,
  license_status='conditional factual reuse; accuracy, attribution, transformation disclosed, no framing, third-party raw PDF withheld',frequency=frequency,coverage_type=coverage,portfolio_as_of_date=f['actual_as_of_date'] if annual else None,
  denominator_as_of_date=f['actual_as_of_date'],source_document_publication_date=f['source_document_publication_date'],source_document_publication_display=f['publication_display_local'],source_document_publication_display_timezone=None,source_document_origin=f['origin'],original_report_publication_date=f['original_report_publication_date'],related_document_id=f['related_document_id'],original_public_filing_date=None,latest_position_specific_amendment_date=None,retrieved_at=f['retrieved_at'],source_vintage_available_from=f['source_vintage_available_from'],source_row_denominator=8 if annual else 1)
 secid=stable_id('source-issuer-equity-reference',sid,REG)
 sec=dict(security_id=secid,reported_issuer_name=ISSUER,reported_issuer_registry_id=REG,reported_isin=None if annual else data['reported_isin'],reported_share_class=None if annual else data['reported_share_class'],canonical_security_id=None,source_document_id=sid,resolution_status='issuer_reference_only_not_canonical')
 pos=[]; ents=[]; qs=[]
 if annual:
  doc['reported_total']=data['reported_total'];doc['reported_free_float_aggregate']=data['free_float_aggregate'];doc['reported_indirect_entity_context']=data['indirect_entity_context'];doc['natural_person_rows_excluded']=True
  for n,row in enumerate(data['reported_rows'],1):
   eid=stable_id('source-holder',sid,row['reported_holder_name']);pid=stable_id('source-position',sid,eid,secid)
   ents.append(dict(entity_id=eid,reported_name=row['reported_holder_name'],source_document_id=sid,entity_type='issuer_reported_legal_holder_not_beneficial',canonical_entity_id=None,ultimate_parent_id=None))
   pos.append(dict(position_id=pid,source_document_id=sid,source_record_id=f['record_id']+':'+str(n),source=source,frequency=frequency,coverage_type=coverage,holder_observation_id=eid,reported_holder_name=row['reported_holder_name'],security_id=secid,reported_issuer_name=ISSUER,reported_isin=None,reported_share_class=None,ultimate_parent_id=None,
    portfolio_as_of_date=f['actual_as_of_date'],shares=row['reported_shares'],ownership_percentage=row['reported_ownership_pct'],reported_voting_pct=row['reported_voting_pct'],ownership_denominator_shares=data['reported_total']['reported_shares'],
    reported_nominal_value=row['reported_nominal_value_huf'],reported_nominal_currency='HUF',native_currency=None,market_value=None,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,source_document_publication_date=f['source_document_publication_date'],original_report_publication_date=f['original_report_publication_date'],source_vintage_available_from=f['source_vintage_available_from'],aggregation_eligibility='withheld_issuer_reported_holder_no_canonical_identity_or_lineage'))
   qs.append(dict(source_document_id=sid,position_id=pid,reason='issuer_legal_name_not_beneficial_class_parent_and_overlap_unresolved'))
  qs.append(dict(source_document_id=sid,reason='free_float_aggregate_not_named_holding_includes_indirect_entities'))
  for x in data['indirect_entity_context']: qs.append(dict(source_document_id=sid,reason='nonadditive_indirect_influence_not_position_or_ultimate_parent',reported_indirect_actor=x['reported_indirect_actor'],reported_direct_holder=x['reported_direct_holder']))
 else:
  sec.update(data);sec['denominator_as_of_date']=f['actual_as_of_date']
  qs.append(dict(source_document_id=sid,reason='capital_denominator_reference_only_no_holdings_or_inferred_voting_basis'))
 b=finalized_bundle(root,source,p,'.json',doc,pos,ents,[sec],qs,f['retrieved_at'])
 m=json.loads((b/'manifest.json').read_text())
 for name,x in m['files'].items():
  raw=(b/name).read_bytes();assert sha(raw)==x['sha256'] and len(raw)==x['bytes']
  if x['rows'] is not None:assert len(raw.splitlines())==x['rows']
 return dict(record_id=f['record_id'],bundle=str(b.relative_to(root)),manifest_sha256=sha((b/'manifest.json').read_bytes()),counts=m['counts'],actual_as_of_date=f['actual_as_of_date'],source_document_publication_date=f['source_document_publication_date'],raw_pdf_sha256=f['raw_pdf_sha256'],raw_pdf_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],source_vintage_available_from=f['source_vintage_available_from'],source_url=f['source_url'],attachment_url=f['attachment_url'],origin=f['origin'],related_document_id=f['related_document_id'])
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
 r=dict(selected_documents=len(SAMPLES),source_requests=0,maximum_network_attempts=16,canonical_eligible=0,canonical_merge_performed=False,market_denominator=None,raw_payload_redistributed=False,staged=[],failed=[])
 start=time.monotonic()
 for key in SAMPLES:
  hashes={}
  try:
   u,v=urls(key);r['source_requests']+=1;meta,_=get(u);hashes.update(raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta));metadata(key,meta);time.sleep(1)
   r['source_requests']+=1;raw,at=get(v);hashes.update(raw_pdf_sha256=sha(raw),raw_pdf_bytes=len(raw));f=parsed(key,meta,raw,at);assert parsed(key,meta,raw,at)==f;r['staged'].append(stage(f,root/'staged'))
  except Exception as e: r['failed'].append(dict(record_id=key,error=type(e).__name__+': '+str(e)[:100],**hashes))
  r['elapsed_seconds']=round(time.monotonic()-start,3);receipt.write_bytes(enc(r));time.sleep(1)
 return replay(root,r)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=batch(a.output);print(json.dumps(r,indent=2));raise SystemExit(0 if not r['failed'] else 2)
