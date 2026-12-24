import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_amundi_h1 as a
def fixture():
 rows=[]
 for i in range(19):
  n='HU'+str(i).zfill(10)
  x=0 if i<3 else (a.TOTALS[0]-15 if i==18 else 1)
  y=0 if i==0 else (a.TOTALS[1]-17 if i==18 else 1)
  rows.append(f'Test issuer {i}   {n}   {x:,}   {y:,}    ✓'.replace(',',' '))
 return ' '.join([a.FUND,a.MANAGER,'2026. augusztus 27.','2025.12.31','2026.06.30','Érték (HUF)','magyar forint',*a.CLASS_IDS,*(f'{x:,}'.replace(',',' ') for x in a.NAV+a.TOTALS)])+'\nIV. Az értékpapírállomány összetétele:\nISIN 2025.12.31 2026.06.30\n'+'\n'.join(rows)+'\nMegjegyzés:'
class Test(unittest.TestCase):
 def test_checksum(self):
  self.assertTrue(a.valid_isin('HU0000139761'))
  self.assertFalse(a.valid_isin('HU0000139762'))
 def test_strict_table(self):
  f=a.parse_text(fixture())
  self.assertEqual(len(f['reported_rows']),19)
  self.assertEqual(sum(x['reported_values'][0] for x in f['reported_rows']),a.TOTALS[0])
  with self.assertRaises(ValueError):a.parse_text(fixture().replace('Test issuer 0',''))
  with self.assertRaises(ValueError):a.parse_text(fixture().replace('2026.06.30','2026.07.01'))
 def test_stage(self):
  f=dict(**a.parse_text(fixture()),record_id=a.RECORD,attachment_id=a.ATTACH,source_url=a.META,attachment_url=a.PDF,document_origin='Eredeti',publication_display_local='2026.08.27. 17:54:06',publication_display_timezone=None,raw_metadata_sha256='a'*64,raw_metadata_bytes=1,raw_pdf_sha256='b'*64,raw_pdf_bytes=1,retrieved_at='2026-12-23T22:00:00+00:00',source_vintage_available_from='2026-12-23T22:00:00+00:00',source_payload_kind='transformed_redacted_factual_extract')
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);r=a.stage(f,root);self.assertEqual(r,a.stage(f,root))
   self.assertEqual(r['counts']['positions'],34);self.assertEqual(r['counts']['quarantined'],38)
   self.assertEqual(r['counts']['entities'],2)
   self.assertEqual(r['date_counts']['2025-12-31']['positions'],16);self.assertEqual(r['date_counts']['2026-06-30']['positions'],18)
 def test_forbid_other_url(self):
  with self.assertRaises(ValueError):a.get('https://other.example/')
if __name__=='__main__':unittest.main()
