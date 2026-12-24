import sys,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_raiffeisen_h1_batch2 as a
RAW={
 '934472':('RMEGA RZ VTA   EUR   AT0000A28LH8   68 025,00   4 457 910 623,00   95,48','RMEGA RZ VTA   EUR   AT0000A28LH8   68 600,00   5 075 392 883,00   96,36','RMEGA RZ VTA   EUR   AT0000A28LH8   68 600   5 075 392 883   96,36'),
 '934463':('RCM A1TWL9   EUR   AT0000A1TWL9   301 367,00   43 589 722,88   96,34','RCM A1TWL9   EUR   AT0000A1TWL9   293 867   45 349 555   96,44','RCM A1TWL9   EUR   AT0000A1TWL9   293 867   45 349 555   96,44'),
}
def fixture(aid):
 r=a.REPORTS[aid];first,second,iv=RAW[aid]
 lines=[r['fund'],r['fund_registry'],a.MANAGER,r['underlying_name'],r['underlying_isin']]
 lines += [date+' '+v for date,v in r['cutoff_nav_facts'].items()]
 lines += ['II. Vagyonkimutatás','FORDULÓNAPOT KÖVETŐ ELSŐ KERESKEDÉSI NAPON']
 for (date,spec),line in zip(r['tables'].items(),(first,second)):
  lines += [date.replace('-','.')+'.','Instrumentum Devizanem ISIN Névérték Eszköz érték %','Átruházható értékpapírok '+f"{int(spec['total']):,}".replace(',',' '),line,'Banki egyenlegek']
  lines += [r['fund']+' '+s+' sorozat' for s in r['classes']]
 lines += ['III. A forgalomban lévő befektetési jegyek száma','IV. A befektetési alap összetétele','Nagyságrend: '+r['currency_label'],'Instrumentum Devizanem ISIN kód Névérték Eszköz érték %',iv,'V. Az alapkezelő működésében']
 return '\n'.join(lines)
class Test(unittest.TestCase):
 def test_source_currency_and_residual(self):
  h=a.parse_text('934472',fixture('934472'));e=a.parse_text('934463',fixture('934463'))
  self.assertEqual(h['reported_fund_valuation_currency'],'HUF')
  self.assertEqual(e['reported_fund_valuation_currency'],'EUR')
  self.assertEqual(e['tables']['2026-01-05']['computed_value_sum'],'43589722.88')
  self.assertEqual(e['tables']['2026-01-05']['rounding_residual_reported_subtotal_less_source_rows'],'0.12')
  self.assertEqual(len(e['tables']),2)
 def test_denomination_wrong_or_missing(self):
  t=fixture('934463')
  for q in (t.replace('Nagyságrend: EUR','Nagyságrend: Ft'),t.replace('45 218 142 €','45 218 142 Ft'),t.replace('2026.07.01.','2026.06.30.')):
   with self.assertRaises((ValueError,IndexError)):a.parse_text('934463',q)
 def test_repeated_table_mismatch(self):
  t=fixture('934463');q=t.rsplit('45 349 555',1)
  with self.assertRaises(ValueError):a.parse_text('934463',q[0]+'45 349 556'+q[1])
 def test_strict_row_and_no_prior_reacquisition(self):
  self.assertTrue(set(a.REPORTS).isdisjoint({'934471','934461'}))
  for t in ('',RAW['934463'][0].replace('43 589 722,88','43 589 723,88')):
   with self.assertRaises(ValueError):a.parse_table(t,a.REPORTS['934463']['tables']['2026-01-05'])
  with self.assertRaises(ValueError):a.get(a.url('934461'))
 def test_stage_replay_and_temporal_semantics(self):
  f=a.parse_text('934463',fixture('934463'))
  f.update(source_record_id='sample',attachment_id='934463',attachment_url=a.url('934463'),publication_display_local=a.PUB,document_origin='Eredeti',source_payload_kind='transformed_redacted_factual_extract',raw_pdf_sha256='x',raw_pdf_bytes=1,raw_metadata_sha256='y',raw_metadata_bytes=1,retrieved_at='2026-12-24T08:00:00Z',source_vintage_available_from='2026-12-24T08:00:00Z')
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);s=a.stage(f,p);self.assertEqual(a.stage(f,p),s)
   rows=[json.loads(x) for x in (p/s['bundle']/'positions.jsonl').read_text().splitlines()]
   self.assertEqual(len(rows),2);self.assertEqual({x['holder_observation_id'] for x in rows},{rows[0]['holder_observation_id']})
   self.assertTrue(all(x['shares'] is None and x['trade_date'] is None and x['original_public_filing_date'] is None and x['latest_position_specific_amendment_date'] is None and x['lookthrough_exposure'] is None and x['valuation_currency']=='EUR' and x['native_currency']=='EUR' and x['source_report_period_end']=='2026-06-30' for x in rows))
   self.assertEqual({x['portfolio_as_of_date'] for x in rows},{'2026-01-05','2026-07-01'})
