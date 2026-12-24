import json,tempfile,unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_orkney_pension_top10 as s
COVER='Annual Report and Accounts of the Orkney\n Islands Council Pension Fund\n2025/2026'
TABLE='The top 10 direct equity holdings within the Fund at 31 March 2026 were:\n                    Market\nCompany           Value of\n                  Holding\n                    £m\n'+'\n'.join(n+'   '+v for n,v in s.EXPECTED)+'\nInvestment Performance'
class TestOrkney(unittest.TestCase):
    def test_parse_exact(self):
        self.assertEqual(s.parse_text(COVER,TABLE),s.EXPECTED)
    def test_fail_closed(self):
        for table in (TABLE.replace('2026 were','2025 were'),TABLE.replace('£m','£'),TABLE.replace('NVIDIA   14.9','NVIDIA   15.0'),TABLE.replace('Royalty Pharma   6.0','')):
            with self.assertRaises(s.StageError):s.parse_text(COVER,table)
        with self.assertRaises(s.StageError):s.parse_text('Draft '+COVER,TABLE)
    def test_stage_noncanonical(self):
        f=dict(source_record_id=s.RECORD,source_url=s.URL,source_pdf_sha256='a'*64,source_pdf_bytes=100,retrieved_at='2026-12-24T04:00:00Z',source_report='final annual report and accounts 2025/2026',source_pdf_page=9,holder_name=s.FUND,portfolio_as_of_date=s.ASOF,source_document_publication_date=None,original_public_filing_date=None,latest_position_specific_amendment_date=None,trade_date=None,coverage_type='reported_top_10_direct_equity_holdings_not_full_portfolio',valuation_currency='GBP',source_value_unit='GBP_millions_displayed_one_decimal',rows=[dict(source_row=i,reported_security_name=n,reported_market_value_gbp_millions=v) for i,(n,v) in enumerate(s.EXPECTED,1)])
        with tempfile.TemporaryDirectory() as d:
            out=Path(d);rec=s.stage(f,out);self.assertEqual(rec,s.stage(f,out))
            b=(out/rec['manifest_path']).parent
            p=[json.loads(l) for l in (b/'positions.jsonl').read_text().splitlines()]
            self.assertEqual(len(p),10);self.assertEqual(p[0]['reported_market_value_gbp'],'14900000')
            self.assertTrue(all(a['shares'] is None and a['native_currency'] is None and a['market_value'] is None and a['ultimate_parent_id'] is None for a in p))
            self.assertFalse(list(out.rglob('*.pdf')))
            (b/'positions.jsonl').write_text('tamper')
            with self.assertRaises(s.StageError):s.stage(f,out)
if __name__=='__main__':unittest.main()
