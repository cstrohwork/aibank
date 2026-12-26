import sys, unittest, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_trust_polar_r50 as s
def fixture():
    rows=[]
    for i in range(1,98):
        n,v,p=s.EXPECTED.get(str(i),(f'synthetic-{i}',1,'0.1'))
        rows.append([str(i),'',n,'industry','region',f'{v:,}' if v is not None else '-','',p,''])
    rows[89][5]=f'{6821949 - sum(int(r[5].replace(",","")) for r in rows[:89]):,}'
    rows += [['','Total equities','','','','6,846,646','','93.5',''],['','Total net assets','','','','7,324,872','','100.0',''],['Closing fair value','6,846,646']]
    return ('<p>7842L Polar Capital Technology Trust PLC 10 July 2026 9 July 2026 Full Portfolio as at 30 April 2026 portfolio comprised 97</p><table>'+''.join('<tr>'+''.join('<td>'+c+'</td>' for c in r)+'</tr>' for r in rows)+'</table>').encode()
class PolarTest(unittest.TestCase):
    def test_stage_replay(self):
        f=s.parse(fixture(),'2026-12-26T11:00:00Z');self.assertEqual(len(f['rows']),97);self.assertEqual(f['rows'][-1]['value_gbp_thousands'],None)
        self.assertIsNone(f['original_public_filing_date']);self.assertIsNone(f['latest_position_specific_amendment_date'])
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(s.stage(f,Path(tmp)),s.stage(f,Path(tmp)))
    def test_mismatch(self):
        with self.assertRaises(s.StageError):s.parse(fixture().replace(b'Nvidia',b'wrong'),'2026-12-26T11:00:00Z')
        with self.assertRaises(s.StageError):s.parse(fixture().replace(b'650,148',b'650,149'),'2026-12-26T11:00:00Z')
