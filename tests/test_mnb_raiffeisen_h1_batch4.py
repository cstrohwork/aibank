import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_raiffeisen_h1_batch4 as a

def fixture():
 r=a.REPORTS['934462']
 lines=[r['fund'],r['fund_registry'],a.MANAGER,'Raiffeisen Nachhaltigkeit ShortTerm AT0000A31LJ8',*[d+' '+v for d,v in r['cutoff_nav_facts'].items()],'II. Vagyonkimutatás','FORDULÓNAPOT KÖVETŐ ELSŐ KERESKEDÉSI NAPON']
 for date,spec in r['tables'].items():
  n,v=('279 903,00','11 829 530 412,00') if date=='2026-01-05' else ('259 353,00','10 188 094 392,00')
  lines += [date.replace('-','.')+'.','Instrumentum Devizanem ISIN Névérték Eszköz érték %','Átruházható értékpapírok '+f"{int(spec['total']):,}".replace(',',' '),f'RCM NCHLT BO   EUR   AT0000A31LJ8    {n}    {v}    95,54','Banki egyenlegek']
  for k,v in r['classes'].items():lines += [r['fund']+' '+k+' sorozat','Nettó eszközérték 10 000 '+v]
 lines += ['III. A forgalomban lévő befektetési jegyek száma','IV. A befektetési alap összetétele','Nagyságrend: EUR','V. Az alapkezelő működésében']
 return '\n'.join(lines)

class Test(unittest.TestCase):
 def test_scope(self):
  self.assertEqual(set(a.REPORTS),{'934462','934465'})
  self.assertEqual([len(t['rows']) for r in a.REPORTS.values() for t in r['tables'].values()],[1,1,26,30])
  with self.assertRaises(ValueError):a.get(a.url('934473'))
 def test_currency_conflict_and_dates(self):
  f=a.parse_text('934462',fixture())
  self.assertIsNone(f['reported_fund_valuation_currency'])
  self.assertEqual(f['reported_section_iv_currency_label'],'EUR')
  self.assertEqual(f['reported_section_i_aggregate_nav_currency'],'HUF')
  self.assertEqual(f['source_report_period_end'],'2026-06-30')
  self.assertEqual(set(f['tables']),{'2026-01-05','2026-07-01'})
  self.assertTrue(all(row['reported_security_kind']=='reported_fund_unit' for t in f['tables'].values() for row in t['rows']))
  for bad in (fixture().replace('Nagyságrend: EUR','Nagyságrend: Ft'),fixture().replace('279 903,00','279 904,00'),fixture().replace('Raiffeisen Nachhaltigkeit ShortTerm','unknown')):
   with self.assertRaises(ValueError):a.parse_text('934462',bad)
 def test_immutable_stage_no_rollup(self):
  f=a.parse_text('934462',fixture())
  f.update(source_record_id='fixture',attachment_id='934462',attachment_url=a.url('934462'),publication_display_local=a.PUB,document_origin='Eredeti',source_payload_kind='transformed_redacted_factual_extract',raw_pdf_sha256='x',raw_pdf_bytes=1,raw_metadata_sha256='y',raw_metadata_bytes=1,retrieved_at='2026-12-24T11:00:00Z',source_vintage_available_from='2026-12-24T11:00:00Z')
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);s=a.stage(f,p);self.assertEqual(a.stage(f,p),s)
   rows=[json.loads(x) for x in (p/s['bundle']/'positions.jsonl').read_text().splitlines()]
   held=[json.loads(x) for x in (p/s['bundle']/'quarantine.jsonl').read_text().splitlines()]
   self.assertEqual(len(rows),2);self.assertEqual(len({x['position_id'] for x in rows}),2)
   self.assertTrue(all(x['shares'] is None and x['trade_date'] is None and x['ownership_percentage'] is None and x['valuation_currency'] is None and x['native_currency']=='EUR' and x['market_value'] is None for x in rows))
   self.assertTrue(all('currency_conflict' in x['reason'] for x in held))
