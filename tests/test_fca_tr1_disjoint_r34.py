import unittest,sys,tempfile,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_fca_tr1_disjoint_r34 as a
import test_fca_tr1_sample as n
import test_fca_tr1_censored as c
class TestR34(unittest.TestCase):
 def test_disjoint(self):
    self.assertEqual(len(set(a.PRIOR_IDS)),106);self.assertEqual(len(set(a.IDS)),6)
    self.assertFalse(set(a.IDS)&set(a.PRIOR_IDS))
 def test_unindexed_numeric_facts_not_misrepresented(self):
    f=a.parse(n.fixture(),a.PENDING[0],'2026-12-24T15:00:00Z');self.assertEqual(f['independent_indexed_field_count'],0)
    self.assertIn('independent_indexed_facts_not_available',f['quarantine_reasons'])
    with tempfile.TemporaryDirectory() as td:
        p=Path(td);r=a.stage(f,p);self.assertEqual(r,a.stage(f,p));pos=json.loads(((p/r['manifest_path']).parent/'positions.jsonl').read_text())
        self.assertIsNone(pos['shares']);self.assertIsNone(pos['trade_date']);self.assertIsNone(pos['portfolio_as_of_date'])
    with self.assertRaises(a.StageError):a.parse(n.fixture(),a.IDS[0],'2026-12-24T15:00:00Z')
 def test_censor_exact_label_and_blank(self):
    f=a.parse(c.fixture().replace(b'Below minimum threshold',b'Below Minimum Threshold'),a.PENDING[1],'2026-12-24T15:00:00Z')
    self.assertTrue(all(f[k] is None for k in a.censored.KEYS));self.assertEqual(f['current_censor_status']['total_voting_pct'],'Below Minimum Threshold')
    self.assertEqual(f['previous_notification_instrument_pct'],'0.000000')
    with self.assertRaises(a.StageError):a.parse(c.fixture().replace(b'Below minimum threshold',b'0',1),a.PENDING[1],'2026-12-24T15:00:00Z')
if __name__=='__main__':unittest.main()
