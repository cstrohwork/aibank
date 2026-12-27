import copy,sys,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import acquire_nzsf_r42 as a
import stage_nzsf_r42 as s
def fixture():
    g='Global Equities';n='NZ Equities'
    return [(g,2,['','New Zealand Superannuation Fund Equity Listing as at 31 December 2024']),
        (g,4,['','direct exposure to listed companies, by country of risk; indirect exposure']),
        (g,6,['']+s.GLOBAL_HEADER),(g,7,['','New Zealand','Example','1','6.50','classification not reusable']),
        (g,8,['','','Total','','6.50','']),(g,9,['','Grand Total','','','6.50','']),
        (n,3,['','NZ Equities only - Percentage of issued holding']),(n,5,['']+s.NZ_HEADER),
        (n,6,['','New Zealand','Example','1','','6.50','0.01']),(n,7,['','','Total','','','6.50',''])]
class Test(unittest.TestCase):
    def test_license_gate(self):
        grant=b'You can reproduce this copyright material free of charge without further permission; reproduce the material accurately; do not use in a derogatory manner or a misleading context; acknowledge the source and copyright status; copyright of a third party excluded'
        a.check_license(grant)
        with self.assertRaises(s.StageError):a.check_license(grant.replace(b'free of charge',b'for a fee'))
    def test_index_gate(self):
        raw=f'<a download href="{a.PATH}">Uploaded: 17 February 2025</a>'.encode()
        a.check_index(raw)
        with self.assertRaises(s.StageError):a.check_index(raw+raw)
    def test_reconcile_and_reject(self):
        t=s.parse_tables(fixture(),a.ASOF);self.assertEqual(t['global_grand_total']['value_nzd'],'6.50')
        self.assertNotIn('classification not reusable',json.dumps(t))
        b=copy.deepcopy(fixture());b[-1][2][5]='7.00'
        with self.assertRaises(s.StageError):s.parse_tables(b,a.ASOF)
    def test_source_grand_precision_and_blank_percentage(self):
        r=copy.deepcopy(fixture());r[5][2][4]='6.500101';r[-2][2][6]=''
        v=s.parse_tables(r,a.ASOF)
        self.assertEqual(v['global_grand_total']['raw_value'],'6.500101')
        self.assertIsNone(v['nz_subset_rows'][0]['reported_ownership_pct'])
        self.assertIsNone(v['nz_subset_rows'][0]['reported_ownership_fraction_raw'])
        r[3][2][4]='6.500101'
        with self.assertRaises(s.StageError):s.parse_tables(r,a.ASOF)
    @patch('stage_nzsf_r42.check_workbook',return_value=(b'test',None))
    @patch('stage_nzsf_r42.read_xlsx_rows',side_effect=lambda _:fixture())
    def test_replay_grain_temporal_currency(self,rows,check):
        d=dict(portfolio_as_of_date=a.ASOF,source_url=a.URL,original_workbook_sha256=s.sha256_bytes(b'test'),
           original_workbook_bytes=4,source_index_sha256='a'*64,source_license_sha256='b'*64,
           retrieved_at='2026-12-25T12:00:00+00:00',reported_index_upload_date=a.UPLOADED,
           expected_global_rows=1,expected_nz_subset_rows=1,expected_global_total_nzd='6.50')
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);x,r=s.stage(p/'x',p/'stage',d)
            y,r2=s.stage(p/'x',p/'replay',d)
            self.assertEqual(r,r2)
            self.assertEqual((x/'positions.jsonl').read_bytes(),(y/'positions.jsonl').read_bytes())
            v=json.loads((x/'positions.jsonl').read_text())
            self.assertIsNone(v['native_currency']);self.assertEqual(v['valuation_currency'],'NZD')
            for k in ['trade_date','reported_isin','reported_share_class','original_public_filing_date','latest_position_specific_amendment_date','ultimate_parent_id','ownership_denominator_shares']:self.assertIsNone(v[k])
            self.assertEqual(v['reported_holding_pct'],'1.00')
            self.assertEqual(r['overlap_rows_added'],0);self.assertEqual(r['eligible_canonical_positions'],0)
if __name__=='__main__': unittest.main()
