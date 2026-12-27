import sys,json,unittest,tempfile,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_fca_murray_historical_r44_manual as a
CAPSULE=Path(__file__).resolve().parents[1]/'CapitalSignal/source-handoffs/murray_historical_r44_indexed_source_facts.json'
class TestManual(unittest.TestCase):
    def test_source_and_replay(self):
        f=json.loads(CAPSULE.read_bytes());self.assertTrue(a.verify(f))
        self.assertEqual(len(f['positions']),54)
        self.assertEqual(sum(x['reported_value_gbp_thousands'] for x in f['positions']),1788727)
        with tempfile.TemporaryDirectory() as d:
            out=Path(d);r=a.manual_acquire(CAPSULE,out);self.assertEqual(r,a.manual_acquire(CAPSULE,out))
            self.assertFalse(r['raw_parser_recovered']);self.assertEqual(r['source_requests'],0)
            b=(out/'staged'/r['staged']['manifest_path']).parent
            p=[json.loads(x) for x in (b/'positions.jsonl').read_text().splitlines()]
            self.assertTrue(all(x['portfolio_as_of_date']=='2025-06-30' and x['source_document_publication_date']=='2025-08-15' and x['source_report_board_approval_date']=='2025-08-14' and x['source_directors_responsibility_statement_date']=='2025-08-14' for x in p))
            self.assertTrue(all(x['native_currency'] is None and x['shares'] is None and x['original_public_filing_date'] is None and x['latest_position_specific_amendment_date'] is None and x['trade_date'] is None for x in p))
            self.assertEqual(len(p),54)
    def test_fail_closed_inferred_or_wrong_fields(self):
        orig=json.loads(CAPSULE.read_bytes())
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);cp=root/'c.json'
            for k,v in [('raw_parser_recovered',True),('raw_source_sha256','unverified'),('raw_source_bytes',300823),('original_public_filing_date','2025-08-15'),('latest_position_specific_amendment_date','2025-08-14'),('trade_date','2025-06-30')]:
                f=copy.deepcopy(orig);f[k]=v;cp.write_text(json.dumps(f))
                with self.assertRaises(a.StageError):a.manual_acquire(cp,root/'out')
            f=copy.deepcopy(orig);f['positions'][20]['reported_value_gbp_thousands']+=1;cp.write_text(json.dumps(f))
            with self.assertRaises(a.StageError):a.manual_acquire(cp,root/'out')
            f=copy.deepcopy(orig);f['positions'][20]['source_table']='raw_html_table';cp.write_text(json.dumps(f))
            with self.assertRaises(a.StageError):a.manual_acquire(cp,root/'out')
    def test_unilever_not_additive(self):
        f=json.loads(CAPSULE.read_bytes());u=next(x for x in f['positions'] if x['reported_security_name']=='Unilever')
        self.assertEqual(sum(u['reported_nonadditive_country_valuation_components_gbp_thousands'].values()),u['reported_value_gbp_thousands'])
        self.assertEqual(len(f['positions']),54)
