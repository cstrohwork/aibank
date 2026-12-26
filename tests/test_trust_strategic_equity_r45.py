import sys,unittest,tempfile
from pathlib import Path
sys.path.insert(0,'scripts')
import stage_trust_strategic_equity_r45 as a
from international_ownership_stage import StageError
def fixture():
 rows=[['Company','Sector','Date of first Investment','Cost','Valuation','% invested as 30 June 2026','prior','% of net assets']]+[[n,'Sector','Jan 2026',str(c),str(v),w+'%','0',nav+'%'] for n,c,v,w,nav in a.EXPECTED]+[['Total investments','','','','121864','','','94.5%'],['Investments held at fair value through profit or loss','121864'],['Net assets','128941']]
 return ('<html><table>'+''.join('<tr>'+''.join('<td>'+x+'</td>' for x in row)+'</tr>' for row in rows)+'</table></html>').encode()
class T(unittest.TestCase):
 def test_parse_replay(self):
  f=a.parse(fixture(),'2026-12-26T00:00:00+00:00')
  self.assertEqual(len(f['rows']),16);self.assertIsNone(f['source_document_publication_date'])
  with tempfile.TemporaryDirectory() as p:
   self.assertEqual(a.stage(f,Path(p)),a.stage(f,Path(p)))
 def test_mismatch(self):
  with self.assertRaises(StageError):a.parse(fixture().replace(b'16562',b'16563'),'2026-12-26T00:00:00+00:00')
if __name__=='__main__':unittest.main()
