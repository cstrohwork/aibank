import unittest,sys,tempfile,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_fca_tr1_disjoint_r35 as a
import test_fca_tr1_sample as n
import test_fca_tr1_censored as c
class TestR35(unittest.TestCase):
 def test_disjoint(self):
    self.assertEqual(len(set(a.PRIOR_IDS)),112);self.assertEqual(len(set(a.IDS)),6)
    self.assertFalse(set(a.IDS)&set(a.PRIOR_IDS))
 def test_indexed_header_only_no_false_numerical_check(self):
    rid=a.IDS[-1]
    f=a.numeric.parsed_facts(n.fixture(),rid,'2026-12-24T15:55:00Z')
    f['reported_notifier_name']='JPMorgan Chase & Co.'
    f['independent_indexed_field_count']=7
    f['quarantine_reasons'].append('independent_indexed_aggregate_not_available')
    with patch.dict(a.HEADERS,{rid:tuple(f[k] for k in a.FIELDS)}):
        self.assertTrue(a.check(f))
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);e=a.stage(f,p);self.assertEqual(e,a.stage(f,p))
            pos=json.loads(((p/e['manifest_path']).parent/'positions.jsonl').read_text())
            for k in ('shares','trade_date','portfolio_as_of_date'):self.assertIsNone(pos[k])
    with self.assertRaises(a.StageError):a.check(f)
 def test_exact_censor_labels_and_prior(self):
    rid=a.CENSORED_ID
    f=a.previous.parse(c.fixture().replace(b'Below minimum threshold',b'Below Minimum Threshold'),a.previous.PENDING[1],'2026-12-24T15:00:00Z')
    f['record_id']=rid
    f['reported_notifier_name']='JPMorgan Chase & Co.'
    f.update(dict(zip(a.FIELDS,a.HEADERS[rid])))
    f['independent_indexed_field_count']=14
    f.update(previous_notification_attached_pct='2.566614',previous_notification_instrument_pct='2.469379',previous_notification_total_pct='5.035993')
    self.assertTrue(a.check(f))
    f['total_voting_pct']='0'
    with self.assertRaises(a.StageError):a.check(f)
if __name__=='__main__':unittest.main()
