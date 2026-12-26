import json,tempfile,unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_otp_lineage as m
def fixture():
 lines=['2026. első félév TULAJDONOSI STRUKTÚRA Teljes alaptőke június 30',
  'ÖSSZESEN 100,00% 100,00% 280.000.010 100,00% 100,00% 280.000.010',m.HEAD]
 for n,(a,b,c,d,e) in zip(m.NAMES,m.EXPECTED):
  lines.append(f'{n} {a} {b} {c:,} {d}% {e}% -'.replace(',','_').replace('.',',').replace('_','.'))
  # format the name independently because punctuation must be retained
  lines[-1]=n+' '+a+' '+b+' '+format(c,',').replace(',','.')+' '+d.replace('.',',')+'% '+e.replace('.',',')+'% -'
 lines.append('2025. április 9-én 13.568.641 2026 2Q végére a szavazati befolyás 5,17%-ot.')
 return '\n'.join(lines)
class Tests(unittest.TestCase):
 def test_exact(self):
  row=m.parse_text(fixture())
  self.assertEqual(len(row['reported_rows']),5)
  self.assertEqual(row['reported_rows'][1]['shares'],sum(x['shares'] for x in row['reported_rows'][2:4]))
  self.assertIsNone(row['joint_employee_scheme_current_shares'])
 def test_fail_closed(self):
  for a,b in [('280.000.010','280.000.011'),('14.140.000','14.140.001'),('június 30','június 29'),('5,17%-ot','5,18%-ot')]:
   with self.assertRaises(ValueError):m.parse_text(fixture().replace(a,b))
 def test_stage_lineage(self):
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);items=[]
   for key,(attachment,origin,rel,display) in m.SAMPLES.items():
    label='Módosító dokumentum' if key==m.ORIG else 'Előzmény'
    html=f'<p>{key} OTP Bank Nyrt. 10537914 hu-HU {attachment} OTP_20262Q_h_final.pdf</p><p>Dokumentum eredete: {origin} Publikálás dátuma: {display} {label}: {rel}</p>'
    f=dict(**m.metadata(key,html.encode()),**m.parse_text(fixture()),raw_pdf_sha256=m.sha(key.encode()),raw_pdf_bytes=99,retrieved_at='2026-12-26T03:00:00Z')
    a=m.stage(f,root);self.assertEqual(a,m.stage(f,root));self.assertEqual(a['counts']['positions'],5)
    p=[json.loads(s) for s in (root/a['bundle']/'positions.jsonl').read_text().splitlines()]
    self.assertTrue(all(x['trade_date'] is None and x['latest_position_specific_amendment_date'] is None and x['native_currency'] is None for x in p))
    items.append(p)
   self.assertEqual([x['source_position_group_id'] for x in items[0]],[x['source_position_group_id'] for x in items[1]])
   self.assertNotEqual(items[0][0]['position_id'],items[1][0]['position_id'])
if __name__=='__main__':unittest.main()
