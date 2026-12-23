#!/usr/bin/env python3
"""Bounded MBH Bank issuer-reported monthly ownership structure, not registrar or portfolio.
MNB portal permits accurate factual reuse under conditions; preserve source facts only,
not third-party PDFs, contact info, logo, or personal holders. No canonical writes.
"""
from __future__ import annotations
import argparse, hashlib, json, re, subprocess, tempfile, time
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from international_ownership_stage import finalized_bundle, stable_id, VisibleTextParser

SOURCE='mnb_mbh_monthly_ownership_structure'
ROOT='https://kozzetetelek.mnb.hu'
HOME=ROOT+'/en/kezdooldal'
GENERAL='https://www.mnb.hu/en/the-central-bank/practical-issues/disclaimer'
REG='10011922'
ISSUER='MBH Bank Nyrt.'
LIMIT=4*1024*1024
SAMPLES={
    'K16194/2026': ('894716','2025-12-31','2026-01-12','IR-2025-03'),
    'K490542/2026': ('941123','2026-09-30','2026-10-02','IR-2026-164'),
    'K549980/2026': ('945115','2026-10-30','2026-11-06','IR-2026-182'),
    'K598012/2026': ('949299','2026-11-30','2026-12-04','IR-2026-207'),
}
MONTHS={v:i+1 for i,v in enumerate('január február március április május június július augusztus szeptember október november december'.split())}
HOLDERS=(
 'Zenith Asset Management Zrt.', 'Corvinus BHG Zrt.', 'CEE Horizon Capital Zrt.',
 'CEE Paramount Equity Zrt.', 'Hungary Apex Investments Zrt.', 'Pinnacle Asset Group Zrt.',
 'MBH Bank Munkavállalói Résztulajdonosi Program Szervezet',
)
DATE=r'(\d{4})\.\s*('+ '|'.join(MONTHS)+r')\s+(\d{1,2})'
PAIR=r'([0-9]{1,3},\d{2})\s+([0-9]{1,3},\d{2})'
def enc(obj):return (json.dumps(obj,sort_keys=True,ensure_ascii=False)+'\n').encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def urls(key):
 return ROOT+'/kozzetetelek?viewid='+key,ROOT+'/downloadkozzetetel?did='+key+'&id='+SAMPLES[key][0]
def get(url):
 if url not in {u for key in SAMPLES for u in urls(key)}:raise ValueError('source URL not allowlisted')
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/'raw'
  # Fixed, serial one GET per artifact; transient retries are bounded and only on timeout/5xx/429.
  # Do not follow redirects or bypass denial. curl retries transient issues, not HTTP 4xx except 408/429.
  proc=subprocess.run(['curl','--silent','--show-error','--max-time','30','--max-filesize',str(LIMIT),
    '--retry','1','--retry-max-time','45','--retry-delay','2','--write-out','%{http_code}','--output',str(p),url],
     capture_output=True,text=True,timeout=80)
  if proc.returncode or proc.stdout.strip()!='200':raise ValueError('source request failed: '+proc.stdout.strip())
  b=p.read_bytes()
  if not 0<len(b)<=LIMIT:raise ValueError('missing or oversized source')
  return b,datetime.now(timezone.utc).isoformat()
def hu_date(match):return date(int(match[1]),MONTHS[match[2]],int(match[3])).isoformat()
def metadata(key,raw):
 doc_id,asof,_,_=SAMPLES[key]
 s=raw.decode('utf-8','strict')
 p=VisibleTextParser();p.feed(s);flat=' '.join(p.values)
 if not all(x in flat for x in (key,'MBH Bank',REG,'hu-HU')):raise ValueError('portal issuer/link identity mismatch')
 if doc_id not in s:raise ValueError('attachment ID absent from portal detail')
 dates=re.findall(r'Publikálás dátuma\s*:\s*(\d{4}\.\d{2}\.\d{2}\.\s+\d{2}:\d{2}:\d{2})',flat)
 if len(dates)!=1:raise ValueError('publication display unknown/ambiguous')
 published=datetime.strptime(dates[0],'%Y.%m.%d. %H:%M:%S').date().isoformat()
 if published<asof:raise ValueError('publication display predates portfolio')
 origin=re.findall(r'Dokumentum eredete\s*:\s*(Eredeti|Módosított)',flat)
 if len(origin)!=1:raise ValueError('portal original/update label ambiguous')
 return dates[0],published,origin[0]
def pdf_text(raw):
 if not raw.startswith(b'%PDF-'):raise ValueError('not PDF')
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/'source.pdf';p.write_bytes(raw)
  return subprocess.run(['pdftotext','-layout',str(p),'-'],capture_output=True,check=True,timeout=30).stdout.decode('utf-8')
def parse_text(key,txt):
 doc_id,expected,issued,reference=SAMPLES[key]
 flat=' '.join(txt.split())
 title=re.search(r'Az MBH Bank Nyrt\. részvényesei a '+DATE+r'-i állapot szerint',flat)
 body=re.search(r'a '+DATE+r'\. napján hatályos részvényesi struktúráját',flat)
 signed=re.search(r'Budapest,\s*'+DATE+r'\.',flat)
 if not (title and body and signed and hu_date(title)==hu_date(body)==expected and hu_date(signed)==issued and reference in flat):
  raise ValueError('issuer/as-of/header/body/signature/reference mismatch')
 before,after=flat.split('Tulajdoni hányad (%)',1)
 if 'Szavazati jog (%)' not in after:raise ValueError('voting table header missing')
 # pdftotext -layout can put wrapped employee scheme title around numeric cells;
 # normalize that known label only and insist on exactly seven legal names plus two totals.
 table=after.split('Budapest,',1)[0].split('Szavazati jog (%)',1)[1]
 table=re.sub(r'MBH Bank Munkavállalói Résztulajdonosi Program '+PAIR+r' Szervezet',
     r'MBH Bank Munkavállalói Résztulajdonosi Program Szervezet \1 \2',table)
 table=re.sub(r'MBH Bank Munkavállalói '+PAIR+r' Résztulajdonosi Program Szervezet',
     r'MBH Bank Munkavállalói Résztulajdonosi Program Szervezet \1 \2',table)
 rows=[]
 for label in HOLDERS:
  values=re.findall(re.escape(label)+r'\s+'+PAIR,table)
  if len(values)!=1:raise ValueError('missing/ambiguous corporate or employee scheme row')
  rows.append(dict(reported_holder_name=label,reported_ownership_pct=values[0][0].replace(',','.'),reported_voting_pct=values[0][1].replace(',','.')))
 floatrow=re.findall(r'(Közkézhányad|Közkezhányad)\s+'+PAIR,table)
 total=re.findall(r'Összesen\s+'+PAIR,table)
 if len(floatrow)!=1 or total!=[('100,00','100,00')]:raise ValueError('missing float or totals')
 # Only eight classified source rows plus a total pair, no unconstrained extra row.
 if len(re.findall(PAIR,table))!=9:raise ValueError('unknown extra numerical row')
 float_label,a,b=floatrow[0];floating=dict(source_category=float_label,reported_ownership_pct=a.replace(',','.'),reported_voting_pct=b.replace(',','.'))
 for attr in ('reported_ownership_pct','reported_voting_pct'):
  nums=[Decimal(r[attr]) for r in [*rows,floating]]
  if not all(0<=n<=100 for n in nums) or abs(sum(nums)-100)>Decimal('0.04'):
   raise ValueError('ownership/vote percentage table does not reconcile within displayed rounding')
 return dict(portfolio_as_of_date=expected,document_signed_date=issued,reported_reference=reference,
  reported_issuer_name=ISSUER,reported_rows=rows,free_float_aggregate=floating,reported_total_ownership_pct='100.00',reported_total_voting_pct='100.00')
def parsed(key,meta,raw,received):
 published,publication_date,origin=metadata(key,meta)
 f=parse_text(key,pdf_text(raw))
 if publication_date<f['document_signed_date']:raise ValueError('portal publication before signed document')
 return dict(**f,record_id=key,attachment_id=SAMPLES[key][0],source_url=urls(key)[0],attachment_url=urls(key)[1],
  issuer_registry_id=REG,attachment_language='hu-HU',publication_display_local=published,
  source_document_publication_date=publication_date,publication_display_timezone=None,document_origin=origin,
  raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta),raw_pdf_sha256=sha(raw),raw_pdf_bytes=len(raw),
  retrieved_at=received,source_vintage_available_from=received,source_payload_kind='transformed_redacted_factual_extract')
def stage(f,root):
 payload=enc(f);sid=stable_id('source',SOURCE,f['record_id'],f['raw_pdf_sha256'],f['raw_metadata_sha256'])
 doc=dict(source_document_id=sid,source=SOURCE,jurisdiction='HU',source_url=f['source_url'],source_record_id=f['record_id'],
  source_sha256=sha(payload),raw_source_sha256=f['raw_pdf_sha256'],raw_source_bytes=f['raw_pdf_bytes'],
  raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],
  source_payload_kind=f['source_payload_kind'],attribution='MBH Bank issuer-declared shareholder structure via Magyar Nemzeti Bank OAM; transformed factual extract',
  license_url=HOME,license_status='conditional factual extraction; source attribution, accuracy, transformations disclosed, no framing; third-party raw PDF withheld',
  source_frequency='monthly_issuer_snapshot',frequency='monthly_issuer_snapshot',coverage_type='issuer_reported_named_shareholders_and_free_float_not_beneficial_or_fund_portfolio',
  retrieved_at=f['retrieved_at'],source_vintage_available_from=f['source_vintage_available_from'],
  document_signed_date=f['document_signed_date'],source_document_publication_date=f['source_document_publication_date'],
  source_document_publication_display=f['publication_display_local'],source_document_publication_display_timezone=None,
  source_document_origin=f['document_origin'],portfolio_as_of_date=f['portfolio_as_of_date'],original_public_filing_date=None,
  latest_position_specific_amendment_date=None,source_row_denominator=8,source_named_rows=7,
  source_free_float_aggregate=f['free_float_aggregate'],reported_total_ownership_pct=f['reported_total_ownership_pct'],reported_total_voting_pct=f['reported_total_voting_pct'])
 secid=stable_id('reported-issuer-equity-unresolved',SOURCE,f['issuer_registry_id'])
 secs=[dict(security_id=secid,reported_issuer_name=f['reported_issuer_name'],reported_issuer_registry_id=f['issuer_registry_id'],
  reported_isin=None,reported_share_class=None,canonical_security_id=None,source_document_id=sid,
  resolution_status='security_share_class_not_in_this_document')]
 pos=[];ents=[];q=[]
 for i,r in enumerate(f['reported_rows'],1):
  eid=stable_id('source-reported-holder',sid,r['reported_holder_name'])
  pid=stable_id('position-observation',sid,eid,secid)
  ents.append(dict(entity_id=eid,reported_name=r['reported_holder_name'],source_document_id=sid,
   entity_type='issuer_reported_shareholder_legal_name_not_beneficial_owner',canonical_entity_id=None,ultimate_parent_id=None))
  pos.append(dict(position_id=pid,source_document_id=sid,source_record_id=f['record_id']+':'+str(i),source=SOURCE,
   holder_observation_id=eid,reported_holder_name=r['reported_holder_name'],security_id=secid,reported_issuer_name=f['reported_issuer_name'],
   reported_isin=None,reported_share_class=None,ultimate_parent_id=None,parent_rollup_status='not_verified',
   ownership_percentage=r['reported_ownership_pct'],reported_voting_pct=r['reported_voting_pct'],ownership_denominator_shares=None,
   portfolio_as_of_date=f['portfolio_as_of_date'],original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,
   source_document_publication_date=f['source_document_publication_date'],source_vintage_available_from=f['source_vintage_available_from'],
   shares=None,market_value=None,native_currency=None,frequency=doc['frequency'],coverage_type=doc['coverage_type'],
   aggregation_eligibility='withheld_reported_shareholder_identity_class_and_lineage_not_beneficial'))
  q.append(dict(source_document_id=sid,position_id=pid,reason='issuer_reported_shareholder_percent_only_no_beneficial_identity_or_quantity'))
 q.append(dict(source_document_id=sid,reason='free_float_category_not_an_identified_holder',source_category=f['free_float_aggregate']['source_category']))
 b=finalized_bundle(root,SOURCE,payload,'.json',doc,pos,ents,secs,q,f['retrieved_at'])
 m=json.loads((b/'manifest.json').read_text())
 for n,r in {'source.json':payload,'source_documents.jsonl':enc(doc),'positions.jsonl':b''.join(enc(x) for x in pos),'entities.jsonl':b''.join(enc(x) for x in ents),'securities.jsonl':b''.join(enc(x) for x in secs),'quarantine.jsonl':b''.join(enc(x) for x in q)}.items():
  if (b/n).read_bytes()!=r or m['files'][n]['sha256']!=sha(r):raise ValueError('immutable stage mismatch')
 return dict(record_id=f['record_id'],bundle=str(b.relative_to(root)),manifest_sha256=sha((b/'manifest.json').read_bytes()),counts=m['counts'],
  raw_pdf_sha256=f['raw_pdf_sha256'],raw_pdf_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],
  portfolio_as_of_date=f['portfolio_as_of_date'],document_signed_date=f['document_signed_date'],source_document_publication_date=f['source_document_publication_date'],
  origin=f['document_origin'])
def batch(root):
 root.mkdir(parents=True,exist_ok=True);receipt=root/'receipt.json'
 if receipt.exists():
  r=json.loads(receipt.read_text())
  for item in r['staged']:
   f=json.loads((root/'staged'/item['bundle']/'source.json').read_text())
   if stage(f,root/'staged')!=item:raise ValueError('replay mismatch')
  return r
 r=dict(source=SOURCE,selected_documents=len(SAMPLES),market_denominator=None,canonical_eligible=0,canonical_merge_performed=False,
  raw_payload_redistributed=False,license_url=HOME,source_requests=0,maximum_network_attempts=16,staged=[],failed=[])
 start=time.monotonic()
 for key in SAMPLES:
  hashes={}
  try:
   a,b=urls(key);r['source_requests']+=1;meta,_=get(a);hashes.update(metadata_sha256=sha(meta),metadata_bytes=len(meta))
   metadata(key,meta);time.sleep(1)
   r['source_requests']+=1;pdf,observed=get(b);hashes.update(pdf_sha256=sha(pdf),pdf_bytes=len(pdf))
   f=parsed(key,meta,pdf,observed)
   if parsed(key,meta,pdf,observed)!=f:raise ValueError('raw offline replay mismatch')
   r['staged'].append(stage(f,root/'staged'))
  except Exception as e:
   r['failed'].append(dict(record_id=key,error=type(e).__name__+': '+str(e)[:120],**hashes))
  r['elapsed_seconds']=round(time.monotonic()-start,2)
  receipt.write_bytes(enc(r));time.sleep(1)
 return r
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args()
 r=batch(a.output);print(json.dumps(r,indent=2,sort_keys=True));raise SystemExit(0 if len(r['staged'])==len(SAMPLES) else 2)
