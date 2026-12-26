import sys,tempfile,unittest
from pathlib import Path
from html import escape
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_fca_murray_historical_r43 as a

def row(*v):return '<tr>'+''.join('<td>'+escape(str(x))+'</td>' for x in v)+'</tr>'
def fixture():
    rs=[row('Security','Country',"£'000",'%')]
    for i,(name,country,value,weight) in enumerate(a.ANCHORS,1):
        rs.append(row('Unilever A' if name=='Unilever' else name,country,f'{value:,}',weight))
        for label,(n,v,w) in a.SUBTOTALS.items():
            if i==n:rs.append(row(label,'',f'{v:,}',w))
    summary=[row(k,*v) for k,v in a.SUMMARY.items()]
    return ('<html><body><p>RNS Number : 4224V</p><p>Murray International Trust PLC</p><p>15 August 2025</p><p>Legal Entity Identifier (LEI): '+a.LEI+'</p><p>HALF-YEARLY REPORT FOR THE SIX MONTHS ENDED 30 JUNE 2025</p><p>Summary of Net Assets</p><table>'+''.join(summary)+'</table><p>Investment Portfolio</p><p>As at 30 June 2025</p><table>'+''.join(rs)+'</table></body></html>').encode()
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
