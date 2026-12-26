import json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_otp_history_r45 as m
def fixture(key):
 x=m.SAMPLES[key]
 a=['2025. első kilenc hónap TULAJDONOSI STRUKTÚRA szeptember 30 Teljes alaptőke','ÖSSZESEN 100,00% 100,00% 280.000.010 100,00% 100,00% 280.000.010','Saját részvények² 2,52% 0,00% 7.049.823 4,43% 0,00% 12.405.462'] if key==m.HU else ['SUMMARY OF THE FULL-YEAR 2025 RESULTS OWNERSHIP STRUCTURE, SHAREHOLDING AND VOTING PROPORTION 31 December 2025 Total registered capital','TOTAL 100.00% 100.00% 280,000,010 100.00% 100.00% 280,000,010']
 a.append(x['head'])
 for name,(nat,typ,n,p,v) in zip(x['names'],x['expected']):
  a.append(f"{name} {nat} {typ} {n:,} {p}% {v}%".replace(',','.') .replace(p+'%',p.replace('.',',')+'%').replace(v+'%',v.replace('.',',')+'%')+' -' if key==m.HU else f'{name} {nat} {typ} {n:,} {p}% {v}%')
 a.append('2025. április 9-én 2025 3Q végére az együttes befolyás elérte az 5,11%-ot.' if key==m.HU else 'As a result of transactions concluded on April 9, 2025. At the end of 4Q 2025, their combined voting right reached 5.15%.')
 return '\n'.join(a)
def meta(key,origin='Eredeti',link=''):
 x=m.SAMPLES[key];pub='2025.11.15. 0:10:00' if key==m.HU else '2026.03.15. 0:10:00'
 return f"<p>{key} {m.ISSUER} {m.REG} {x['lang']}-GB negyedéves jelentés {x['att']}</p><p>Dokumentum eredete: {origin} Publikálás dátuma: {pub} {link}</p>".encode()
class Test(unittest.TestCase):
 def test_exact(self):
  for key,n in [(m.HU,4),(m.EN,5)]:
   a=m.parse_text(key,fixture(key));self.assertEqual(len(a['reported_rows']),n)
   self.assertEqual(a['portfolio_as_of_date'],m.SAMPLES[key]['asof'])
   self.assertEqual(a['reported_rows'][1]['shares'],sum(r['shares'] for r in a['reported_rows'][2:4]))
  self.assertEqual(m.parse_text(m.HU,fixture(m.HU))['treasury_context_only_shares'],12405462)
  self.assertIsNone(m.parse_text(m.EN,fixture(m.EN))['treasury_context_only_shares'])
 def test_fail_closed(self):
  for key,a,b in [(m.HU,'14.269.102','14.269.103'),(m.EN,'14,268,600','14,268,601'),(m.HU,'12.405.462','12.405.463'),(m.EN,'31 December 2025','30 November 2025'),(m.HU,'5,11%-ot','5,10%-ot')]:
   with self.assertRaises(ValueError):m.parse_text(key,fixture(key).replace(a,b))
 def test_metadata(self):
  self.assertEqual(m.metadata(m.HU,meta(m.HU))['original_public_filing_date'],'2025-11-15')
  self.assertIsNone(m.metadata(m.EN,meta(m.EN,'Módosított','Előzmény: K127400/2026'))['original_public_filing_date'])
  with self.assertRaises(ValueError):m.metadata(m.EN,meta(m.EN,'Módosított'))
 def test_stage_and_replay(self):
  for key,n in [(m.HU,4),(m.EN,5)]:
   f=dict(**m.metadata(key,meta(key)),**m.parse_text(key,fixture(key)),raw_pdf_sha256=m.sha(key.encode()),raw_pdf_bytes=10,retrieved_at='2026-12-26T05:50:00Z')
   with tempfile.TemporaryDirectory() as td:
    root=Path(td);i=m.stage(f,root);self.assertEqual(i,m.stage(f,root));self.assertEqual(i['counts']['positions'],n);self.assertEqual(i['counts']['quarantined'],6)
    rows=[json.loads(x) for x in (root/i['bundle']/'positions.jsonl').read_text().splitlines()]
    self.assertTrue(all(x['trade_date'] is None and x['latest_position_specific_amendment_date'] is None and x['native_currency'] is None and x['ultimate_parent_id'] is None for x in rows))
if __name__=='__main__':unittest.main()
