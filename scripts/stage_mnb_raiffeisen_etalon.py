#!/usr/bin/env python3
"""Final disjoint selected MNB Raiffeisen H1 report (Etalon).
Source-only instrument nominal/value, never shares, class portfolios or parent.
Independently indexed factual cells are crosschecks; raw PDF text takes precedence.
Conflicting continuation subtotal is retained explicitly, never added or repaired.
"""
import argparse, collections, json, re, time, subprocess, tempfile
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import stage_mnb_raiffeisen_h1_batch8 as common
from stage_mnb_amundi_h1 import sha, enc, pdf_text, valid_isin
from international_ownership_stage import VisibleTextParser

SOURCE=common.SOURCE
RECORD=common.RECORD
META=common.META
HOME=common.HOME
AID='934464'
FUND='Raiffeisen Etalon Abszolút Hozamú Alap'
REGISTRY='1111-155'
MANAGER=common.MANAGER
CLASSES={'A':'HUF','E':'EUR','Q':'HUF','U':'USD'}
CUTOFF={'2025.12.31':'151 077 433 729 Ft','2026.06.30':'171 211 045 512 Ft'}
NAVS={'2026-01-05':{'A':'91 590 558 122','E':'117 713 573','Q':'1 968 547 787','U':'36 786 444'},'2026-07-01':{'A':'103 851 640 271','E':'146 744 192','Q':'2 107 992 654','U':'42 580 774'}}
DATES={'2026-01-05':'jan','2026-07-01':'jul'}
IDX=json.loads(Path(__file__).with_name('mnb_raiffeisen_etalon_indexed_facts.json').read_text())
ID=r'[A-Z]{2}[A-Z0-9]{8,12}'
ROW=re.compile(r'^\s*(.+?)\s+([A-Z]{3})\s+('+ID+r')\s+('+common.AMT+r')\s{2,}('+common.AMT+r')\s{2,}([0-9]+,[0-9]+)\s*$')
HEAD=r'BEFEKTETÉSI\s+ALAP\s+NETTÓ\s+ESZKÖZÉRTÉKE\s+FORDULÓNAPOT\s+KÖVETŐ\s+ELSŐ\s+KERESKEDÉSI\s+NAPON\*?'

def get(u):
 if u not in {META,common.url(AID)}:raise ValueError('source URL not allowlisted')
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/'source'
  q=subprocess.run(['curl','--silent','--show-error','--max-time','40','--max-filesize',str(common.LIMIT),'--retry','1','--retry-delay','2','--retry-max-time','60','--write-out','%{http_code}','--output',str(p),u],capture_output=True,text=True,timeout=100)
  if q.returncode or q.stdout.strip()!='200':raise ValueError('source request failed '+q.stdout.strip())
  b=p.read_bytes()
  if not 0<len(b)<=common.LIMIT:raise ValueError('source missing/oversized')
  return b,datetime.now(timezone.utc).isoformat()

def meta_check(raw):
 s=raw.decode('utf-8','strict');p=VisibleTextParser();p.feed(s);f=common.compact(' '.join(p.values))
 if not all(x in f for x in (RECORD,common.REG,'Raiffeisen','2026 féléves jelentések','Eredeti',common.PUB)):raise ValueError('metadata identity/publication mismatch')
 names=set(re.findall(r'Raiffeisen_[^\s<>]+_2026H1\.pdf',f))
 etalon=[n for n in names if 'Etalon' in n]
 if len(names)!=17 or len(etalon)!=1 or AID not in s:raise ValueError('exact catalogue membership mismatch')
 return etalon[0]

def cells(c):
 name,ccy,isin,n,v,w=c
 return [common.compact(name),ccy,isin,common.canon(common.number(n)),common.canon(common.number(v)),common.canon(common.number(w))]

def raw_cells(part):
 rows=[]
 for line in part.splitlines():
  # Only security rows, never classification subtotals, cash or derivatives.
  m=ROW.fullmatch(line)
  if m:rows.append(cells(m.groups()))
  elif re.search(r'\b[A-Z]{3}\s+'+ID+r'\s+\d',line):raise ValueError('unrecognized source row: '+common.compact(line)[:140])
 return rows

def match_table(rows,date):
 key=DATES[date];refs=[cells(x['c']) for x in IDX['indexed_facts'][key]]
 if len(rows)!=len(refs):raise ValueError(f'{date}: source row count {len(rows)} != index {len(refs)}')
 out=[];dif=[]
 for i,(r,e) in enumerate(zip(rows,refs),1):
  if r[1]!=e[1] or r[3:]!=e[3:]:raise ValueError(f'{date} row {i}: numeric/currency index mismatch raw={r[1:]} indexed={e[1:]}')
  name,ccy,isin,n,v,w=r
  if r[:3]!=e[:3]:dif.append(dict(row=i,raw_name=name,raw_isin=isin,indexed_name=e[0],indexed_isin=e[2]))
  out.append(dict(reported_security_name=name,reported_isin=isin,isin_checksum_valid=bool(re.fullmatch(r'[A-Z]{2}[A-Z0-9]{9}[0-9]',isin) and valid_isin(isin)),reported_instrument_currency=ccy,reported_nominal_amount=n,reported_value_amount=v,reported_portfolio_weight_pct=w,reported_security_kind='reported_transferable_security_nominal_type_unresolved_not_shares',source_cell_verification='raw_pdf_layout_and_independent_indexed_numeric_currency_tuple',independent_indexed_security_name=e[0],independent_indexed_isin=e[2]))
 total=sum(Decimal(x['reported_value_amount']) for x in out)
 if total!=Decimal(IDX['total'][key]):raise ValueError('source row total mismatch')
 return out,dif

def parse_text(txt):
 txt=txt.replace('\u00a0',' ').replace('\u202f',' '); flat=common.compact(txt)
 if not all(x in flat for x in (FUND,REGISTRY,MANAGER,'2026.06.30')):raise ValueError('fund identity absent')
 for date,val in CUTOFF.items():
  if not any(date in common.compact(l) and val in common.compact(l) for l in txt.splitlines()):raise ValueError('cutoff NAV missing '+date)
 sec=re.split(r'II\.\s+Vagyonkimutatás',txt,maxsplit=1,flags=re.I)[1]
 sec,rest=re.split(r'III\.\s+A forgalomban',sec,maxsplit=1,flags=re.I)
 iv=re.split(r'IV\.\s+A befektetési alap összetétele',rest,maxsplit=1,flags=re.I)[1]
 iv=re.split(r'V\.\s+',iv,maxsplit=1)[0]
 if not re.search(r'Nagyságrend:\s*Ft\b',iv):raise ValueError('HUF source denominator absent')
 scopes=re.split(HEAD,sec,flags=re.I)[1:]
 if len(scopes)!=2:raise ValueError('need two explicit Section II headings')
 tables={};series={k:[] for k in CLASSES};diffs={}
 for date,scope in zip(DATES,scopes):
  if not re.match(r'\s*'+re.escape(date.replace('-','.'))+r'\.?(?:\s|$)',scope):raise ValueError('printed date mismatch '+date)
  part=re.split(r'Banki egyenlegek',scope,maxsplit=1,flags=re.I)[0]
  p=common.compact(part);total=IDX['total'][DATES[date]];weight='93,53' if date=='2026-01-05' else '74,34'
  if f"{int(total):,}".replace(',',' ')+' '+weight not in p:raise ValueError('subtotal/weight absent '+date)
  if date=='2026-07-01' and '186 942 010 245 109,11' not in p:raise ValueError('continuation printed conflict absent')
  rows,diffs[date]=match_table(raw_cells(part),date)
  tables[date]=dict(rows=rows,printed_date=date,portfolio_as_of_date=date,reported_date_basis='first_trading_day_after_cutoff',reported_subtotal=total,reported_weight_pct=weight.replace(',','.'),computed_value_sum=total,rounding_residual_reported_subtotal_less_source_rows='0')
  cut=common.compact(scope)
  for cl,ccy in CLASSES.items():
   label=(FUND.removesuffix(' Alap') if date=='2026-07-01' and cl=='U' else FUND)+' '+cl+' sorozat';nav=NAVS[date][cl]
   if not re.search(re.escape(label)+r'\s+Nettó eszközérték\s+'+re.escape(nav)+r'\s+'+ccy+r'\b',cut,re.I):raise ValueError('dated NAV missing '+date+' '+cl)
   series[cl].append(dict(table_key=date,printed_date=date,verified_as_of_date=date,reported_class_label=label,reported_class_nav=nav,reported_nav_currency=ccy))
 classes=[dict(reported_series=k,reported_currency=v,reported_isin=None,reported_table_refs=series[k],reported_table_dates=list(DATES)) for k,v in CLASSES.items()]
 # Section IV overlap/aggregate corroboration, never additional positions.
 july_group=collections.defaultdict(lambda:[Decimal(0),Decimal(0)])
 for r in tables['2026-07-01']['rows']:
  k=(r['reported_isin'],r['reported_instrument_currency']);g=july_group[k];g[0]+=Decimal(r['reported_nominal_amount']);g[1]+=Decimal(r['reported_value_amount'])
 ivrows=raw_cells(iv);iv_by=collections.defaultdict(set)
 for name,c,isin,n,v,w in ivrows:iv_by[(isin,c)].add((Decimal(n),Decimal(v)))
 residuals=[]
 for k in sorted(set(july_group)|set(iv_by)):
  expected=tuple(july_group[k]) if k in july_group else None; candidates=iv_by[k]
  if len(candidates)!=1 or expected not in candidates:residuals.append(dict(isin=k[0],instrument_currency=k[1],section_ii_group=[str(x) for x in expected] if expected else None,section_iv_distinct_pairs=[[str(x) for x in p] for p in sorted(candidates)]))
 return dict(reported_fund_name=FUND,reported_fund_title_name=FUND,reported_fund_registry_id=REGISTRY,reported_manager_name=MANAGER,reported_manager_registry_id=common.REG,reported_unit_share_classes=classes,reported_fund_valuation_currency='HUF',reported_section_iv_currency_label='Ft',reported_section_i_aggregate_nav_currency='HUF',valuation_currency_evidence='Section IV Ft and Section I aggregate HUF NAV; native instrument currencies preserved separately.',reported_cutoff_nav_facts=CUTOFF,reported_date_conflict=None,reported_class_label_note='A/E/Q/U class NAVs separate, one fund portfolio. July U source label omits Alap; exact literal retained. July continuation subtotal printed 186942010245 (109.11%) conflicts with first-page subtotal and exact sum 127365990374 (74.34%); literal conflicting evidence retained. Section IV categories overlap and are not additional positions.',section_iv_repeated_line_count=len(ivrows),section_iv_distinct_line_count=len(iv_by),section_iv_aggregate_residuals=residuals,unselected_source_tables=[],tables=tables,source_report_period_end='2026-06-30',reported_date_basis='explicit first trading day after cutoff only',source_document_publication_date='2026-08-26',independent_index_differences=diffs,independent_index_fact_sha256=sha(Path(__file__).with_name('mnb_raiffeisen_etalon_indexed_facts.json').read_bytes()),reported_july_qualification={'initial_subtotal':'127365990374','initial_weight_pct':'74.34','continuation_subtotal':'186942010245','continuation_weight_pct':'109.11','computed_visible_source_row_sum':'127365990374','resolution':'conflicting printed subtotals; no inferred corrected denominator or additional positions'})

def stage(f,root):
 return common.stage(f,root)

def batch(root):
 root.mkdir(parents=True,exist_ok=True);p=root/'receipt.json'
 if p.exists():
  r=json.loads(p.read_text())
  for s in r['staged']:
   f=json.loads((root/'staged'/s['bundle']/'source.json').read_text())
   if stage(f,root/'staged')!=s:raise ValueError('offline replay mismatch')
  return r
 r=dict(source=SOURCE,selected_documents=1,catalogue_report_links=17,selected_table_denominator=2,source_requests=0,maximum_network_attempts=4,canonical_eligible=0,canonical_merge_performed=False,raw_payload_redistributed=False,market_denominator=None,license_url=HOME,staged=[],failed=[]);start=time.monotonic();rawinfo={}
 try:
  r['source_requests']+=1;meta,_=get(META);fname=meta_check(meta);r.update(raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta),filename=fname)
  time.sleep(1);r['source_requests']+=1;pdf,at=get(common.url(AID));rawinfo=dict(raw_pdf_sha256=sha(pdf),raw_pdf_bytes=len(pdf),raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta),retrieved_at=at)
  txt=pdf_text(pdf)
  try:
   f=parse_text(txt)
  except Exception:
   # Bounded source-only diagnostic, never raw documents. Capture necessary factual rows for offline correction.
   facts=[line.strip()[:250] for line in txt.splitlines() if re.search(r'\b[A-Z]{3}\s+'+ID+r'\s+\d|202[56]\.\d{2}\.\d{2}|Nagyságrend:|\b[A-Z]{1,2} sorozat\b|^\s*Nettó eszközérték\s+\d|FORDULÓNAPOT KÖVETŐ|Átruházható értékpapírok|Portfolió összesített nettó eszközértéke|Vagyonkimutatás|A forgalomban|befektetési alap összetétele|Alap neve:|Lajstrom száma:|Alapkezelő neve:',line,re.I)]
   (root/'diagnostic_934464.json').write_bytes(enc(dict(kind='bounded_factual_security_layout_diagnostic',**rawinfo,lines=facts[:450])))
   raise
  f.update(**rawinfo,source_record_id=RECORD+':'+AID,attachment_id=AID,source_url=META,attachment_url=common.url(AID),publication_display_local=common.PUB,publication_display_timezone=None,document_origin='Eredeti',source_vintage_available_from=at,source_payload_kind='transformed_redacted_factual_extract')
  r['staged'].append(stage(f,root/'staged'))
 except Exception as e:r['failed'].append(dict(attachment_id=AID,error=type(e).__name__+': '+str(e)[:240],**rawinfo))
 r['elapsed_seconds']=round(time.monotonic()-start,3);p.write_bytes(enc(r));return r

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=batch(a.output);print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(2 if r['failed'] or len(r['staged'])!=1 else 0)
