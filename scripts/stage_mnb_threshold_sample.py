#!/usr/bin/env python3
"""Hungary MNB OAM: two predetermined threshold documents, redacted facts only.
No upstream source bytes, personal contacts, attachments or canonical writes are published.
"""
from __future__ import annotations
import argparse, hashlib, json, re, subprocess, tempfile, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from international_ownership_stage import finalized_bundle, stable_id, valid_isin, VisibleTextParser

SOURCE='mnb_oam_threshold_notice'
HOME='https://kozzetetelek.mnb.hu/en/kezdooldal'
GENERAL='https://www.mnb.hu/en/the-central-bank/practical-issues/disclaimer'
ROOT='https://kozzetetelek.mnb.hu'
LIMIT=8*1024*1024
SAMPLES={
 'K624939/2026':dict(doc_id='951936',issuer='W Solum Holding',reg='10387128',published='2026.12.21. 13:46:38',lang='en-GB',filename='20261221_Erste_bejelentes_EN.pdf'),
 'K625357/2026':dict(doc_id='951958',issuer='Eprolius Ingatlan',reg='27322695',published='2026.12.21. 15:30:06',lang='hu-HU',filename='Rendkivuli_kozzetetel_Tpt_61._-a_szerinti_kuszobatlepes_20261221.pdf'),
}

def sha(b):return hashlib.sha256(b).hexdigest()
def enc(o):return (json.dumps(o,sort_keys=True,ensure_ascii=False)+'\n').encode()
def urls(key):
 s=SAMPLES[key]
 return ROOT+'/kozzetetelek?viewid='+key, ROOT+'/downloadkozzetetel?did='+key+'&id='+s['doc_id']
def get(url):
 allowed={u for k in SAMPLES for u in urls(k)}
 if url not in allowed or urlsplit(url).hostname!='kozzetetelek.mnb.hu':raise ValueError('unapproved source URL')
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/'raw'
  # One GET. No redirect, alternate endpoint, authentication or automatic retry on source denial.
  proc=subprocess.run(['curl','--silent','--show-error','--max-time','40','--max-filesize',str(LIMIT),
                       '--write-out','%{http_code}','--output',str(p),url],capture_output=True,text=True,timeout=50)
  if proc.returncode or proc.stdout.strip()!='200':raise ValueError('source request failed: '+proc.stdout.strip())
  b=p.read_bytes()
  if not 0<len(b)<=LIMIT:raise ValueError('invalid source size')
  return b,datetime.now(timezone.utc).isoformat()
def metadata(key, raw):
 s=SAMPLES[key];p=VisibleTextParser();p.feed(raw.decode('utf-8','strict'));flat=' '.join(p.values)
 for v in (key,s['issuer'],s['reg'],s['published'],s['lang'],s['filename'],'Eredeti','jelentős szavazati jog birtoklására vonatkozó bejelentések'):
  if v not in flat:raise ValueError('metadata mismatch: field missing')
 if s['doc_id'] not in raw.decode('utf-8','strict'):raise ValueError('attachment ID not linked by source detail')
 return s
def pdf_text(raw):
 if not raw.startswith(b'%PDF-'):raise ValueError('not PDF')
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/'source.pdf';p.write_bytes(raw)
  return subprocess.run(['pdftotext','-layout',str(p),'-'],capture_output=True,check=True,timeout=30).stdout.decode('utf-8')
def parsed(key,meta,raw,received):
 s=metadata(key,meta); txt=pdf_text(raw); flat=' '.join(txt.split())
 f=dict(record_id=key,attachment_id=s['doc_id'],source_url=urls(key)[0],attachment_url=urls(key)[1],
        index_issuer=s['issuer'],issuer_registry_id=s['reg'],attachment_language=s['lang'],
        publication_display_local=s['published'],publication_display_timezone=None,document_origin='original_as_labelled_by_portal',
        raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta),raw_pdf_sha256=sha(raw),raw_pdf_bytes=len(raw),
        retrieved_at=received,source_vintage_available_from=received,source_payload_kind='transformed_redacted_factual_extract')
 if key=='K624939/2026':
  # Portal issuer and document issuer are explicitly different; never resolve via holder name/ticker.
  if "WABERER" not in flat.upper() or "HU0000120720" not in flat:raise ValueError('unrecognized mismatch document')
  f.update(hold_reason='portal_issuer_pdf_issuer_mismatch',attachment_issuer='Waberers International Nyrt.',attachment_isin='HU0000120720')
  return f
 if key!='K625357/2026':raise ValueError('unreviewed document')
 # Match the explicit direct-share narrative, legal holder, single ISIN, and repeated form post-event values.
 # All numeric values sourced from text; independently check both narrative and detailed table.
 name=re.search(r'az (Eprolius Hungary Zrt\.) közvetlen tulajdonban lévő részvénydarabszáma ([0-9 ]+) darabra nőtt',flat)
 dates=re.search(r'küszöbérték átlépésének vagy elérésének időpontja\S*:\s*(\d{4}\.\d{2}\.\d{2}\.)',flat)
 notice=re.search(r'küszöbérték átlépéséről (\d{4})\. december (\d{2})\. napján szerzett tudomást',flat)
 pct=re.search(r'(\d{1,3},\d{2})%-ra emelkedett (\d{1,3},\d{2})%-ról',flat)
 isins=set(re.findall(r'HU[0-9A-Z]{9}[0-9]',flat))
 row=re.findall(r'(?<![\d-])((?:\d{1,3}(?: \d{3})+|\d+))\s*db\s+((?:\d{1,3}(?: \d{3})+|\d+))\s*db\s+((?:\d{1,3}(?: \d{3})+|\d+))\s*db\s+((?:\d{1,3}(?: \d{3})+|\d+))\s*db\s+((?:\d{1,3}(?: \d{3})+|\d+))\s*db\s+(\d{1,3},\d{2})%\s+(0)%',flat)
 # The form and subtotal must agree; both direct shares and votes explicitly reported, zero indirect rights.
 if not (name and dates and notice and pct and isins=={'HU0000188776'} and valid_isin(next(iter(isins))) and len(row)==2 and row[0]==row[1]):
  raise ValueError('unrecognized or conflicting direct share disclosure')
 nums=[int(p.replace(' ','')) for p in row[0][:5]]
 if int(name[2].replace(' ',''))!=nums[2] or nums[2]!=nums[3] or pct[1]!=row[0][5] or nums[0]!=nums[1] or nums[4]!=0:
  raise ValueError('narrative/table inconsistency')
 event=datetime.strptime(dates[1],'%Y.%m.%d.').date().isoformat()
 learned=f'{notice[1]}-12-{notice[2]}'
 if not event<=learned<=received[:10]:raise ValueError('invalid event chronology')
 f.update(reported_issuer_name='Eprolius Ingatlan Nyrt.',reported_holder_name=name[1],reported_holder_company_registry_id='01-10-140062',
          reported_isin=next(iter(isins)),reported_share_class='A ordinary shares',
          reported_transaction_and_crossing_date=event,reported_holder_threshold_awareness_date=learned,
          reported_prior_direct_shares=str(nums[0]),reported_prior_direct_voting_rights=str(nums[1]),
          reported_direct_shares=str(nums[2]),reported_direct_voting_rights=str(nums[3]),reported_indirect_voting_rights=str(nums[4]),
          reported_direct_voting_pct=pct[1].replace(',','.'),reported_prior_voting_pct=pct[2].replace(',','.'))
 if f['reported_holder_company_registry_id'] not in flat or 'A sorozatú' not in flat or 'Törzsrészvény' not in flat:raise ValueError('missing explicit identity/class')
 return f
def stage(f,root):
 payload=enc(f); sid=stable_id('source',SOURCE,f['record_id'],f['raw_pdf_sha256'],f['raw_metadata_sha256'])
 doc=dict(source_document_id=sid,source=SOURCE,jurisdiction='HU',source_url=f['source_url'],source_record_id=f['record_id'],
          source_sha256=sha(payload),raw_source_sha256=f['raw_pdf_sha256'],raw_source_bytes=f['raw_pdf_bytes'],
          raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],
          source_payload_kind=f['source_payload_kind'],attribution='Magyar Nemzeti Bank (MNB) OAM; issuer notification facts transformed',
          license_url=HOME,license_status='conditional factual extraction; accuracy, transformation disclosure, no framing; third-party raw PDF withheld',
          frequency='event_driven_threshold_disclosure',coverage_type='threshold_disclosure_not_full_portfolio',
          retrieved_at=f['retrieved_at'],source_vintage_available_from=f['source_vintage_available_from'],
          source_document_publication_display=f['publication_display_local'],source_document_publication_display_timezone=None,
          portfolio_as_of_date=None,original_public_filing_date=None,latest_position_specific_amendment_date=None)
 pos=[];ents=[];secs=[]
 if 'hold_reason' in f:
  q=[dict(source_document_id=sid,reason=f['hold_reason'],index_issuer=f['index_issuer'],attachment_issuer=f['attachment_issuer'])]
 else:
  eid=stable_id('reported-holder',SOURCE,f['reported_holder_company_registry_id'])
  sec=stable_id('reported-security',SOURCE,f['reported_isin'])
  pid=stable_id('position-observation',sid,sec,eid)
  pos=[dict(position_id=pid,source_document_id=sid,source=SOURCE,frequency=doc['frequency'],holder_observation_id=eid,
           reported_holder_name=f['reported_holder_name'],security_id=sec,reported_issuer_name=f['reported_issuer_name'],
           reported_isin=f['reported_isin'],reported_share_class=f['reported_share_class'],ultimate_parent_id=None,
           portfolio_as_of_date=None,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,
           shares=f['reported_direct_shares'],direct_voting_rights=f['reported_direct_voting_rights'],
           indirect_voting_rights=f['reported_indirect_voting_rights'],reported_direct_voting_pct=f['reported_direct_voting_pct'],
           reported_prior_direct_shares=f['reported_prior_direct_shares'],reported_prior_direct_voting_rights=f['reported_prior_direct_voting_rights'],
           reported_prior_voting_pct=f['reported_prior_voting_pct'],reported_transaction_and_crossing_date=f['reported_transaction_and_crossing_date'],
           reported_holder_threshold_awareness_date=f['reported_holder_threshold_awareness_date'],
           source_vintage_available_from=f['source_vintage_available_from'],ownership_denominator_shares=None,native_currency=None,market_value=None,
           coverage_type=doc['coverage_type'],aggregation_eligibility='withheld_pending_canonical_identity_share_class_and_lineage')]
  ents=[dict(entity_id=eid,reported_name=f['reported_holder_name'],reported_company_registry_id=f['reported_holder_company_registry_id'],entity_type='reported_corporate_direct_holder',canonical_entity_id=None,ultimate_parent_id=None,source_document_id=sid)]
  secs=[dict(security_id=sec,reported_isin=f['reported_isin'],reported_issuer_name=f['reported_issuer_name'],reported_share_class=f['reported_share_class'],reported_issuer_registry_id=f['issuer_registry_id'],canonical_security_id=None,source_document_id=sid)]
  q=[dict(source_document_id=sid,position_id=pid,reason='threshold_event_not_full_portfolio_identity_amendment_and_denominator_unresolved')]
 b=finalized_bundle(root,SOURCE,payload,'.json',doc,pos,ents,secs,q,f['retrieved_at'])
 m=json.loads((b/'manifest.json').read_text())
 for n,r in {'source.json':payload,'source_documents.jsonl':enc(doc),'positions.jsonl':b''.join(enc(x) for x in pos),'entities.jsonl':b''.join(enc(x) for x in ents),'securities.jsonl':b''.join(enc(x) for x in secs),'quarantine.jsonl':b''.join(enc(x) for x in q)}.items():
  if (b/n).read_bytes()!=r or m['files'][n]['sha256']!=sha(r):raise ValueError('immutable stage mismatch')
 return dict(record_id=f['record_id'],bundle=str(b.relative_to(root)),manifest_sha256=sha((b/'manifest.json').read_bytes()),counts=m['counts'],raw_pdf_sha256=f['raw_pdf_sha256'],raw_pdf_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'])
def batch(root):
 root.mkdir(parents=True,exist_ok=True);receipt=root/'receipt.json'
 if receipt.exists():
  r=json.loads(receipt.read_text())
  for item in r['staged']:
   f=json.loads((root/'staged'/item['bundle']/'source.json').read_text())
   if stage(f,root/'staged')!=item:raise ValueError('replay mismatch')
  return r
 r=dict(source=SOURCE,selected_documents=2,market_denominator=None,canonical_eligible=0,canonical_merge_performed=False,
        raw_payload_redistributed=False,license_url=HOME,source_requests=0,staged=[],failed=[])
 for key in SAMPLES:
  hashes={}
  try:
   a,b=urls(key);r['source_requests']+=1;meta,_=get(a);hashes.update(metadata_sha256=sha(meta),metadata_bytes=len(meta))
   metadata(key,meta);time.sleep(1)
   r['source_requests']+=1;pdf,observed=get(b);hashes.update(pdf_sha256=sha(pdf),pdf_bytes=len(pdf))
   f=parsed(key,meta,pdf,observed)
   if parsed(key,meta,pdf,observed)!=f:raise ValueError('offline raw replay mismatch')
   r['staged'].append(stage(f,root/'staged'))
  except Exception as e:
   r['failed'].append(dict(record_id=key,error=type(e).__name__+': '+str(e)[:140],**hashes))
  receipt.write_bytes(enc(r));time.sleep(1)
 return r
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args()
 r=batch(a.output);print(json.dumps(r,indent=2,sort_keys=True))
 raise SystemExit(0 if len(r['staged'])==2 else 2)
