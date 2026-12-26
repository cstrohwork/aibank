import unittest,sys,tempfile,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_fca_tr1_disjoint_r39 as a
import test_fca_tr1_sample as n
class TestR39(unittest.TestCase):
 def test_disjoint(self):
    self.assertEqual(len(set(a.PRIOR_IDS)),130);self.assertEqual(len(set(a.IDS)),6)
    self.assertFalse(set(a.IDS)&set(a.PRIOR_IDS))
    self.assertTrue(all('rns_number' in i and 'source_document_publication_date' in i for i in a.INDEX.values()))
 def test_exact_original_facts_and_replay_no_inferred(self):
    rid=a.IDS[-1]
    f=a.numeric.parsed_facts(n.fixture(),rid,'2026-12-25T22:55:00Z')
    f['reported_notifier_name']='JPMorgan Chase & Co.'
    f['quarantine_reasons'].append('independent_indexed_aggregate_not_available')
    f['independent_indexed_field_count']=2
    with patch.dict(a.INDEX,{rid:dict(total_voting_pct=f['total_voting_pct'])}):
        self.assertTrue(a.check(f))
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);e=a.stage(f,p);self.assertEqual(e,a.stage(f,p))
            pos=json.loads(((p/e['manifest_path']).parent/'positions.jsonl').read_text())
            for k in ('shares','trade_date','portfolio_as_of_date'):self.assertIsNone(pos[k])
    with patch.dict(a.INDEX,{rid:dict(total_voting_pct='999')}):
        with self.assertRaises(a.StageError):a.check(f)
 def test_indexed_censor_required(self):
    rid=next(iter(a.INDEXED_CENSOR_IDS))
    f=a.numeric.parsed_facts(n.fixture(),rid,'2026-12-25T23:59:00Z')
    f['reported_notifier_name']='JPMorgan Chase & Co.'
    f['independent_indexed_field_count']=3
    with patch.dict(a.INDEX,{rid:dict(total_voting_pct=f['total_voting_pct'])}):
        with self.assertRaisesRegex(a.StageError,'censor absent'):a.check(f)
 def test_reject_unselected_notifier(self):
    f=a.numeric.parsed_facts(n.fixture(),a.IDS[-1],'2026-12-25T22:55:00Z')
    f['reported_notifier_name']='Other';f['independent_indexed_field_count']=1
    with self.assertRaises(a.StageError):a.check(f)
if __name__=='__main__':unittest.main()
