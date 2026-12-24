import sys,tempfile,unittest,json,copy
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_raiffeisen_h1_batch3 as a
ROW1='RAFORTE Q    HUF    HU0000722871    331 406 490    1 492 572    1,50'
ROW2='RAFORTE Q    HUF    HU0000722871    548 048 304    2 952 858    2,57'
def fixture():
 r=copy.deepcopy(a.REPORTS['934473'])
 r['tables']={'2026-01-05':dict(total='1492572',weight='1.50',rows=[a.compact(ROW1)]),'2026-07-01':dict(total='2952858',weight='2.57',rows=[a.compact(ROW2)])}
 lines=[r['fund'],r['fund_registry'],a.MANAGER,*[date+' '+v for date,v in r['cutoff_nav_facts'].items()],'EQ 2026. május 26-án','II. Vagyonkimutatás','FORDULÓNAPOT KÖVETŐ ELSŐ KERESKEDÉSI NAPON']
 for (date,spec),row in zip(r['tables'].items(),(ROW1,ROW2)):
  lines += [date.replace('-','.')+'.','Instrumentum Devizanem ISIN Névérték Eszköz érték %','Átruházható értékpapírok '+f"{int(spec['total']):,}".replace(',',' '),row,'Banki egyenlegek']
  for k,v in r['classes'].items():
   if k=='EQ' and date=='2026-01-05':continue
   lines += [r['fund']+' '+k+' sorozat','Nettó eszközérték 10 000 '+v]
 lines += ['III. A forgalomban lévő befektetési jegyek száma','IV. A befektetési alap összetétele','Nagyságrend: EUR','V. Az alapkezelő működésében']
 return r,'\n'.join(lines)
class Test(unittest.TestCase):
 def test_exact_disjoint_scope(self):
  self.assertEqual(set(a.REPORTS),{'934466','934473'})
  self.assertEqual([len(t['rows']) for r in a.REPORTS.values() for t in r['tables'].values()],[57,61,30,26])
  with self.assertRaises(ValueError):a.get(a.url('934472'))
 def test_source_dates_and_overlap(self):
  r,t=fixture()
  with patch.dict(a.REPORTS,{'934473':r}):
   f=a.parse_text('934473',t)
   self.assertEqual(f['reported_fund_valuation_currency'],'EUR')
   q=next(x for x in f['reported_unit_share_classes'] if x['reported_series']=='EQ')
   self.assertEqual(q['reported_table_dates'],['2026-07-01'])
   self.assertEqual(q['source_reported_launch_date'],'2026-05-26')
   self.assertEqual(f['tables']['2026-01-05']['rows'][0]['reported_cross_fund_unit_class_candidate']['related_reported_fund_registry_id'],'1111-168')
   self.assertIsNone(f['tables']['2026-01-05']['rows'][0]['reported_cross_fund_unit_class_candidate']['canonical_entity_id'])
   for bad in (t.replace('Nagyságrend: EUR','Nagyságrend: Ft'),t.replace('2026. május 26-án','2026. május 27-én'),t.replace('RAFORTE Q','RAFORTE R')):
    with self.assertRaises(ValueError):a.parse_text('934473',bad)
 def test_stage_and_duplicate_ids(self):
  r,t=fixture()
  with patch.dict(a.REPORTS,{'934473':r}):
   f=a.parse_text('934473',t)
  first=f['tables']['2026-01-05']
  # Synthetic regression: preserve distinct source lines even with equal ISIN.
  first['rows'].append(dict(first['rows'][0]))
  f.update(source_record_id='fixture',attachment_id='934473',attachment_url=a.url('934473'),publication_display_local=a.PUB,document_origin='Eredeti',source_payload_kind='transformed_redacted_factual_extract',raw_pdf_sha256='x',raw_pdf_bytes=1,raw_metadata_sha256='y',raw_metadata_bytes=1,retrieved_at='2026-12-24T09:00:00Z',source_vintage_available_from='2026-12-24T09:00:00Z')
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);s=a.stage(f,p);self.assertEqual(a.stage(f,p),s)
   rows=[json.loads(x) for x in (p/s['bundle']/'positions.jsonl').read_text().splitlines()]
   self.assertEqual(len(rows),3);self.assertEqual(len({x['position_id'] for x in rows}),3)
   self.assertEqual(sum(x['source_duplicate_isin'] for x in rows),2)
   self.assertTrue(all(x['shares'] is None and x['trade_date'] is None and x['ownership_percentage'] is None and x['valuation_currency']=='EUR' and x['native_currency']=='HUF' for x in rows))
 def test_row_guard(self):
  with self.assertRaises(ValueError):a.parse_table(ROW1.replace('1 492 572','1 492 573'),a.REPORTS['934473']['tables']['2026-01-05'])
