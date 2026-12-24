import json, tempfile, unittest,sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_threshold_sample as a

def meta(k):
 s=a.SAMPLES[k]
 return ('<html><div>'+ ' | '.join([k,s['issuer'],s['reg'],s['published'],s['lang'],s['filename'],'Eredeti','jelentős szavazati jog birtoklására vonatkozó bejelentések',s['doc_id']])+'</div></html>').encode()

TEXT='''az Eprolius Hungary Zrt. közvetlen tulajdonban lévő részvénydarabszáma 5 211 508 darabra nőtt
arány 86,86%-ra emelkedett 84,80%-ról
küszöbérték átlépésének vagy elérésének időpontjav: 2026.12.17.
küszöbérték átlépéséről 2026. december 21. napján szerzett tudomást
Eprolius Ingatlan Nyrt. A sorozatú Törzsrészvény HU0000188776. 01-10-140062
5 088 231 db 5 088 231 db 5 211 508 db 5 211 508 db 0 db 86,86% 0%
5 088 231 db 5 088 231 db 5 211 508 db 5 211 508 db 0 db 86,86% 0%'''
T='2026-12-23T20:00:00.123456+00:00'
K='K625357/2026'
class TestMNB(unittest.TestCase):
 def test_aggregate_held_and_immutable(self):
  with patch.object(a,'pdf_text',return_value=TEXT):
   f=a.parsed(K,meta(K),b'%PDF-fixture',T)
  self.assertEqual(f['reported_direct_shares'],'5211508')
  self.assertEqual(f['reported_transaction_and_crossing_date'],'2026-12-17')
  with tempfile.TemporaryDirectory() as td:
   r=a.stage(f,Path(td));self.assertEqual(a.stage(f,Path(td)),r)
   p=Path(td)/r['bundle']; pos=json.loads((p/'positions.jsonl').read_text())
   for k in ['portfolio_as_of_date','trade_date','original_public_filing_date','latest_position_specific_amendment_date','ownership_denominator_shares','native_currency','ultimate_parent_id']:
    self.assertIsNone(pos[k])
   self.assertEqual(pos['shares'],'5211508')
   self.assertEqual(r['counts']['quarantined'],1)
   self.assertFalse((p/'source.pdf').exists())
 def test_metadata_and_table_mismatch(self):
  with self.assertRaises(ValueError):a.metadata(K,meta(K).replace(b'951958',b'xxxxxx'))
  with patch.object(a,'pdf_text',return_value=TEXT.replace('5 211 508 darabra','5 211 509 darabra')):
   with self.assertRaises(ValueError):a.parsed(K,meta(K),b'%PDF-fixture',T)
 def test_portal_attachment_mismatch_never_position(self):
  k='K624939/2026'
  with patch.object(a,'pdf_text',return_value='WABERER’S INTERNATIONAL Nyrt HU0000120720'):
   f=a.parsed(k,meta(k),b'%PDF-fixture',T)
  with tempfile.TemporaryDirectory() as td:
   r=a.stage(f,Path(td));self.assertEqual(r['counts']['positions'],0);self.assertEqual(r['counts']['quarantined'],1)
   self.assertEqual(f['hold_reason'],'portal_issuer_pdf_issuer_mismatch')
if __name__=='__main__':unittest.main()
