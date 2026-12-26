import unittest,tempfile,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_otp_2025q4_manual_r45 as m
class Test(unittest.TestCase):
 def test_independent(self):
  f=m.capsule('2026-12-26T05:55:00Z');self.assertEqual(len(f['reported_rows']),5)
  self.assertFalse(f['raw_text_parser_verified']);self.assertIsNone(f['source_document_publication_date'])
  self.assertEqual(f['original_public_filing_date'],'2026-03-06')
  with self.assertRaises(ValueError):m.capsule('2026-12-26T05:55:00Z',m.MNB_ROWS,m.BSE_ROWS[:-1])
 def test_exact(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);a=m.bundle(root,'2026-12-26T05:55:00Z');self.assertEqual(a,m.bundle(root,'2026-12-26T05:55:00Z'))
   self.assertEqual(a['staged']['counts']['quarantined'],6)
   rows=[json.loads(s) for s in (root/a['staged']['bundle']/'positions.jsonl').read_text().splitlines()]
   self.assertTrue(all(x['source_document_publication_date'] is None and x['original_public_filing_date']=='2026-03-06' and x['trade_date'] is None and x['latest_position_specific_amendment_date'] is None and x['native_currency'] is None and not x['raw_text_parser_verified'] for x in rows))
if __name__=='__main__':unittest.main()
