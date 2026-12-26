import unittest,sys,tempfile,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_trust_nait_r47 as s
def html():
    rows=[['Company','Industry classification',"£'000",'portfolio']]
    for n,e in enumerate(s.EXPECTED,1):
        rows.append([e[0],'TEST',str(e[1]),e[2]])
        if n in (10,20,30,40):
            k=list(s.SUBTOTALS)[n//10-1];rows.append([k,'',str(s.SUBTOTALS[k]),''])
    rows.extend([['Total investments','','485893','98.2'],['Net current assets','','8828','1.8'],['Total assets','','494721','100.0'],['Investments held at fair value through profit or loss','485893','504594']])
    return ('<html>7395B '+s.FUND+' '+s.LEI+' 24 April 2026 23 April 2026 Investment portfolio as at 31 January 2026<table>'+''.join('<tr>'+''.join('<td>'+c+'</td>' for c in r)+'</tr>' for r in rows)+'</table></html>').encode()
class TestNAIT(unittest.TestCase):
 def test_parse_replay(self):
    f=s.parse(html(),'2026-12-26T08:00:00Z')
    self.assertEqual(len(f['rows']),48);self.assertEqual(f['source_document_publication_date'],'2026-04-24')
    with tempfile.TemporaryDirectory() as td:
        p=Path(td);e=s.stage(f,p);self.assertEqual(e,s.stage(f,p))
        pos=[json.loads(x) for x in ((p/e['manifest_path']).parent/'positions.jsonl').read_text().splitlines()]
        self.assertEqual(len(pos),48)
        for r in pos:
            for k in ('shares','native_currency','trade_date','original_public_filing_date','latest_position_specific_amendment_date'):self.assertIsNone(r[k])
 def test_mismatch(self):
    with self.assertRaises(s.StageError):s.parse(html().replace(b'22578',b'22579'),'2026-12-26T08:00:00Z')
 def test_wrong_date(self):
    with self.assertRaises(s.StageError):s.parse(html().replace(b'24 April 2026',b'25 April 2026'),'2026-12-26T08:00:00Z')
if __name__=='__main__':unittest.main()
