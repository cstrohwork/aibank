import sys,tempfile,unittest
from pathlib import Path
from html import escape
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_fca_murray_historical_r44 as a

def row(*v):return '<tr>'+''.join('<td>'+escape(str(x))+'</td>' for x in v)+'</tr>'
def fixture():
    rs=[row('Security','Country',"£'000",'%')]
    for i,(name,country,value,weight) in enumerate(a.ANCHORS,1):
        rs.append(row('Unilever A' if name=='Unilever' else name,country,f'{value:,}',weight))
        for label,(n,v,w) in a.SUBTOTALS.items():
            if i==n:rs.append(row(label,'',f'{v:,}',w))
    summary=[row(k,*v) for k,v in a.SUMMARY.items()]
    other_total=row('Total Investments','','1,788,727','100.0')
    return ('<html><body><p>RNS Number : 4224V</p><p>Murray International Trust PLC</p><p>15 August 2025</p><p>Legal Entity Identifier (LEI): '+a.LEI+'</p><p>HALF-YEARLY REPORT FOR THE SIX MONTHS ENDED 30 JUNE 2025</p><p>Directors’ Responsibility Statement</p><p>For and on behalf of the Board of Murray International Trust PLC</p><p>Fixture</p><p>Chair</p><p>14 August 2025</p><p>This Half Yearly Financial Report was approved by the Board on 14 August 2025.</p><p>Summary of Net Assets</p><table>'+other_total+''+''.join(summary)+'</table><p>Investment Portfolio</p><p>As at 30 June 2025</p><table>'+''.join(rs)+'</table><table>'+other_total+'</table><p>A Holding comprises UK and Netherlands securities, split £18,581,000 and £16,842,000 respectively.</p></body></html>').encode()
class TestMurray(unittest.TestCase):
    def test_verified_scope_and_replay(self):
        f=a.parse(fixture(),'2026-12-26T03:05:00+00:00')
        self.assertEqual(len(f['positions']),54)
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)
            s=a.stage(f,out)
            self.assertEqual(s,a.stage(f,out));self.assertEqual(s['counts']['positions'],54)
            self.assertEqual(s['counts']['quarantined'],54)
    def test_bad_row(self):
        with self.assertRaises(a.StageError):a.parse(fixture().replace(b'85,427',b'85,428'),'2026-12-26T03:05:00+00:00')
    def test_missing_anchor(self):
        with self.assertRaises(a.StageError):a.parse(fixture().replace(b'Philip Morris International',b'Unknown'),'2026-12-26T03:05:00+00:00')
    def test_missing_holder_date(self):
        with self.assertRaises(a.StageError):a.parse(fixture().replace(b'As at 30 June 2025',b'As at 31 July 2026'),'2026-12-26T03:05:00+00:00')
    def test_wrong_first_total_rejected(self):
        bad=fixture().replace(b'<td>85,427</td>',b'<td>85,427</td>',1).replace(b'<tr><td>top ten investments</td>',b'<tr><td>total investments</td>',1)
        with self.assertRaises(a.StageError):a.parse(bad,'2026-12-26T03:05:00+00:00')
    def test_known_dates_not_amendments(self):
        f=a.parse(fixture(),'2026-12-26T03:05:00+00:00')
        self.assertEqual(f['portfolio_as_of_date'],'2025-06-30')
        self.assertEqual(f['source_document_publication_date'],'2025-08-15')
        self.assertEqual(f['source_report_board_approval_date'],'2025-08-14')
        self.assertEqual(f['source_directors_responsibility_statement_date'],'2025-08-14')
        self.assertIsNone(f['original_public_filing_date'])
        self.assertIsNone(f['latest_position_specific_amendment_date'])
        self.assertIsNone(f['trade_date'])
    def test_nonadditive_unilever_components(self):
        f=a.parse(fixture(),'2026-12-26T03:05:00+00:00')
        u=next(r for r in f['positions'] if r['reported_security_name']=='Unilever')
        self.assertEqual(sum(u['reported_nonadditive_country_valuation_components_gbp_thousands'].values()),u['reported_value_gbp_thousands'])
        self.assertEqual(len(f['positions']),54)
