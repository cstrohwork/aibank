import sys,unittest,tempfile,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_trust_china_r52 as s
def fixture():
    rows=[['Name','Business',"Value £'000",'% of total assets *']]
    for n,v,p,m in s.EXPECTED:
        rows.append([n+' '+m,'fact',f'{v:,}' if v is not None else '-',p])
    rows += [['Total investments','','190,451','98.9'],['Net liquid assets','','2,082','1.1'],['Total assets','','192,533','100.0'],['Borrowings','','(7,865)','(4.1)'],["Shareholders' funds",'','184,668','95.9'],['Investments held at fair value through profit or loss','6','190,451','204,126']]
    return ('<html><p>8571V Baillie Gifford China Growth Trust plc 213800KOK5G3XYI7ZX18 23 September 2026 22 September 2026 Interim financial report List of investments at 31 July 2026 Denotes unlisted investment Includes investment in American Depositary Receipt Delisted on 27 October 2025</p><table>'+''.join('<tr>'+''.join('<td>'+c+'</td>' for c in r)+'</tr>' for r in rows)+'</table></html>').encode()
class TestChina(unittest.TestCase):
    def test_exact_complete_scope(self):
        f=s.parse(fixture(),'2026-12-26T12:00:00Z');self.assertEqual(len(f['rows']),61)
        self.assertIsNone(f['rows'][-1]['value_gbp_thousands'])
        self.assertEqual(f['rows'][-1]['reported_scope_note'],'delisted_2025-10-27')
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);e=s.stage(f,p);self.assertEqual(e,s.stage(f,p))
            pos=[json.loads(l) for l in ((p/e['manifest_path']).parent/'positions.jsonl').read_text().splitlines()]
            self.assertEqual(len(pos),61)
            self.assertIsNone(pos[-1]['market_value'])
            self.assertTrue(all(p['shares'] is None and p['native_currency'] is None and p['trade_date'] is None for p in pos))
    def test_fails_guard(self):
        for a,b in [('27,199','27,198'),('ByteDance','Different'),('⁋','†')]:
            with self.assertRaises(s.StageError):s.parse(fixture().replace(a.encode(),b.encode()),'2026-12-26T12:00:00Z')
