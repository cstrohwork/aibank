import json,sys,tempfile,unittest,re
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_raiffeisen_h1_batch7 as a

def rowlayout(row,nom):
 m=re.fullmatch(r'(.+?) ([A-Z]{3}) ([A-Z]{2}[A-Z0-9]{9}[0-9]) '+re.escape(nom)+r' ('+a.AMT+r') ([0-9]+,[0-9]+)',row)
 if not m:raise AssertionError(row)
 name,ccy,isin,val,weight=m.groups()
 return '    '.join((name,ccy,isin,nom,val,weight))

def fixture(k):
 r=a.REPORTS[k]
 lines=[r['fund'],r['fund_registry'],a.MANAGER,*[d+' '+v for d,v in r['cutoff_nav_facts'].items()],'2024. március 26-án nullára csökkent','II. Vagyonkimutatás']
 for key,spec in r['tables'].items():
  lines += [('BEFEKTETÉSI ALAP NETTÓ ESZKÖZÉRTÉKE FORDULÓNAPOT KÖVETŐ ELSŐ KERESKEDÉSI NAPON' if k=='934468' else 'BEFEKTETÉSI ALAP NETTÓ ESZKÖZÉRTÉKE'),spec['printed_date'].replace('-','.')+'.','Instrumentum Devizanem ISIN Névérték Eszköz érték %','Átruházható értékpapírok '+f"{int(spec['total']):,}".replace(',',' ') + (',00' if k=='934468' and key=='2026-01-05' else '')+' '+spec['weight'].replace('.',','),*[rowlayout(x,n) for x,n in zip(spec['rows'],spec['nominals'])],'Banki egyenlegek']
  if k=='934469':lines+=['Ingatlanok']
  for cl,nv in spec['class_navs'].items():
   label=r['fund']+' '+cl+' sorozat'
   lines += [label,'Nettó eszközérték '+nv+' '+r['classes'][cl]]
 lines += ['III. A forgalomban lévő befektetési jegyek száma','Raiffeisen Ingatlan Alap L sorozat (db, USD)','Forgalomban lévő befektetési jegyek 2026.01.05-én -','Forgalomban lévő befektetési jegyek 2026.07.01-én -','IV. A befektetési alap összetétele','Nagyságrend: '+r['currency_label']]
 spec=r['tables']['2026-07-01']
 lines += [rowlayout(x,n) for x,n in zip(spec['rows'],spec['nominals'])]
 lines += ['V. Az alapkezelő működésében']
 return '\n'.join(lines)

class Test(unittest.TestCase):
 def test_disjoint_scope(self):
  self.assertEqual(set(a.REPORTS),{'934468','934469'})
  self.assertEqual([len(t['rows']) for r in a.REPORTS.values() for t in r['tables'].values()],[33,31,3,2])
  with self.assertRaises(ValueError):a.get(a.url('934462'))
 def test_bond_four_classes(self):
  f=a.parse_text('934468',fixture('934468'))
  self.assertEqual(f['section_iv_repeated_line_count'],31)
  self.assertEqual(len(f['reported_unit_share_classes']),4)
  self.assertTrue(all(x['reported_table_dates']==['2026-01-05','2026-07-01'] for x in f['reported_unit_share_classes']))
  for bad in (fixture('934468').replace('2026.07.01.','2026.01.05.'),fixture('934468').replace('8 075 403 250','8 075 403 251')):
   with self.assertRaises(ValueError):a.parse_text('934468',bad)
 def test_property_fund_securities_only(self):
  f=a.parse_text('934469',fixture('934469'))
  self.assertEqual(f['reported_fund_valuation_currency'],'HUF')
  self.assertEqual(len(f['reported_unit_share_classes']),9)
  b=next(x for x in f['reported_unit_share_classes'] if x['reported_series']=='B')
  self.assertEqual([x['reported_class_nav'] for x in b['reported_table_refs']],['0','0'])
  self.assertIn('USD conflicts',f['reported_class_label_note'])
  self.assertTrue(all(x['reported_isin'] is None for x in f['reported_unit_share_classes']))
  self.assertEqual(f['section_iv_repeated_line_count'],2)
  self.assertTrue(all(row['reported_security_kind']=='reported_debt_security_nominal_not_shares' for t in f['tables'].values() for row in t['rows']))
  for bad in (fixture('934469').replace('2024. március 26','2024. március 25'),fixture('934469').replace('L sorozat (db, USD)','L sorozat (db, HUF)'),fixture('934469').replace('Ingatlanok','OTHER')):
   with self.assertRaises(ValueError):a.parse_text('934469',bad)
 def test_immutable_stage_no_inferred_dates(self):
  for k,count in [('934468',64),('934469',5)]:
   f=a.parse_text(k,fixture(k))
   f.update(source_record_id='fixture:'+k,attachment_id=k,attachment_url=a.url(k),publication_display_local=a.PUB,document_origin='Eredeti',source_payload_kind='transformed_redacted_factual_extract',raw_pdf_sha256='x',raw_pdf_bytes=1,raw_metadata_sha256='y',raw_metadata_bytes=1,retrieved_at='2026-12-24T12:55:00Z',source_vintage_available_from='2026-12-24T12:55:00Z')
   with tempfile.TemporaryDirectory() as td:
    p=Path(td);s=a.stage(f,p);self.assertEqual(a.stage(f,p),s)
    rows=[json.loads(x) for x in (p/s['bundle']/'positions.jsonl').read_text().splitlines()]
    held=[json.loads(x) for x in (p/s['bundle']/'quarantine.jsonl').read_text().splitlines()]
    self.assertEqual(len(rows),count);self.assertEqual(len(held),count);self.assertEqual(len({x['position_id'] for x in rows}),count)
    self.assertTrue(all(x['shares'] is None and x['trade_date'] is None and x['ownership_percentage'] is None and x['market_value'] is None and x['valuation_currency']=='HUF' and x['original_public_filing_date'] is None and x['latest_position_specific_amendment_date'] is None for x in rows))
