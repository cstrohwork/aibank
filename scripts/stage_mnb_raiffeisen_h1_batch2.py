#!/usr/bin/env python3
"""Second disjoint MNB OAM Raiffeisen fund-of-funds factual security-table adapter.
Valuation currency is verified per source fund, not assumed HUF.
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
 '934472':dict(fund='Raiffeisen Megatrend ESG Részvény Alapok Alapja',fund_registry='1111-213',filename='Raiffeisen_Megatrend_ESG_Reszveny_Alapok_Alapja_2026H1.pdf',classes={'A':'HUF','B':'HUF','E':'EUR','Q':'HUF','U':'USD'},valuation_currency='HUF',currency_label='Ft',cutoff_nav_facts={'2025.12.31.':'4 673 849 574 Ft','2026.06.30.':'5 161 116 553 Ft'},underlying_name='Raiffeisen Megatrends ESG Aktien',underlying_isin='AT0000A28LH8',tables={'2026-01-05':dict(total='4457910623',weight='95.48',rows=['RMEGA RZ VTA EUR AT0000A28LH8 68 025,00 4 457 910 623,00 95,48']),'2026-07-01':dict(total='5075392883',weight='96.36',rows=['RMEGA RZ VTA EUR AT0000A28LH8 68 600,00 5 075 392 883,00 96,36'])}),
 '934463':dict(fund='Raiffeisen ESG Vegyes Alapok Alapja',fund_registry='1111-602',filename='Raiffeisen_ESG_Vegyes_Alapok_Alapja_2026H1.pdf',classes={'A':'HUF','E':'EUR','F':'EUR','U':'USD'},valuation_currency='EUR',currency_label='EUR',cutoff_nav_facts={'2025.12.31.':'45 218 142 €','2026.06.30.':'46 881 350 €'},underlying_name='Raiffeisen Nachhaltigkeit Mix',underlying_isin='AT0000A1TWL9',tables={'2026-01-05':dict(total='43589723',weight='96.34',rows=['RCM A1TWL9 EUR AT0000A1TWL9 301 367,00 43 589 722,88 96,34']),'2026-07-01':dict(total='45349555',weight='96.44',rows=['RCM A1TWL9 EUR AT0000A1TWL9 293 867 45 349 555 96,44'])})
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
 if not all(x in flat for x in (r['underlying_name'],r['underlying_isin'])):raise ValueError('explicit underlying fund identity absent')
 # Aggregate fund NAV currency on both cutoff-date source lines, corroborated by Section IV.
 for date,fact in r['cutoff_nav_facts'].items():
  if not any(date in compact(line) and fact in compact(line) for line in txt.splitlines()):
   raise ValueError('cutoff NAV currency not independently evidenced '+date)
 iv=re.split(r'IV\.\s+A befektetési alap összetétele',txt,maxsplit=1)[1]
 iv=re.split(r'V\.\s+',iv,maxsplit=1)[0]
 if not re.search(r'Nagyságrend:\s*'+re.escape(r['currency_label'])+r'\b',iv):raise ValueError('explicit Section IV currency absent')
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
  if len(rows)!=1 or rows[0]['reported_isin']!=r['underlying_isin']:raise ValueError('expected single explicitly identified direct fund-unit security')
  if Decimal(rows[0]['reported_portfolio_weight_pct'])!=Decimal(spec['weight']):raise ValueError('weight mismatch')
  rows[0].update(reported_security_kind='direct_collective_investment_fund_unit',reported_underlying_fund_name=r['underlying_name'],lookthrough_exposure=None)
  tables[date]=dict(rows=rows,reported_subtotal=spec['total'],reported_weight_pct=spec['weight'],computed_value_sum=total,rounding_residual_reported_subtotal_less_source_rows=canon(Decimal(spec['total'])-Decimal(total)))
 # Section IV repeats July1 row in explicitly denominated breakdown; validate factual values, do not stage it twice.
 iv_matches=[ROW.fullmatch(line) for line in iv.splitlines() if r['underlying_isin'] in line]
 iv_matches=[m for m in iv_matches if m]
 if len(iv_matches)!=1:raise ValueError('Section IV direct holding row ambiguous')
 _,ccy,isin,n,v,w=iv_matches[0].groups()
 july=tables['2026-07-01']['rows'][0]
 if (ccy,isin,number(n),number(v),number(w))!=(july['reported_instrument_currency'],july['reported_isin'],Decimal(july['reported_nominal_amount']),Decimal(july['reported_value_amount']),Decimal(july['reported_portfolio_weight_pct'])):raise ValueError('Section IV repeated July row differs')

 return dict(reported_fund_name=r['fund'],reported_fund_registry_id=r['fund_registry'],reported_manager_name=MANAGER,reported_manager_registry_id=REG,reported_unit_share_classes=[dict(reported_series=k,reported_currency=v,reported_isin=None) for k,v in r['classes'].items()],reported_fund_valuation_currency=r['valuation_currency'],valuation_currency_evidence='aggregate NAV cutoff dates and Section IV named currency plus identical July1 row',reported_cutoff_nav_facts=r['cutoff_nav_facts'],tables=tables,source_report_period_end='2026-06-30',reported_date_basis='first_trading_day_after_cutoff',source_document_publication_date='2026-08-26')
def parsed(a,meta,pdf,at):
 return dict(**parse_text(a,pdf_text(pdf)),source_record_id=RECORD+':'+a,attachment_id=a,source_url=META,attachment_url=url(a),publication_display_local=parse_meta(meta),publication_display_timezone=None,document_origin='Eredeti',raw_pdf_sha256=sha(pdf),raw_pdf_bytes=len(pdf),raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta),retrieved_at=at,source_vintage_available_from=at,source_payload_kind='transformed_redacted_factual_extract')
def stage(f,root):
 payload=enc(f);key=f['source_record_id'];sid=stable_id('source',SOURCE,key,f['raw_pdf_sha256'],f['raw_metadata_sha256']);fund=stable_id('reported-fund',SOURCE,f['reported_fund_registry_id']);manager=stable_id('reported-manager',SOURCE,REG)
 cov='complete_reported_next_trading_day_transferable_security_lines_only_not_cutoff_shares_or_lookthrough'
 dates=sorted(f['tables']); common=dict(source_document_id=sid,source=SOURCE,source_document_publication_date=f['source_document_publication_date'],original_public_filing_date=None,latest_position_specific_amendment_date=None,source_vintage_available_from=f['source_vintage_available_from'],frequency='semiannual',coverage_type=cov)
 doc=dict(**common,jurisdiction='HU',source_url=META,attachment_url=f['attachment_url'],source_record_id=key,source_sha256=sha(payload),raw_source_sha256=f['raw_pdf_sha256'],raw_source_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],source_payload_kind=f['source_payload_kind'],attribution='Raiffeisen fund original report via Magyar Nemzeti Bank OAM; transformed factual extraction',license_url=HOME,license_status='conditional factual extraction; accuracy and transformation disclosure; no framing or raw redistribution',source_frequency='semiannual',portfolio_as_of_date=None,reported_portfolio_dates=dates,source_report_period_end=f['source_report_period_end'],reported_date_basis=f['reported_date_basis'],source_document_publication_display=f['publication_display_local'],source_document_publication_display_timezone=None,source_document_origin=f['document_origin'],retrieved_at=f['retrieved_at'],source_security_row_denominator=sum(len(t['rows']) for t in f['tables'].values()),valuation_currency_evidence=f['valuation_currency_evidence'],reported_cutoff_nav_facts=f['reported_cutoff_nav_facts'],valuation_currency=f['reported_fund_valuation_currency'])
 ents=[dict(entity_id=fund,reported_name=f['reported_fund_name'],reported_fund_registry_id=f['reported_fund_registry_id'],entity_type='fund_portfolio_not_share_class',source_document_id=sid,reported_manager_id=manager,reported_unit_share_classes=f['reported_unit_share_classes'],canonical_entity_id=None,ultimate_parent_id=None),dict(entity_id=manager,reported_name=MANAGER,reported_manager_registry_id=REG,entity_type='reported_fund_manager_not_owner',source_document_id=sid,canonical_entity_id=None,ultimate_parent_id=None)]
 secs=[];pos=[];hold=[];counts={}
 for date in dates:
  tab=f['tables'][date];duplicates=collections.Counter(x['reported_isin'] for x in tab['rows']);counts[date]=dict(rows=len(tab['rows']),duplicate_groups=sum(v>1 for v in duplicates.values()),duplicate_lines=sum(v for v in duplicates.values() if v>1),reported_subtotal=tab['reported_subtotal'],computed_value_sum=tab['computed_value_sum'],rounding_residual=tab['rounding_residual_reported_subtotal_less_source_rows'],valuation_currency=f['reported_fund_valuation_currency'])
  for i,row in enumerate(tab['rows'],1):
   sec=stable_id('reported-isin',row['reported_isin']) if row['isin_checksum_valid'] else stable_id('unresolved-reported-security',sid,date,str(i))
   secs.append(dict(security_id=sec,reported_name=row['reported_security_name'],reported_isin=row['reported_isin'],isin_checksum_valid=row['isin_checksum_valid'],source_document_id=sid,canonical_security_id=None,reported_security_kind=row['reported_security_kind'],reported_underlying_fund_name=row['reported_underlying_fund_name']))
   pid=stable_id('position-observation',sid,fund,date,str(i));duplicate=duplicates[row['reported_isin']]>1
   pos.append(dict(**common,position_id=pid,source_record_id=f'{key}:{date}:{i}',holder_observation_id=fund,holder_type='fund',reported_fund_name=f['reported_fund_name'],reported_manager_id=manager,security_id=sec,**row,portfolio_as_of_date=date,source_report_period_end=f['source_report_period_end'],reported_date_basis=f['reported_date_basis'],trade_date=None,shares=None,native_currency=row['reported_instrument_currency'],valuation_currency=f['reported_fund_valuation_currency'],market_value=None,ownership_percentage=None,ownership_denominator_shares=None,ultimate_parent_id=None,aggregation_eligibility='withheld_duplicate_nominal_value_fund_level_no_rollup_or_lookthrough',source_duplicate_isin=duplicate))
   reason='duplicate_reported_isin_distinct_source_lines_no_additive_rollup' if duplicate else ('source_isin_checksum_failed' if not row['isin_checksum_valid'] else 'direct_fund_unit_reported_nominal_not_shares_no_parent_no_lookthrough')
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
 r=dict(source=SOURCE,selected_documents=2,catalogue_report_links=17,selected_table_denominator=4,source_requests=0,maximum_network_attempts=6,canonical_eligible=0,canonical_merge_performed=False,raw_payload_redistributed=False,market_denominator=None,license_url=HOME,staged=[],failed=[]);start=time.monotonic();meta=None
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
