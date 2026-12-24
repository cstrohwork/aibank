import copy, json, tempfile, unittest
from pathlib import Path
from stage_fca_investment_trust import parse, verify, stage, StageError
def row(*cells):
    return '<tr>'+''.join('<td>'+str(c)+'</td>' for c in cells)+'</tr>'
def fixture():
    rows=[row('','', 'Valuation as at','Weight','Valuation as at'),
          row('Company','Sector','30 September 2026 £’000','%','30 September 2025 £’000')]
    v=[19058]+[10000]*8+[13288]+[5000]*49+[8888]+[1900]*6+[2057]
    for i,value in enumerate(v,1):
        rows.append(row('HSBC' if i==1 else 'Synthetic equity '+str(i),'Sector',value,'2.0','-'))
        if i==10:rows.append(row('Top ten investments','',112346,'28.4',''))
        if i==60:rows.append(row('Top sixty investments','',366234,'92.7',''))
    rows.append(row('Total equity investments','',379691,'96.1',''))
    rows.append('<tr><td colspan="2">Preference shares and Fixed Interest investments A</td><td></td><td></td><td></td></tr>')
    for name,v in [('Ecclesiastical Insurance Office 8.625%',5657),('Santander 10.375%',4539),('Standard Chartered 8.25%',3156),('Lloyds Bank 11.75%',1022),('R.E.A Holdings 9%',834),('Standard Chartered 7.375%',259)]:
        rows.append(row(name,'',v,'0.2','-'))
    rows.extend([row('Total preference shares and fixed interest investments','',15467,'3.9',''),
        row('Total equity investments','',379691,'96.1',''),row('Total investments','',395158,'100.0','')])
    return ('<html><p>RNS Number: 6365G</p><p>Aberdeen Equity Income Trust plc</p><p>10 December 2026</p><h2>Investment Portfolio</h2><table>'+''.join(rows)+'</table></html>').encode()
class StageTrust(unittest.TestCase):
    def setUp(self):
        self.f=parse(fixture(),'2026-12-24T07:00:00+00:00')
    def test_scope_and_idempotence(self):
        self.assertTrue(verify(self.f))
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)
            a=stage(self.f,out); b=stage(self.f,out)
            self.assertEqual(a,b);self.assertEqual(a['counts'],dict(positions=73,quarantined=73,entities=1,securities=73,source_documents=1))
            p=out/a['manifest_path']
            rows=[json.loads(x) for x in (p.parent/'positions.jsonl').read_text().splitlines()]
            self.assertTrue(all(r['shares'] is None and r['native_currency'] is None and r['trade_date'] is None and r['market_value'] is None and r['reported_isin'] is None for r in rows))
            self.assertTrue(all(r['reported_valuation_currency']=='GBP' and r['portfolio_as_of_date']=='2026-09-30' for r in rows))
    def test_total_mismatch_and_unknown_lineage(self):
        f=copy.deepcopy(self.f);f['positions'][0]['reported_value_gbp_thousands']+=1
        with self.assertRaises(StageError):verify(f)
        f=copy.deepcopy(self.f);f['original_public_filing_date']='2026-12-10'
        with self.assertRaises(StageError):verify(f)
    def test_header_missing(self):
        with self.assertRaises(StageError):parse(fixture().replace(b'30 September 2026',b'30 September 2025'),'2026-12-24T07:00:00+00:00')
if __name__=='__main__':unittest.main()
