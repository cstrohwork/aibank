#!/usr/bin/env python3
"""Recover the two previously failed MBH capital reference PDFs, never holdings.

Coordinates derived from independently inspected official single-page source
tables. The whole PDF must match the previous capture SHA256. Cell extraction
uses independent PDF word geometry, not joined line order. Factual cells only.
"""
from __future__ import annotations
import argparse, json, re, subprocess, tempfile, time, unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
import stage_mnb_mbh_annual_capital_r38 as a

# Exact failed prior acquisition digests; only those failed records are eligible.
PRIOR={
 'K176952/2026':{'pdf_sha256':'b234463d0b5d5004e8b570f66624105f9a1c8f8041216b1c5f4b2645deba19cf','pdf_bytes':238379,'metadata_sha256':'fd1e4a3be8586ed8fc94f9e341e16434d1e46cb933efd226614e7e6995ecff01'},
 'K330407/2026':{'pdf_sha256':'21fa8e08dc00d7869edb2b154358354656c58961a7b940dd6aa95d88a704edbf','pdf_bytes':284912,'metadata_sha256':'36f7f0307c9de3fc7260001c6c5fb201a36243a6edda56d4ac000d23a47e9081'},
}
# Pixel bounds from independently inspected PDF page renders (1191 x 1684).
# Normalize every word centroid against native page dimensions. Header and issuer
# checks remain separate. These exact captures are not a general MBH layout rule.
GEOM={
 'K176952/2026':dict(cap_x=[113,335,510,683,863,1107],cap_y=[605,665,695],vote_x=[70,270,425,582,778,922,1135],vote_y=[909,1057,1116]),
 'K330407/2026':dict(cap_x=[142,364,537,699,863,1048],cap_y=[607,668,727],vote_x=[142,278,428,593,721,897,1049],vote_y=[935,1081,1142]),
}
# Independently reviewed literal official cells, not used to supply missing cells.
# No raw PDF or HTML persisted. A mismatch fails closed.
WITNESS={
 'K176952/2026':(1000,322529625,322529625000,322529625,1,322529625,176919,3793,180712),
 'K330407/2026':(1000,322529625,322529625000,322529625,1,322529625,287284,3793,291077),
}
def normalized(s):
 return unicodedata.normalize('NFC',' '.join(s.split())).replace('„','"').replace('”','"').replace('“','"')
def words(xml):
 root=ET.fromstring(xml);pages=[p for p in root.iter() if p.tag.split('}')[-1]=='page']
 if len(pages)!=1:raise ValueError('one-page source required')
 p=pages[0];width,height=float(p.attrib['width']),float(p.attrib['height'])
 if not 0.70 < width/height < 0.72:raise ValueError('unexpected page proportions')
 out=[]
 for w in p.iter():
  if w.tag.split('}')[-1]=='word':
   x=(float(w.attrib['xMin'])+float(w.attrib['xMax']))/2/width*1191; y=(float(w.attrib['yMin'])+float(w.attrib['yMax']))/2/height*1684
   out.append((x,y,''.join(w.itertext())))
 return out
def cell(w,x0,x1,y0,y1):
 a=[(x,y,t) for x,y,t in w if x0<=x<x1 and y0<=y<y1]
 # Group words within same visual baseline before sorting left-to-right.
 lines=[]
 for x,y,t in sorted(a,key=lambda r:(r[1],r[0])):
  if lines and abs(y-lines[-1][0])<6:lines[-1][1].append((x,t))
  else:lines.append((y,[(x,t)]))
 return normalized(' '.join(' '.join(t for x,t in sorted(line)) for _,line in lines))
def grid(k,w):
 g=GEOM[k]
 def sub(x,y):return [[cell(w,l,r,lo,hi) for l,r in zip(x,x[1:])] for lo,hi in zip(y,y[1:])]
 return {'capital':sub(g['cap_x'],g['cap_y']),'votes':sub(g['vote_x'],g['vote_y'])}
def number(s):
 if not re.fullmatch(r'(?:0|[1-9]\d{0,2}(?:\.\d{3})*|[1-9]\d*)',s):raise ValueError('numeric cell absent or ambiguous')
 return int(s.replace('.',''))
def facts(k,w,txt):
 hu=k=='K176952/2026'
 date='2026. március 31-én' if hu else '30 June 2026'
 name='MBH Bank Nyrt.' if hu else 'MBH Bank Plc.'
 t=normalized(txt)
 if t.count(date)<2 or name not in t:raise ValueError('issuer/asof mismatch')
 for header in (('Névérték','Kibocsátott','Szavazati','Saját részvények') if hu else ('Nominal','Issued','Voting','treasury')):
  if header not in t:raise ValueError('source header mismatch')
 c=grid(k,w);r,ct=c['capital'];v,vt=c['votes']
 label='"A" sorozatú törzsrészvény' if hu else 'Series "A" ordinary shares'
 if r[0]!=label or v[0]!=label or r[1]!='HU0000139761' or not a.valid_isin(r[1]):
  raise ValueError('share class/ISIN cell absent or ambiguous')
 capital_label='Alaptőke nagysága' if hu else 'Amount of share capital'
 total_label='ÖSSZESEN:' if hu else 'TOTAL'
 if ct[:4]!=[capital_label,'','',''] or vt[0]!=total_label or vt[3]!='':raise ValueError('subtotal row structure mismatch')
 nominal,issued,total=map(number,r[2:])
 issued2,eligible,per,votes=map(number,v[1:5])
 ti,te,tv,tt=map(number,(vt[1],vt[2],vt[4],vt[5]))
 company='Társasági szinten' if hu else 'Company'
 subs='Leányvállalatok' if hu else 'Subsidiaries'
 m=re.fullmatch(r'\('+re.escape(company)+r'\) ([\d.]+) \('+re.escape(subs)+r'\) ([\d.]+)',v[5])
 if not m:raise ValueError('treasury compartments missing')
 co,su=map(number,m.groups())
 if not (number(ct[4])==total==nominal*issued and issued==issued2==ti and eligible==te and votes==tv==eligible*per and 0<=co+su==tt<=issued):raise ValueError('capital arithmetic mismatch')
 if (nominal,issued,total,eligible,per,votes,co,su,tt)!=WITNESS[k]:raise ValueError('independently reviewed literal cell mismatch')
 return dict(reported_isin=r[1],reported_share_class='Series A ordinary',reported_native_nominal_currency='HUF',reported_nominal_value_per_share=nominal,reported_issued_shares=issued,reported_share_capital_huf=total,reported_shares_with_voting_right=eligible,reported_votes_per_share=per,reported_total_voting_rights=votes,reported_company_treasury_shares=co,reported_subsidiary_treasury_shares=su,reported_total_treasury_shares=tt,net_voting_denominator_verified=None)
def pdf_words(raw):
 if not raw.startswith(b'%PDF-'):raise ValueError('not PDF')
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/'f.pdf';p.write_bytes(raw)
  x=subprocess.run(['pdftotext','-bbox',str(p),'-'],capture_output=True,check=True,timeout=30).stdout
  return words(x)
def diagnostic(k,w):
 # Persist ONLY numeric words and nominal share-class marks within selected
 # table rows, with their coordinates. No full text, raw files or contacts.
 g=GEOM[k];out=[]
 for x,y,t in w:
  if any(xs[0]<=x<xs[-1] and ys[0]<=y<ys[-1] for xs,ys in ((g['cap_x'],g['cap_y']),(g['vote_x'],g['vote_y']))) and (re.fullmatch(r'[0-9.]+',t) or t in ('HU0000139761','„A”','"A"')):
   out.append([round(x,2),round(y,2),t])
 return out
def batch(root):
 root.mkdir(parents=True,exist_ok=True);receipt=root/'receipt.json'
 if receipt.exists():return a.replay(root,json.loads(receipt.read_text()))
 r=dict(source='mnb_mbh_issuer_capital_denominator',prior_failed_artifact_id=17877043793,selected_documents=2,source_requests=0,maximum_network_attempts=8,raw_payload_redistributed=False,canonical_eligible=0,canonical_merge_performed=False,source_positions=0,market_denominator=None,staged=[],failed=[])
 start=time.monotonic()
 for k in PRIOR:
  hashes={};w=None
  try:
   u,v=a.urls(k);aid,asof,pub,origin,related,lang=a.SAMPLES[k]
   r['source_requests']+=1;meta,mt=a.get(u);hashes.update(raw_metadata_sha256=a.sha(meta),raw_metadata_bytes=len(meta));display=a.metadata(k,meta);time.sleep(1)
   r['source_requests']+=1;raw,at=a.get(v);hashes.update(raw_pdf_sha256=a.sha(raw),raw_pdf_bytes=len(raw))
   if (a.sha(raw),len(raw))!=(PRIOR[k]['pdf_sha256'],PRIOR[k]['pdf_bytes']):raise ValueError('prior raw PDF digest differs; no same-raw recovery')
   w=pdf_words(raw);txt=a.pdf(raw,1,1);data=facts(k,w,txt);assert facts(k,pdf_words(raw),txt)==data
   f=dict(record_id=k,attachment_id=aid,source_url=u,attachment_url=v,source_document_publication_date=pub,publication_display_local=display,publication_display_timezone=None,origin=origin,related_document_id=related,attachment_language=lang,reported_issuer_registry_id=a.REG,reported_issuer_name=a.ISSUER,actual_as_of_date=asof,original_report_publication_date=None,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,raw_metadata_sha256=a.sha(meta),raw_metadata_bytes=len(meta),raw_pdf_sha256=a.sha(raw),raw_pdf_bytes=len(raw),retrieved_at=at,source_vintage_available_from=at,source_payload_kind='transformed_redacted_factual_extract',prior_failed_pdf_sha256=PRIOR[k]['pdf_sha256'],prior_failed_metadata_sha256=PRIOR[k]['metadata_sha256'],same_raw_pdf_recovery=True,independent_literal_cells_verified=9,source_geometry_parser='pdftotext-bbox-centroid-exact-document-template',facts=data,translation_qualification='English voluntary translation; original Hungarian prevails' if lang=='en-GB' else None)
   item=a.stage(f,root/'staged');r['staged'].append(item)
  except Exception as e:
   fail=dict(record_id=k,error=type(e).__name__+': '+str(e)[:100],**hashes)
   if w is not None:fail['redacted_numeric_cell_diagnostic']=diagnostic(k,w)
   r['failed'].append(fail)
  r['elapsed_seconds']=round(time.monotonic()-start,3);receipt.write_bytes(a.enc(r));time.sleep(1)
 return a.replay(root,r)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);args=p.parse_args();r=batch(args.output);print(json.dumps({k:v for k,v in r.items() if k!='failed'}));print('failed',len(r['failed']));raise SystemExit(0 if not r['failed'] else 2)
