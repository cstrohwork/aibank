import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import recover_fca_tr1_r36_0224b as a
class TestRecovery(unittest.TestCase):
 def test_exact_scope_and_corrected_dates(self):
    self.assertEqual(a.p.INDEX[a.RECORD]['threshold_crossing_date'],'2026-10-20')
    self.assertEqual(a.p.INDEX[a.RECORD]['issuer_notified_date'],'2026-10-22')
    self.assertEqual(len(set(a.p.PRIOR_IDS)),118)
    self.assertIn(a.RECORD,a.p.IDS)
 def test_reject_different_raw(self):
    with self.assertRaises(a.StageError):a.parse(b'not exact raw','2026-12-24T17:00:00Z')
