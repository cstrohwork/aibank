import unittest,sys,tempfile,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_fca_tr1_disjoint_r37 as a
import test_fca_tr1_sample as n
class TestR37(unittest.TestCase):
 def test_disjoint(self):
    self.assertEqual(len(set(a.PRIOR_IDS)),124);self.assertEqual(len(set(a.IDS)),8)
    self.assertFalse(set(a.IDS)&set(a.PRIOR_IDS))
 def test_numeric_witness_mismatch_and_canonical_hold(self):
    rid=a.IDS[0]
    f=a.numeric.parsed_facts(n.fixture(),rid,'2026-12-24T18:01:00Z')
    f['reported_notifier_name']='JPMorgan Chase & Co.'
    with patch.dict(a.INDEX,{rid:{k:f[k] for k in ['threshold_crossing_date','issuer_notified_date','total_voting_pct']}}):
        f['independent_indexed_field_count']=4
        self.assertTrue(a.check(f))
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);e=a.stage(f,p);self.assertEqual(e,a.stage(f,p))
            pos=json.loads(((p/e['manifest_path']).parent/'positions.jsonl').read_text())
            for k in ('shares','trade_date','portfolio_as_of_date','native_currency','original_public_filing_date','latest_position_specific_amendment_date'):self.assertIsNone(pos[k])
        f['threshold_crossing_date']=f['issuer_notified_date']
        if f['threshold_crossing_date']!=a.INDEX[rid]['threshold_crossing_date']:
            with self.assertRaises(a.StageError):a.check(f)
    with patch.dict(a.INDEX,{rid:dict(total_voting_pct='999')}):
        f['independent_indexed_field_count']=2
        with self.assertRaises(a.StageError):a.check(f)
 def test_reject_unselected_notifier_and_guard_censor(self):
    rid=a.IDS[0];f=a.numeric.parsed_facts(n.fixture(),rid,'2026-12-24T18:01:00Z')
    f['reported_notifier_name']='Other';f['independent_indexed_field_count']=1
    with self.assertRaises(a.StageError):a.check(f)
    self.assertEqual(len(a.EXPECTED_CENSORED),2)
    rid=next(iter(a.EXPECTED_CENSORED));f['record_id']=rid;f['reported_notifier_name']='JPMorgan Chase & Co.'
    with patch.dict(a.INDEX,{rid:{}}):
        f['independent_indexed_field_count']=5
        with self.assertRaises(a.StageError):a.check(f)
if __name__=='__main__':unittest.main()
