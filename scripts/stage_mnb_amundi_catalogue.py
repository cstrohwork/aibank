#!/usr/bin/env python3
"""MNB OAM H1 statutory fund portfolio security valuation tables, bounded catalogue batch.
One entity per fund including fund-unit metadata; no manager or look-through attribution.
No raw documents, third-party content, canonical or production writes.
"""
from __future__ import annotations
import argparse, json, re, subprocess, tempfile, time
from datetime import datetime, timezone
from pathlib import Path
from dataclasses import dataclass
from international_ownership_stage import finalized_bundle, stable_id, VisibleTextParser
from stage_mnb_amundi_h1 import sha,enc,pdf_text,valid_isin,integer
SOURCE='mnb_amundi_hu_halfyear_catalogue'
ROOT='https://kozzetetelek.mnb.hu'
RECORD='K433095/2026'
META=ROOT+'/kozzetetelek?viewid='+RECORD
HOME=ROOT+'/en/kezdooldal'
MANAGER='Amundi Befektetési Alapkezelő Zrt.'
REG='11893176'
DATES=('2025-12-31','2026-06-30')
LIMIT=4*1024*1024
@dataclass(frozen=True)
class Report:
 attachment:str
 filename:str
 fund:str
 unit_isin:str
 row_count:int
 totals:tuple[int,int]
 nav:tuple[int,int]
 # The issuer report explicitly describes a name/strategy change; source date only.
 strategy_date:str|None=None
 additional_unit_classes:tuple[tuple[str,str],...]=()
 type_change_period:str|None=None
 inactive_series:tuple[str,...]=()
 bare_isin_label:bool=False
 record_id:str='K433089/2026'
 type_change_effective_date:str|None=None
 @property
 def url(self):return ROOT+'/downloadkozzetetel?did='+self.record_id+'&id='+self.attachment
 @property
 def key(self):return self.record_id+':'+self.attachment
PREVIOUS_REPORTS=(
 Report('934804','Amundi_Diszruptiv_Alap_Feleves_jelentes_20260630.pdf','Amundi Diszruptív Vállalatok Vegyes Értékpapíralap','HU0000721949',31,(6077515839,5238068051),(6155607757,5317915216),'2026-01-19'),
 Report('934806','Amundi_Feltorekvo_Piaci_Alap_Feleves_jelentes_20260630.pdf','Amundi Feltörekvő Piaci Vegyes Alapok Alapja','HU0000710348',26,(1449666908,1769145421),(1507533129,1876621142)),
 Report('934805','Amundi_Explorer_Alap_Feleves_jelentes_20260630.pdf','Amundi Explorer Abszolút Hozamú Alap','HU0000715248',74,(7429145647,7894950987),(7723062583,8302747219),additional_unit_classes=(('I','HU0000711296'),)),
 Report('934808','Amundi_Jovo_Infrastrukturaja_Alap_Feleves_jelentes_20260630.pdf','Amundi Jövő Infrastruktúrája Vegyes Értékpapíralap','HU0000717418',61,(3023821818,3639916938),(3043318372,4103403180),type_change_period='2026H1'),
 Report('934809','Amundi_Klimatudatos_Alap_Feleves_jelentes_20260630.pdf','Amundi Klímatudatos Vegyes Alapok Alapja','HU0000726211',13,(3416959369,2736769560),(3444844962,2826085925),additional_unit_classes=(('I','HU0000726229'),),inactive_series=('I',)),
 Report('934810','Amundi_Kor_Trend_Alap_Feleves_jelentes_20260630.pdf','Amundi Kor Trend Vegyes Alapok Alapja','HU0000721931',9,(2844512023,2221143391),(2839689543,2266157022),bare_isin_label=True),
 Report('934823','Amundi_Kozep-Europai_Reszveny_Alap_Feleves_jelentes_20260630.pdf','Amundi Közép-Európai Részvény Alap','HU0000701891',39,(23067613600,24034619465),(23665802814,24192589837),additional_unit_classes=(('C','HU0000704143'),('I','HU0000706668')),inactive_series=('C',),record_id=RECORD),
 Report('934830','Amundi_USA_Devizareszveny_Alap_Feleves_jelentes_20260630.pdf','Amundi USA Devizarészvény Alapok Alapja','HU0000701883',28,(16781931121,16069830098),(17326919732,16156331004),additional_unit_classes=(('C','HU0000712641'),('I','HU0000706684')),inactive_series=('C',),record_id=RECORD),

 Report('934825','Amundi_Nemzetkozi_Vegyes_Alap_Feleves_jelentes_20260630.pdf','Amundi Nemzetközi Vegyes Értékpapíralap','HU0000706643',89,(31174945488,33441707775),(31942566080,34233072340),additional_unit_classes=(('C','HU0000707682'),('D','HU0000701941'),('I','HU0000706650')),inactive_series=('C','I'),record_id=RECORD,type_change_effective_date='2026-01-19'),
 Report('934829','Amundi_Selecta_Alap_Feleves_jelentes_20260630.pdf','Amundi Selecta Európai Részvény Alapok Alapja','HU0000702014',39,(4539136628,4288047621),(4664848171,4564207796),additional_unit_classes=(('C','HU0000710686'),('I','HU0000706676')),inactive_series=('C',),record_id=RECORD),

 Report('934824','Amundi_Magyar_Kotveny_Alap_Feleves_jelentes_20260630.pdf','Amundi Magyar Kötvény Alap','HU0000701834',46,(9039134385,6730529587),(9182784356,7061672054),additional_unit_classes=(('B','HU0000734868'),('C','HU0000704135'),('I','HU0000706635')),inactive_series=('C',),record_id=RECORD),
 Report('934826','Amundi_Ovatos_Kotveny_Alap_Feleves_jelentes_20260630.pdf','Amundi Óvatos Kötvény Alap','HU0000701909',46,(73606234616,68968720002),(75696024973,72422978212),additional_unit_classes=(('B','HU0000734850'),('C','HU0000704168'),('I','HU0000706627')),inactive_series=('I',),record_id=RECORD),
)
# Final two disjoint originals of K433095/2026; mixed security valuations, not share quantities.
REPORTS=(
 Report('934827','Amundi_Regatta_Plusz_Alap_Feleves_jelentes_20260630.pdf','Amundi Regatta Plusz Abszolút Hozamú Alap','HU0000711353',112,(3811837163,7057142688),(4027786833,7652859507),additional_unit_classes=(('C','HU0000712666'),('I','HU0000712674')),inactive_series=('I',),record_id=RECORD),
 Report('934828','Amundi_Rugalmas_Kotveny_Alap_Feleves_jelentes_20260630_.pdf','Amundi Rugalmas Kötvény Alap','HU0000722673',56,(10338287577,9618400892),(10523303334,9634179398),additional_unit_classes=(('B','HU0000734876'),('I','HU0000722459'),('Z','HU0000722681')),inactive_series=('I',),record_id=RECORD),
)
# Exact fund-unit issuance counts reported separately from held security valuations.
# A stated series status is not inferred from zero outstanding units.
UNIT_COUNTS={
 '934824':{'HU0000701834':(942307776,874317092),'HU0000734868':(22300660,47200848),'HU0000706635':(331431780,0)},
 '934826':{'HU0000701909':(9259503306,7944173060),'HU0000734850':(4170904789,4446505280),'HU0000704168':(432902405,321649887)},
 '934827':{'HU0000711353':(942879792,905166740),'HU0000712666':(1427292580,3200966688)},
 '934828':{'HU0000722673':(3534757653,3201979774),'HU0000734876':(1030998487,1386988552),'HU0000722681':(2968832842,1871130920)},
}
# Explicit prior source report class metadata; matching exact ISIN is a linkage
# candidate for #75, not beneficial ownership, look-through or a rollup.
KNOWN_UNIT_LINKS={
 'HU0000706668':dict(source_record_key='K433095/2026:934823',reported_fund_unit_series='I',reported_fund_unit_isin='HU0000706668',basis='prior_original_report_class_metadata_exact_isin',canonical_entity_id=None),
}
# Recovery is restricted to both failed originals and exact prior archive digests.
FAILED_RAW={
 '934827':'c234b779d3992bad393388ca715f8f987aad4b1dbea165e6615a1545e71cf821',
 '934828':'016d1f4f31e0ff058a6027052359e5ce332f50c3461b10f13711c9aa2b591d88',
}
FAILED_META='06f2180670a731514128707df8cbb7533ae0ae0a95557ad1bb6e4565e332c7c5'
def get(url):
 if url not in {META,*(r.url for r in REPORTS)}:raise ValueError('URL not allowlisted')
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/'source'
  proc=subprocess.run(['curl','--silent','--show-error','--max-time','40','--max-filesize',str(LIMIT),'--retry','0','--retry-delay','2','--retry-max-time','60','--write-out','%{http_code}','--output',str(p),url],capture_output=True,text=True,timeout=100)
  if proc.returncode or proc.stdout.strip()!='200':raise ValueError('source request failed '+proc.stdout.strip())
  raw=p.read_bytes()
  if not 0<len(raw)<=LIMIT:raise ValueError('source missing/oversized')
  return raw,datetime.now(timezone.utc).isoformat()
def parse_meta(raw):
 html=raw.decode('utf-8','strict')
 parser=VisibleTextParser();parser.feed(html);flat=' '.join(parser.values)
 if not all(x in flat for x in (RECORD,REG,'Amundi','2026.I.féléves','hu-HU','Eredeti')):raise ValueError('portal identity original mismatch')
 dates=re.findall(r'Publikálás dátuma\s*:\s*(\d{4}\.\d{2}\.\d{2}\.\s+\d{2}:\d{2}:\d{2})',flat)
 if len(dates)!=1 or dates[0]!='2026.08.27. 17:59:25':raise ValueError('publication display mismatch')
 links=re.findall(r'Amundi_[^\s<>]+_Feleves_jelentes_20260630_?\.pdf',flat)
 if len(set(links))!=8:raise ValueError('catalogue count changed')
 for r in REPORTS:
  if r.filename not in flat or r.attachment not in html:raise ValueError('selected report link absent')
 return dates[0]
AMT=r'(?:0|[1-9][0-9]{0,2}(?: [0-9]{3})*|[1-9][0-9]*)'
ID=r'[A-Z]{2}[A-Z0-9]{9}[0-9]'
ROW=re.compile(r'^\s*(.+?)\s+('+ID+r')\s+('+AMT+r')\s{2,}('+AMT+r')(?:\s{2,}.*)?\s*$')
ROW_ADJACENT=re.compile(r'^\s*(.+?)('+ID+r')\s+('+AMT+r')\s{2,}('+AMT+r')(?:\s{2,}.*)?\s*$')
ADJACENT_ALLOWLIST={('934825','LU2052290272'),('934829','DE000A0H08J9'),('934827','LU0568582299'),('934827','DE000A2QP4D2'),('934828','XS2849506402')}
# Exact affected printed identifiers and independently checked cells. A wrapped
# row may omit the name in extracted layout: retain its ISIN only, never guess.
WRAPPED_CELLS={
 '934827':{'LU2052290272':(21617,21267),'LU2052288532':(210588669,0),'LU0568582299':(0,173342502),'LU1452600270':(239510548,241182488),'ES0177542018':(0,75756960),'DE000A0Q4R36':(91857623,0),'IE00BYXYYN70':(140374163,0)},
 '934828':{'LU2052290272':(549377354,0),'LU2052288532':(439629345,0),'LU1452600270':(509103623,0)},
}
def wrapped_row(r,lines,i):
 line=lines[i]; hits=re.findall(ID,line)
 if len(hits)!=1:return None
 isin=hits[0];vals=WRAPPED_CELLS.get(r.attachment,{}).get(isin)
 if vals is None:return None
 # Verify the independently read literal value pair on this physical text line
 # or an immediate adjacent continuation line; reject a different security ID.
 x,y=(f'{v:,}'.replace(',',' ') for v in vals)
 pair=re.compile(r'(?<!\d)'+re.escape(x)+r'\s{2,}'+re.escape(y)+r'(?!\d)')
 candidates=[]
 for j in range(max(0,i-1),min(len(lines),i+2)):
  other=lines[j]
  if any(k!=isin for k in re.findall(ID,other)):continue
  if pair.search(other):candidates.append(j)
 if len(candidates)!=1:raise ValueError('wrapped ISIN/value pair absent or ambiguous: '+isin)
 if not valid_isin(isin):raise ValueError('wrapped source ISIN invalid')
 return dict(reported_security_name=None,reported_isin=isin,reported_values=list(vals),isin_checksum_valid=True)
def parse_text(r,txt):
 txt=txt.replace('\u00a0',' ').replace('\u202f',' ')
 flat=' '.join(txt.split())
 if not all(x in flat for x in (r.fund,MANAGER,'2026. augusztus 27.','2025.12.31','2026.06.30','Érték (HUF)','magyar forint',r.unit_isin)):raise ValueError('report identity/dates/currency/class mismatch')
 classes=(('A',r.unit_isin),)+r.additional_unit_classes
 # Verify explicit series-to-ISIN labels in the fund metadata; these are NOT
 # underlying position identities and do not multiply portfolio observations.
 for series,isin in classes:
  inactive=r'\s*\([Nn]em aktív sorozat\)' if series in r.inactive_series else ''
  label=r'ISIN\s+' if r.bare_isin_label else r'ISIN\s+kódja\s*:\s*'
  if r.attachment=='934827':
   # This source prints nominal amount first and labels ISIN as identifier.
   label=r'Névértéke\s*:\s*1\s*\(egy\),\s*-\s*Ft\s+ISIN\s+azonosító\s*:\s*'
  if not re.search(r'[„“"]'+series+r'[”"“]\s*sorozat'+inactive+r'\s+'+label+isin+r'\b',flat):
   raise ValueError('explicit fund-unit class label mismatch')
 if r.type_change_period and not all(x in flat for x in ('2026. I. félév során','alapok alapja helyett vegyes értékpapíralap')):
  raise ValueError('fund type change period evidence missing')
 if r.type_change_effective_date and not all(x in flat for x in ('2026.01.19-i hatállyal változott az Alap típusa','a korábbi alapok alapja helyett értékpapíralap lett')):
  raise ValueError('explicit fund type change date evidence missing')
 if r.strategy_date and not all(s in flat for s in ('2026. január 19','megváltozott az Alap elnevezése','befektetési')):raise ValueError('reported strategy/name change evidence missing')
 # Section IV to V, not brittle colon delimiter. Both source reports have a complete single table.
 sec=re.split(r'IV\.\s+Az\s+értékpapírállomány\s+összetétele\s*:?',txt,maxsplit=1)
 if len(sec)!=2:raise ValueError('security table start absent')
 table=re.split(r'V\.\s+Elemzés',sec[1],maxsplit=1)[0]
 if not all(x in table for x in ('ISIN','2025.12.31','2026.06.30')):raise ValueError('table date headings absent')
 rows=[]
 lines=table.splitlines()
 for i,line in enumerate(lines):
  # A wrapped row with an identifier but no same-line amount is permitted
  # only in the exact two previously failed original reports.
  if r.attachment in WRAPPED_CELLS and any(isin in line for isin in WRAPPED_CELLS[r.attachment]):
   wrapped=wrapped_row(r,lines,i)
   if wrapped is not None:
    rows.append(wrapped);continue
  if re.search(ID+r'\s+\d',line):
   m=ROW.fullmatch(line)
   if not m:
    adj=ROW_ADJACENT.fullmatch(line)
    if adj and (r.attachment,adj.group(2)) in ADJACENT_ALLOWLIST:m=adj
   if not m:raise ValueError('unrecognized security numeric layout: '+repr(line.strip())[:170])
   name,isin,x,y=m.groups()
   if not any(c.isalpha() for c in name):
    # The verified 934804 row is printed with a wrapped name outside the extracted row.
    # Preserve its explicit ISIN and valuation, but do not guess the missing name.
    if name.strip() or not valid_isin(isin):raise ValueError('missing security name or invalid explicit identifier')
    if r.attachment not in ('934805','934808') and (r.attachment!='934804' or isin!='LU1681041205'):raise ValueError('missing security name')
    name=None
   row=dict(reported_security_name=' '.join(name.split()) if name else None,reported_isin=isin,reported_values=[integer(x),integer(y)],isin_checksum_valid=valid_isin(isin))
   if r.attachment in ('934825','934829') and isin in KNOWN_UNIT_LINKS:
    if not row['isin_checksum_valid']:raise ValueError('prior source unit class checksum mismatch')
    row['reported_cross_fund_unit_class_candidate']=KNOWN_UNIT_LINKS[isin]
   rows.append(row)
 if len(rows)!=r.row_count or len({x['reported_isin'] for x in rows})!=r.row_count:raise ValueError('security table row census/uniqueness mismatch')
 for i,(nav,total) in enumerate(zip(r.nav,r.totals)):
  if sum(x['reported_values'][i] for x in rows)!=total:raise ValueError('security table does not reconcile')
  if f'{total:,}'.replace(',',' ') not in flat or f'{nav:,}'.replace(',',' ') not in flat:raise ValueError('reported NAV/total absent')
 unit_counts=[]
 if r.attachment in UNIT_COUNTS:
  for isin,values in UNIT_COUNTS[r.attachment].items():
   expected=' '.join(f'{v:,}'.replace(',',' ') for v in values)
   if not re.search(r'\b'+isin+r'\s+'+re.escape(expected)+r'\b',flat):raise ValueError('explicit fund unit issuance counts absent')
   unit_counts.append(dict(reported_unit_isin=isin,reported_units_outstanding_by_date=dict(zip(DATES,values))))
 # Mixed positions, including openly named fund units, not direct common shares by default.
 return dict(reported_fund_name=r.fund,reported_manager_name=MANAGER,manager_registry_id=REG,
  reported_unit_share_classes=[dict(reported_isin=isin,reported_series=series,active=series not in r.inactive_series) for series,isin in classes],
  reported_portfolio_dates=list(DATES),reported_fund_currency='HUF',valuation_currency='HUF',
  **({'reported_fund_unit_issuance_counts':unit_counts} if unit_counts else {}),
  reported_security_values=list(r.totals),reported_nav=list(r.nav),reported_rows=rows,
  report_prepared_date='2026-08-27',source_document_publication_date='2026-08-27',
  reported_fund_name_strategy_change_effective_date=r.strategy_date,
  **({'reported_fund_type_change_period':r.type_change_period} if r.type_change_period else {}),
  **({'reported_fund_type_change_effective_date':r.type_change_effective_date} if r.type_change_effective_date else {}))
def parsed(r,meta,pdf,at):
 pub=parse_meta(meta)
 return dict(**parse_text(r,pdf_text(pdf)),record_id=RECORD,attachment_id=r.attachment,source_record_key=r.key,
  source_url=META,attachment_url=r.url,document_origin='Eredeti',publication_display_local=pub,publication_display_timezone=None,
  raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta),raw_pdf_sha256=sha(pdf),raw_pdf_bytes=len(pdf),
  retrieved_at=at,source_vintage_available_from=at,source_payload_kind='transformed_redacted_factual_extract')
def stage(f,root):
 payload=enc(f); key=f['source_record_key'];sid=stable_id('source',SOURCE,key,f['raw_pdf_sha256'],f['raw_metadata_sha256'])
 fund=stable_id('reported-fund',SOURCE,REG,f['reported_unit_share_classes'][0]['reported_isin'])
 manager=stable_id('reported-manager',SOURCE,REG,MANAGER)
 cov='complete_reported_mixed_security_value_table_not_full_asset_lookthrough_or_quantity'
 doc=dict(source_document_id=sid,source=SOURCE,jurisdiction='HU',source_url=f['source_url'],source_record_id=key,
  source_sha256=sha(payload),raw_source_sha256=f['raw_pdf_sha256'],raw_source_bytes=f['raw_pdf_bytes'],
  raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],source_payload_kind=f['source_payload_kind'],
  attribution='Amundi Befektetési Alapkezelő Zrt. half-yearly original report via Magyar Nemzeti Bank OAM; transformed factual extract',
  license_url=HOME,license_status='conditional factual extraction; accuracy, attribution and transformation disclosure, no framing, raw third-party PDF withheld',
  source_frequency='semiannual',frequency='semiannual',coverage_type=cov,portfolio_as_of_date=None,reported_portfolio_dates=f['reported_portfolio_dates'],
  retrieved_at=f['retrieved_at'],source_vintage_available_from=f['source_vintage_available_from'],report_prepared_date=f['report_prepared_date'],
  source_document_publication_date=f['source_document_publication_date'],source_document_publication_display=f['publication_display_local'],source_document_publication_display_timezone=None,
  original_public_filing_date=None,latest_position_specific_amendment_date=None,source_document_origin=f['document_origin'],
  source_security_row_denominator=len(f['reported_rows']),source_value_cell_denominator=2*len(f['reported_rows']),reported_security_values=f['reported_security_values'],reported_nav=f['reported_nav'],valuation_currency='HUF',
  reported_fund_name_strategy_change_effective_date=f['reported_fund_name_strategy_change_effective_date'],
  **({'reported_fund_type_change_period':f['reported_fund_type_change_period']} if 'reported_fund_type_change_period' in f else {}),
  **({'reported_fund_type_change_effective_date':f['reported_fund_type_change_effective_date']} if 'reported_fund_type_change_effective_date' in f else {}))
 ents=[dict(entity_id=fund,reported_name=f['reported_fund_name'],entity_type='fund_portfolio_not_share_class',source_document_id=sid,reported_manager_id=manager,reported_unit_share_classes=f['reported_unit_share_classes'],**({'reported_fund_unit_issuance_counts':f['reported_fund_unit_issuance_counts']} if 'reported_fund_unit_issuance_counts' in f else {}),canonical_entity_id=None,ultimate_parent_id=None),
       dict(entity_id=manager,reported_name=MANAGER,reported_manager_registry_id=REG,entity_type='reported_fund_manager_not_owner',source_document_id=sid,canonical_entity_id=None,ultimate_parent_id=None)]
 secs=[];pos=[];hold=[];date_counts={}
 for n,row in enumerate(f['reported_rows'],1):
  sec=stable_id('reported-isin',row['reported_isin']) if row['isin_checksum_valid'] else stable_id('unresolved-reported-security',sid,str(n))
  secs.append(dict(security_id=sec,reported_name=row['reported_security_name'],reported_isin=row['reported_isin'],isin_checksum_valid=row['isin_checksum_valid'],source_document_id=sid,canonical_security_id=None,**({'reported_cross_fund_unit_class_candidate':row['reported_cross_fund_unit_class_candidate']} if 'reported_cross_fund_unit_class_candidate' in row else {})))
  for date,value in zip(DATES,row['reported_values']):
   c=date_counts.setdefault(date,dict(source_cells=0,positions=0,zero_cells=0,quarantined=0));c['source_cells']+=1;c['quarantined']+=1
   if value==0:
    c['zero_cells']+=1
    hold.append(dict(source_document_id=sid,security_id=sec,portfolio_as_of_date=date,reason='explicit_reported_zero_valuation_not_positive_position_or_share_count',reported_value_amount=0,valuation_currency='HUF'));continue
   pid=stable_id('position-observation',sid,fund,sec,date)
   pos.append(dict(position_id=pid,source_document_id=sid,source_record_id=f'{key}:{n}:{date}',source=SOURCE,holder_observation_id=fund,holder_type='fund',reported_fund_name=f['reported_fund_name'],reported_fund_name_basis='name_on_H1_report_not_necessarily_historical_legal_name',
    reported_manager_id=manager,security_id=sec,reported_security_name=row['reported_security_name'],reported_isin=row['reported_isin'],reported_isin_checksum_valid=row['isin_checksum_valid'],
    portfolio_as_of_date=date,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,
    source_document_publication_date=f['source_document_publication_date'],source_vintage_available_from=f['source_vintage_available_from'],shares=None,
    reported_value_amount=value,valuation_currency='HUF',market_value=None,native_currency=None,ownership_percentage=None,ownership_denominator_shares=None,
    fund_currency='HUF',reported_fund_nav=f['reported_nav'][DATES.index(date)],frequency='semiannual',coverage_type=cov,ultimate_parent_id=None,
    aggregation_eligibility='withheld_mixed_security_fund_units_and_manager_overlap_and_value_basis_unverified',
    **({'reported_cross_fund_unit_class_candidate':row['reported_cross_fund_unit_class_candidate']} if 'reported_cross_fund_unit_class_candidate' in row else {})))
   c['positions']+=1
   hold.append(dict(source_document_id=sid,position_id=pid,reason=('exact_reported_prior_fund_unit_class_match_no_lookthrough_or_additive_rollup' if 'reported_cross_fund_unit_class_candidate' in row else 'fund_level_reported_valuation_no_shares_no_parent_no_security_type_or_lookthrough_reconciliation') if row['isin_checksum_valid'] else 'source_reported_isin_checksum_failed_no_inferred_correction'))
 b=finalized_bundle(root,SOURCE,payload,'.json',doc,pos,ents,secs,hold,f['retrieved_at'])
 m=json.loads((b/'manifest.json').read_text())
 for name,raw in {'source.json':payload,'source_documents.jsonl':enc(doc),'positions.jsonl':b''.join(map(enc,pos)),'entities.jsonl':b''.join(map(enc,ents)),'securities.jsonl':b''.join(map(enc,secs)),'quarantine.jsonl':b''.join(map(enc,hold))}.items():
  if (b/name).read_bytes()!=raw or m['files'][name]['sha256']!=sha(raw):raise ValueError('immutable stage mismatch')
 return dict(source_record_key=key,attachment_id=f['attachment_id'],bundle=str(b.relative_to(root)),manifest_sha256=sha((b/'manifest.json').read_bytes()),counts=m['counts'],date_counts=date_counts,valid_isins=sum(x['isin_checksum_valid'] for x in f['reported_rows']),raw_pdf_sha256=f['raw_pdf_sha256'],raw_pdf_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],source_document_publication_date=f['source_document_publication_date'],reported_fund_name=f['reported_fund_name'],unit_isin=f['reported_unit_share_classes'][0]['reported_isin'],reported_fund_name_strategy_change_effective_date=f['reported_fund_name_strategy_change_effective_date'],**({'reported_fund_type_change_effective_date':f['reported_fund_type_change_effective_date']} if 'reported_fund_type_change_effective_date' in f else {}))
def batch(root):
 root.mkdir(parents=True,exist_ok=True);p=root/'receipt.json'
 if p.exists():
  receipt=json.loads(p.read_text())
  for s in receipt['staged']:
   f=json.loads((root/'staged'/s['bundle']/'source.json').read_text())
   if stage(f,root/'staged')!=s:raise ValueError('offline replay mismatch')
  return receipt
 r=dict(source=SOURCE,selected_documents=len(REPORTS),catalogue_report_links=8,source_requests=0,maximum_network_attempts=len(REPORTS)+1,prior_failed_artifact_id=17741782371,expected_raw_pdf_sha256=FAILED_RAW,prior_raw_metadata_sha256=FAILED_META,canonical_eligible=0,canonical_merge_performed=False,raw_payload_redistributed=False,market_denominator=None,license_url=HOME,staged=[],failed=[])
 start=time.monotonic();meta=None
 try:
  r['source_requests']+=1;meta,_=get(META);r.update(raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta));parse_meta(meta)
  if sha(meta)!=FAILED_META:raise ValueError('recovery metadata raw hash changed')
 except Exception as e:r['failed'].append(dict(source='metadata',error=type(e).__name__+': '+str(e)[:200]));meta=None
 if meta is not None:
  for report in REPORTS:
   digests={}
   try:
    time.sleep(1);r['source_requests']+=1;pdf,at=get(report.url);digests.update(raw_pdf_sha256=sha(pdf),raw_pdf_bytes=len(pdf))
    if sha(pdf)!=FAILED_RAW[report.attachment]:raise ValueError('recovery raw PDF hash changed')
    try:
     f=parsed(report,meta,pdf,at)
     if parsed(report,meta,pdf,at)!=f:raise ValueError('source parse replay mismatch')
    except Exception:
     # Factual table diagnosis only; no raw PDF, logos, personal details or narrative.
     cells=[line.strip()[:200] for line in pdf_text(pdf).splitlines() if re.search(r'\b'+ID+r'\b',line) and report.unit_isin not in line]
     (root/f'diagnostic_{report.attachment}.json').write_bytes(enc(dict(kind='bounded_layout_diagnostic_securities_only',raw_pdf_sha256=sha(pdf),lines=cells[:160])))
     raise
    r['staged'].append(stage(f,root/'staged'))
   except Exception as e:r['failed'].append(dict(source_record_key=report.key,error=type(e).__name__+': '+str(e)[:200],**digests))
   r['elapsed_seconds']=round(time.monotonic()-start,3);p.write_bytes(enc(r))
 r['elapsed_seconds']=round(time.monotonic()-start,3);p.write_bytes(enc(r));return r
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args()
 r=batch(a.output);print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(2 if r['failed'] or len(r['staged'])!=len(REPORTS) else 0)
