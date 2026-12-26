import copy,json,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
import stage_mnb_mbh_summary_indexed_r41 as m
W=ROOT/'CapitalSignal/source-handoffs/hu_mbh_summary_r41_indexed_witness.json'
class Indexed(unittest.TestCase):
 def test_stage_and_replay(self):
  with tempfile.TemporaryDirectory() as d:
   d=Path(d);r=m.batch(W,d);self.assertEqual(r['counts'],dict(entities=7,positions=7,quarantined=10,securities=1,source_documents=1))
   self.assertFalse(r['raw_text_parser_verified']);self.assertEqual(r['incremental_distinct_holder_asof_groups'],0)
   rows=[json.loads(s) for s in (d/'staged'/r['bundle']/'positions.jsonl').read_text().splitlines()]
   self.assertTrue(all('withheld' in x['aggregation_eligibility'] and x['raw_text_parser_verified'] is False for x in rows))
   for x in rows:
    for k in ('trade_date','native_currency','original_public_filing_date','latest_position_specific_amendment_date','ownership_denominator_shares','ultimate_parent_id','reported_isin'):self.assertIsNone(x[k])
 def test_fail_closed(self):
  f=json.loads(W.read_text())
  for k,v in [('raw_pdf_sha256','unknown'),('raw_text_parser_verified',True),('trade_date','2026-09-30'),('incremental_distinct_holder_asof_groups',7)]:
   x=copy.deepcopy(f);x[k]=v
   with self.assertRaises(AssertionError):m.validate(x)
  x=copy.deepcopy(f);x['reported_rows'][0]['reported_shares']+=1
  with self.assertRaises(AssertionError):m.validate(x)
if __name__=='__main__':unittest.main()
