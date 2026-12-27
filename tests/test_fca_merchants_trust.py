import sys,json,tempfile,unittest
from pathlib import Path
from decimal import Decimal,ROUND_HALF_UP
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_fca_merchants_trust as a
def synthetic_facts():
    # Synthetic only, not acquisition: 40 independent anchors plus invented
    # fixture rows to exercise full-table arithmetic and fail-closed checks.
    rows=[]
    for n,(name,value,weight,international) in enumerate(a.INDEX):
        rows.append(dict(reported_security_name=name,reported_security_label=name+(' 1' if international else ''),
            reported_international_stock_footnote=international,reported_value_gbp_thousands=int(value),reported_pct_listed_holdings=weight,
            reported_benchmark_weight_pct=None,reported_benchmark_weight_printed='-',source_table=1,source_row=n+1))
    r=a.TOTAL-sum(x['reported_value_gbp_thousands'] for x in rows)
    count=a.N-len(rows)
    for n in range(count):
        v=r//count+(r%count if n==count-1 else 0)
        w=(Decimal(v)*100/a.TOTAL).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
        rows.append(dict(reported_security_name='Synthetic fixture row '+str(n),reported_security_label='Synthetic fixture row '+str(n),
            reported_international_stock_footnote=False,reported_value_gbp_thousands=v,reported_pct_listed_holdings=str(w),
            reported_benchmark_weight_pct=None,reported_benchmark_weight_printed='-',source_table=1,source_row=41+n))
    return dict(positions=rows,source_record_id=a.RECORD,source_document_publication_date=a.PUB,portfolio_as_of_date=a.ASOF,
        reported_total_listed_equity_value_gbp_thousands=a.TOTAL,retrieved_at='2026-12-24T14:00:00+00:00',
        raw_source_sha256='a'*64,raw_source_bytes=1000)
class TestMerchants(unittest.TestCase):
    def test_shape_and_footnote_and_blank(self):
        r=a.shape(['Coloplast 1','Medical Equipment & Services','16,988','1.51','-'])
        self.assertEqual(a.indexed_tuple(r),['Coloplast','16988','1.51',True])
        self.assertIsNone(r['reported_benchmark_weight_pct'])
    def test_truncation_overlap_and_anchor_rejected(self):
        f=synthetic_facts(); self.assertTrue(a.verify(f))
        f['positions'].pop()
        with self.assertRaises(a.StageError):a.verify(f)
        f=synthetic_facts(); f['positions'][1]['reported_security_name']=f['positions'][0]['reported_security_name']
        with self.assertRaises(a.StageError):a.verify(f)
        f=synthetic_facts(); f['positions'][0]['reported_security_name']='wrong anchor'
        with self.assertRaises(a.StageError):a.verify(f)
    def test_stage_replay_and_no_inference(self):
        with tempfile.TemporaryDirectory() as d:
            f=synthetic_facts();root=Path(d);e=a.stage(f,root);self.assertEqual(e,a.stage(f,root));self.assertEqual(e['counts']['positions'],a.N)
            b=(root/e['manifest_path']).parent
            p=json.loads((b/'positions.jsonl').read_text().splitlines()[0])
            self.assertIsNone(p['native_currency']);self.assertIsNone(p['shares']);self.assertIsNone(p['market_value'])
            self.assertEqual(p['reported_valuation_currency'],'GBP');self.assertEqual(p['pct_portfolio_basis'],'listed_holdings_only')
            self.assertIsNone(p['trade_date']);self.assertIsNone(p['latest_position_specific_amendment_date']);self.assertIsNone(p['original_public_filing_date'])
            self.assertEqual(p['reported_market_value_gbp'],'65908000'); self.assertIn('withheld',p['aggregation_eligibility'])
if __name__=='__main__':unittest.main()
