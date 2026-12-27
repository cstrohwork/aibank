import copy,sys,tempfile,unittest
from pathlib import Path
from html import escape
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_fca_smithson_r41 as a

def row(*v):return '<tr>'+''.join('<td>'+escape(str(x))+'</td>' for x in v)+'</tr>'
def fixture():
    rs=[row('Security','Country of incorporation',"Fair value £'000",'% of investments')]
    for i,(name,country,value,weight) in enumerate(a.ANCHORS,1):
        rs.append(row(name,country,f'{value:,}',weight))
        for label,(n,v,w) in a.SUBTOTALS.items():
            if i==n:rs.append(row(label,'',f'{v:,}',w))
    return ('<html><body><p>RNS Number : 1976R</p><p>Smithson Investment Trust PLC</p><p>02 February 2026</p><p>LEI: '+a.LEI+'</p><p>INTERIM RESULTS ANNOUNCEMENT</p><p>Investments held as at 31 December 2025</p><table>'+''.join(rs)+'</table><p>Condensed Statement of Financial Position (Unaudited)</p><table>'+row('Investments held at fair value through profit or loss',3,'1,697,977','2,127,041')+row('Total equity','','1,720,475','2,129,897')+'</table><p>The Interim Report was approved by the Board of Directors on 30 January 2026. All investments are listed.</p></body></html>').encode()
class TestSmithson(unittest.TestCase):
    def test_verified_scope_and_replay(self):
        f=a.parse(fixture(),'2026-12-26T02:05:00+00:00')
        self.assertEqual(len(f['positions']),32)
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)
            s=a.stage(f,out)
            self.assertEqual(s,a.stage(f,out));self.assertEqual(s['counts']['positions'],32)
            self.assertEqual(s['counts']['quarantined'],32)
    def test_bad_row(self):
        with self.assertRaises(a.StageError):a.parse(fixture().replace(b'99,469',b'99,470'),'2026-12-26T02:05:00+00:00')
    def test_missing_anchor(self):
        with self.assertRaises(a.StageError):a.parse(fixture().replace(b'Moncler',b'Unknown'),'2026-12-26T02:05:00+00:00')
    def test_missing_holder_date(self):
        with self.assertRaises(a.StageError):a.parse(fixture().replace(b'30 January 2026',b'31 January 2026'),'2026-12-26T02:05:00+00:00')
