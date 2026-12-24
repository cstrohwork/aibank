import json,sys,tempfile,unittest,re
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_raiffeisen_h1_batch5 as a

def rowlayout(row,nom):
 m=re.fullmatch(r'(.+?) ([A-Z]{3}) ([A-Z]{2}[A-Z0-9]{9}[0-9]) '+re.escape(nom)+r' ('+a.AMT+r') ([0-9]+,[0-9]+)',row)
 if not m:raise AssertionError(row)
 name,ccy,isin,val,weight=m.groups()
 return '    '.join((name,ccy,isin,nom,val,weight))
def fixture(k):
 r=a.REPORTS[k]
 lines=[r['fund'],r['fund_registry'],a.MANAGER,*[d+' '+v for d,v in r['cutoff_nav_facts'].items()],'II. Vagyonkimutatás']
 if k=='934460':lines.insert(3,'Raiffeisen Nachhaltigkeit Solide AT0000A20F02')
 for key,spec in r['tables'].items():
  lines += ['BEFEKTETÉSI ALAP NETTÓ ESZKÖZÉRTÉKE FORDULÓNAPOT KÖVETŐ ELSŐ KERESKEDÉSI NAPON',spec['printed_date'].replace('-','.')+'.','Instrumentum Devizanem ISIN Névérték Eszköz érték %','Átruházható értékpapírok '+f"{int(spec['total']):,}".replace(',',' ')+' '+spec['weight'].replace('.',','),*[rowlayout(x,n) for x,n in zip(spec['rows'],spec['nominals'])],'Banki egyenlegek']
  for cl,v in r['classes'].items():lines += [r['fund']+' '+cl+' sorozat','Nettó eszközérték '+('3 509 709 269' if key=='undated_table_2' else '10 000')+' '+v]
 lines += ['III. A forgalomban lévő befektetési jegyek száma','Portfolió összesített nettó eszközértéke 2026.07.01-jén 3 509 709 269','IV. A befektetési alap összetétele','Nagyságrend: '+r['currency_label']]
 if k=='934460':lines += ['Raiffeisen Nemzetközi Kötvény Alapok Alapja U sorozat']
 else:lines += [rowlayout(x,n) for x,n in zip(r['tables']['undated_table_2']['rows'],r['tables']['undated_table_2']['nominals'])]
 lines += ['V. Az alapkezelő működésében']
 return '\n'.join(lines)

class Test(unittest.TestCase):
 def test_disjoint_scope(self):
  self.assertEqual(set(a.REPORTS),{'934460','934467'})
  self.assertEqual([len(t['rows']) for r in a.REPORTS.values() for t in r['tables'].values()],[1,1,16,30])
  with self.assertRaises(ValueError):a.get(a.url('934462'))
 def test_date_conflict_and_no_double_count(self):
  f=a.parse_text('934467',fixture('934467'))
  self.assertEqual(f['tables']['2026-01-05']['portfolio_as_of_date'],'2026-01-05')
  self.assertEqual(f['tables']['undated_table_2']['printed_date'],'2026-01-05')
  self.assertIsNone(f['tables']['undated_table_2']['portfolio_as_of_date'])
  self.assertEqual(f['reported_date_conflict']['separate_section_iii_nav_date'],'2026-07-01')
  self.assertEqual(f['reported_date_conflict']['section_iv_repeat_distinct_security_lines'],30)
  self.assertEqual(a.parse_text('934467',fixture('934467').replace('2026.07.01-jén','2026.07.01-én')),f)
  self.assertEqual(sum(len(x['rows']) for x in f['tables'].values()),46)
  for bad in (fixture('934467').replace('2026.07.01-jén 3 509 709 269','2026.07.01-jén 3 509 709 268'),fixture('934467').replace('2 743 835 359','2 743 835 360')):
   with self.assertRaises(ValueError):a.parse_text('934467',bad)
 def test_class_label_hold(self):
  f=a.parse_text('934460',fixture('934460'))
  self.assertEqual(f['reported_fund_valuation_currency'],'EUR')
  self.assertIn('different fund',f['reported_class_label_note'])
  self.assertEqual(len(f['reported_unit_share_classes']),4)
  self.assertTrue(all(x['reported_isin'] is None for x in f['reported_unit_share_classes']))
  self.assertTrue(all(row['reported_security_kind']=='reported_fund_unit' for t in f['tables'].values() for row in t['rows']))
 def test_immutable_stage_no_inferred_date(self):
  f=a.parse_text('934467',fixture('934467'))
  f.update(source_record_id='fixture',attachment_id='934467',attachment_url=a.url('934467'),publication_display_local=a.PUB,document_origin='Eredeti',source_payload_kind='transformed_redacted_factual_extract',raw_pdf_sha256='x',raw_pdf_bytes=1,raw_metadata_sha256='y',raw_metadata_bytes=1,retrieved_at='2026-12-24T12:00:00Z',source_vintage_available_from='2026-12-24T12:00:00Z')
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);s=a.stage(f,p);self.assertEqual(a.stage(f,p),s)
   rows=[json.loads(x) for x in (p/s['bundle']/'positions.jsonl').read_text().splitlines()]
   held=[json.loads(x) for x in (p/s['bundle']/'quarantine.jsonl').read_text().splitlines()]
   self.assertEqual(len(rows),46);self.assertEqual(len({x['position_id'] for x in rows}),46)
   self.assertEqual(sum(x['portfolio_as_of_date'] is None for x in rows),30)
   self.assertEqual(sum('date_conflict' in x['reason'] for x in held),30)
   self.assertTrue(all(x['shares'] is None and x['trade_date'] is None and x['ownership_percentage'] is None and x['market_value'] is None and x['valuation_currency']=='HUF' for x in rows))
