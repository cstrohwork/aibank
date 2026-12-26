import json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_otp_q1_r44 as m
def fixture():
 a=['SUMMARY OF THE FIRST QUARTER 2026 RESULTS OWNERSHIP STRUCTURE, SHAREHOLDING AND VOTING PROPORTION Total registered capital 31 March 2026','TOTAL 100.00% 100.00% 280,000,010 100.00% 100.00% 280,000,010',m.HEAD]
 for name,(nat,typ,n,p,v) in zip(m.NAMES,m.EXPECTED):a.append(f'{name} {nat} {typ} {n:,} {p}% {v}%')
 a.append('As a result of transactions concluded on April 9, 2025. At the end of 1Q 2026, their combined voting right reached 5.15%.')
 return '\n'.join(a)
def meta(origin='Eredeti',related=''):
 return f'<p>{m.OTP} {m.ISSUER} {m.REG} en-GB negyedéves jelentés {m.ATT}</p><p>Dokumentum eredete: {origin} Publikálás dátuma: 2026.05.15. 0:10:00 {related}</p>'.encode()
class Test(unittest.TestCase):
 def test_factual_parse(self):
  f=m.parse_text(fixture());self.assertEqual(f['portfolio_as_of_date'],'2026-03-31')
  self.assertEqual(len(f['reported_rows']),5);self.assertEqual(f['reported_rows'][1]['shares'],sum(r['shares'] for r in f['reported_rows'][2:4]))
  self.assertIsNone(f['joint_employee_scheme_current_shares'])
 def test_fail_closed(self):
  for a,b in [('14,272,232','14,272,233'),('31 March 2026','30 June 2026'),('5.15%.','5.16%.'),('280,000,010','280,000,011')]:
   with self.assertRaises(ValueError):m.parse_text(fixture().replace(a,b))
 def test_metadata(self):
  a=m.metadata(meta());self.assertEqual(a['original_public_filing_date'],'2026-05-15')
  b=m.metadata(meta('Módosított','Előzmény: K200000/2026'));self.assertIsNone(b['original_public_filing_date']);self.assertEqual(b['related_source_record_id'],'K200000/2026')
  with self.assertRaises(ValueError):m.metadata(meta('Módosított'))
 def test_exact_stage(self):
  f=dict(**m.metadata(meta()),**m.parse_text(fixture()),raw_pdf_sha256=m.sha(b'fixture'),raw_pdf_bytes=7,retrieved_at='2026-12-26T05:00:00Z')
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);a=m.stage(f,root);self.assertEqual(a,m.stage(f,root));self.assertEqual(a['counts']['positions'],5);self.assertEqual(a['counts']['quarantined'],6)
   rows=[json.loads(x) for x in (root/a['bundle']/'positions.jsonl').read_text().splitlines()]
   self.assertTrue(all(r['portfolio_as_of_date']=='2026-03-31' and r['trade_date'] is None and r['latest_position_specific_amendment_date'] is None and r['native_currency'] is None and r['ultimate_parent_id'] is None for r in rows))
if __name__=='__main__':unittest.main()
