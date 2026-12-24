import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_raiffeisen_h1 as a
class Test(unittest.TestCase):
 def test_fractional_nominal(self):
  spec=a.REPORTS['934461']['tables']['2026-07-01']
  rows,total=a.parse_table('RAIFNACH VTA    EUR   AT0000A20EZ2    71 738,38    5 497 598 056,00    97,39',spec)
  self.assertEqual(rows[0]['reported_nominal_amount'],'71738.38')
  self.assertEqual(rows[0]['reported_value_amount'],'5497598056.00')
  self.assertEqual(rows[0]['reported_instrument_currency'],'EUR')
 def test_invalid_or_incomplete(self):
  spec=a.REPORTS['934461']['tables']['2026-07-01']
  for t in ('','RAIFNACH VTA    EUR   AT0000A20EZ2    71 738,38    5 497 598 057,00    97,39','RAIFNACH VTA EUR AT0000A20EZ2 71 738,38 5 497 598 056,00 97,39'):
   with self.assertRaises(ValueError):a.parse_table(t,spec)
 def test_scope(self):
  self.assertEqual(len(a.REPORTS['934471']['tables']['2026-07-01']['rows']),66)
  self.assertEqual(len(a.REPORTS['934461']['tables']),2)
  self.assertNotIn('2026-06-30',a.REPORTS['934471']['tables'])
 def test_stage_replay(self):
  rows,_=a.parse_table('RAIFNACH VTA    EUR   AT0000A20EZ2    71 738,38    5 497 598 056,00    97,39',a.REPORTS['934461']['tables']['2026-07-01'])
  f=dict(reported_fund_name='sample',reported_fund_registry_id='1111-75',reported_unit_share_classes=[],tables={'2026-07-01':dict(rows=rows,reported_subtotal='5497598056',computed_value_sum='5497598056.00')},source_report_period_end='2026-06-30',reported_date_basis='first_trading_day_after_cutoff',source_document_publication_date='2026-08-26',source_record_id='sample',attachment_id='934461',attachment_url=a.url('934461'),publication_display_local=a.PUB,document_origin='Eredeti',source_payload_kind='transformed_redacted_factual_extract',raw_pdf_sha256='x',raw_pdf_bytes=1,raw_metadata_sha256='y',raw_metadata_bytes=1,retrieved_at='2026-12-24T06:00:00Z',source_vintage_available_from='2026-12-24T06:00:00Z')
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);s=a.stage(f,p);self.assertEqual(a.stage(f,p),s)
   x=__import__('json').loads((p/s['bundle']/'positions.jsonl').read_text())
   self.assertIsNone(x['shares']);self.assertIsNone(x['trade_date']);self.assertIsNone(x['original_public_filing_date']);self.assertEqual(x['portfolio_as_of_date'],'2026-07-01');self.assertEqual(x['source_report_period_end'],'2026-06-30');self.assertEqual(x['native_currency'],'EUR');self.assertEqual(x['valuation_currency'],'HUF')
