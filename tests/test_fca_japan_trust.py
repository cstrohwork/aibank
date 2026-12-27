import sys,json,tempfile,unittest
from pathlib import Path
from decimal import Decimal,ROUND_HALF_UP
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_fca_japan_trust as a
def synthetic_rows():
    # Fixture only, not acquisition evidence.
    first=a.INDEX[:-2];last=a.INDEX[-2:]
    remain=a.TOTAL-sum(int(x[1]) for x in a.INDEX)
    middle=[]
    for i in range(30):
        v=remain//30+(remain%30 if i==29 else 0)
        w=(Decimal(v)*100/a.TOTAL).quantize(Decimal('.1'),rounding=ROUND_HALF_UP)
        middle.append(['Fixture '+str(i),str(v),str(w)])
    return first+middle+last
def synthetic_html():
    rows=synthetic_rows()
    def row(cells):return '<tr>'+''.join('<td>'+x+'</td>' for x in cells)+'</tr>'
    return ('<html><body><p>RNS Number : 7012A</p><p>Baillie Gifford Japan Trust PLC</p><p>28 October 2026</p><p>Legal Entity Identifier: '+a.LEI+'</p>'
        '<h2>List of Investments</h2><p>As at 31 August 2026</p><table>'+row(['Name','Business','2026 Value £’000','2026 % of total investments','Absolute* performance %'])
        +''.join(row([n,'description omitted from output',v,w,'(1.3)']) for n,v,w in rows)
        +row(['Total investments','','836,791','100.0',''])+'</table><table>'
        +row(['Listed equities','836,791','889,768'])+row(['Total financial asset investments','836,791','889,768'])+'</table></body></html>').encode()
def facts():return a.parse(synthetic_html(),'2026-12-24T15:04:00+00:00')
class TestJapanTrust(unittest.TestCase):
    def test_table_parse_and_rights_safe_fields(self):
        f=facts();self.assertEqual(f['disclosed_row_count'],len(synthetic_rows()));self.assertTrue(a.verify(f))
        self.assertNotIn('description omitted',json.dumps(f));self.assertNotIn('performance',json.dumps(f))
        r=a.shape(['Test #','description','1,000','0.1','3.1'])
        self.assertEqual(r['reported_security_name'],'Test');self.assertEqual(r['reported_security_label_markers'],'#')
    def test_reject_truncated_or_wrong_label_or_bad_date(self):
        f=facts();f['positions'].pop()
        with self.assertRaises(a.StageError):a.verify(f)
        f=facts();f['positions'][1]['reported_security_name']=f['positions'][0]['reported_security_name']
        with self.assertRaises(a.StageError):a.verify(f)
        f=facts();f['positions'][0]['reported_security_name']='bad'
        with self.assertRaises(a.StageError):a.verify(f)
        with self.assertRaises(a.StageError):a.parse(synthetic_html().replace(b'28 October 2026',b'29 October 2026'),'2026-12-24T00:00:00+00:00')
    def test_stage_replay_and_no_inference(self):
        with tempfile.TemporaryDirectory() as d:
            f=facts();root=Path(d);e=a.stage(f,root);self.assertEqual(e,a.stage(f,root))
            self.assertEqual(e['counts']['positions'],len(synthetic_rows()))
            b=(root/e['manifest_path']).parent;p=json.loads((b/'positions.jsonl').read_text().splitlines()[0])
            for k in ('native_currency','shares','market_value','trade_date','latest_position_specific_amendment_date','original_public_filing_date'):self.assertIsNone(p[k])
            self.assertEqual(p['reported_valuation_currency'],'GBP');self.assertEqual(p['pct_portfolio_basis'],'listed_holdings_only')
            self.assertEqual(p['reported_holder_lei'],a.LEI);self.assertEqual(p['reported_market_value_gbp'],'44688000')
            self.assertIn('withheld',p['aggregation_eligibility'])
if __name__=='__main__':unittest.main()
