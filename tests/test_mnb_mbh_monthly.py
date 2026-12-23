import sys, tempfile, unittest, json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_mbh_monthly as a
KEY='K598012/2026'
META=b"""<p>K598012/2026 MBH Bank Nyrt. 10011922 hu-HU </p><p>Publik\xc3\xa1l\xc3\xa1s d\xc3\xa1tuma: 2026.12.04. 14:50:35</p><p>Dokumentum eredete: Eredeti</p><a href='949299'>Attachment</a>"""
def source():
 return '''Az MBH Bank Nyrt. részvényesei a 2026. november 30-i állapot szerint
 a 2026. november 30. napján hatályos részvényesi struktúráját
 Tulajdoni hányad (%) Szavazati jog (%)
 Zenith Asset Management Zrt. 24,84 24,87
 Corvinus BHG Zrt. 15,01 15,02
 CEE Horizon Capital Zrt. 11,38 11,40
 CEE Paramount Equity Zrt. 10,61 10,62
 Pinnacle Asset Group Zrt. 6,20 6,21
 Hungary Apex Investments Zrt. 6,19 6,19
 MBH Bank Munkavállalói Résztulajdonosi Program 5,00 5,01 Szervezet
 Közkézhányad 20,78 20,68
 Összesen 100,00 100,00
 Budapest, 2026. december 4.
 IR-2026-207'''
class TestMonthly(unittest.TestCase):
 def test_source(self):
  f=a.parse_text(KEY,source())
  self.assertEqual(len(f['reported_rows']),7)
  self.assertEqual(f['free_float_aggregate']['reported_ownership_pct'],'20.78')
  self.assertEqual(f['portfolio_as_of_date'],'2026-11-30')
 def test_mismatched_dates(self):
  with self.assertRaises(ValueError):a.parse_text(KEY,source().replace('november 30. napján','október 30. napján'))
 def test_wrong_issuer(self):
  with self.assertRaises(ValueError):a.parse_text(KEY,source().replace('MBH Bank Nyrt. részvényesei','MKB Bank Nyrt. részvényesei'))
 def test_unreconciled_or_extra_row(self):
  with self.assertRaises(ValueError):a.parse_text(KEY,source().replace('20,78','17,78'))
  with self.assertRaises(ValueError):a.parse_text(KEY,source().replace('Összesen','Extra 0,00 0,00 Összesen'))
 def test_portal_identity(self):
  self.assertEqual(a.metadata(KEY,META),('2026.12.04. 14:50:35','2026-12-04','Eredeti'))
  with self.assertRaises(ValueError):a.metadata(KEY,META.replace(b'10011922',b'99999999'))
 def test_stage_no_inference_and_dedup(self):
  f=a.parse_text(KEY,source())
  f.update(record_id=KEY,source_url=a.urls(KEY)[0],issuer_registry_id='10011922',publication_display_local='2026.12.04.14:50:35',source_document_publication_date='2026-12-04',document_origin='Eredeti',raw_metadata_sha256='a'*64,raw_pdf_sha256='b'*64,raw_metadata_bytes=1,raw_pdf_bytes=1,source_payload_kind='transformed_redacted_factual_extract',retrieved_at='2026-12-23T21:51:00+00:00',source_vintage_available_from='2026-12-23T21:51:00+00:00')
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);x=a.stage(f,p);self.assertEqual(a.stage(f,p),x);self.assertEqual(x['counts']['positions'],7);self.assertEqual(x['counts']['quarantined'],8)
   rows=[json.loads(l) for l in (p/x['bundle']/'positions.jsonl').read_text().splitlines()]
   for r in rows:
    self.assertEqual(r['portfolio_as_of_date'],'2026-11-30')
    for k in ('shares','market_value','native_currency','trade_date','original_public_filing_date','latest_position_specific_amendment_date','reported_isin','ultimate_parent_id'):self.assertIsNone(r[k])
if __name__=='__main__':unittest.main()
