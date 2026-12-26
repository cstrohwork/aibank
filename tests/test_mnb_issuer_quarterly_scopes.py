import unittest,sys,tempfile,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_issuer_quarterly_scopes as m
def otp():
 a=['2026. első kilenc hónap TULAJDONOSI STRUKTÚRA szeptember 30 Teljes alaptőke','ÖSSZESEN 100,00% 100,00% 280.000.010 100,00% 100,00% 280.000.010',m.HEAD]
 for n,(x,y,s,o,v) in zip(m.NAMES,m.OTP_EXPECTED):a.append(n+' '+x+' '+y+' '+format(s,',').replace(',','.')+' '+o.replace('.',',')+'% '+v.replace('.',',')+'% -')
 a.append('2025. április 9-én 2026 3Q végére a szavazati befolyás 5,18%-ot.');return '\n'.join(a)
def spp():
 a=['2026. első negyedévi eredményről','Tulajdonosok és tulajdonosi jogok']
 for ix,label in enumerate(m.SPP_LABELS):
  a.append(label)
  for j,n in enumerate(m.SPP_NAMES):
   a.append(' '.join([n,'Külföldi' if j==1 else 'Belföldi','Társaság' if j==0 else 'Intézményi',format(m.SPP_AMOUNTS[ix][j],',').replace(',',' '),m.SPP_PCTS[ix][j].replace('.',',')+'%',m.SPP_VOTES[ix][j].replace('.',',')+'%']))
  a.append('PENTA CEE Holding Zrt. és az Adventum PENTA Co-Investment SCSp együtt szavaz '+('38,12%','41,94%','62,68%')[ix])
 a+=['Igazgatóság:','A Társaság alaptőkéje 2026.03.31-én 22 797 618 db egyenként 0,1 EUR névértékű „A” sorozatú dematerializált törzsrészvényből, és 1 500 000 db egyenként 0,1 EUR névértékű dematerializált „B” sorozatú szavazatelsőbbségi részvényből állt. tízszeres szavazati jogot']
 return '\n'.join(a)
class Tests(unittest.TestCase):
 def test_otp_exact(self):
  p=m.otp_text(otp());self.assertEqual(len(p['reported_rows']),5);self.assertEqual(p['reported_rows'][1]['shares'],sum(x['shares'] for x in p['reported_rows'][2:4]))
  self.assertEqual(p['portfolio_as_of_date'],'2026-09-30')
 def test_spp_scope(self):
  p=m.spp_text(spp());self.assertEqual(len(p['reported_rows']),15);self.assertEqual(p['reported_gross_capital_shares'],24297618);self.assertEqual(p['reported_class_A_shares']+p['reported_class_B_shares'],p['reported_gross_capital_shares'])
  self.assertEqual(len(set(x['reported_holder_name'] for x in p['reported_rows'])),5)
 def test_fail_closed(self):
  for fixture,parser,old,new in [(otp,m.otp_text,'14.277.174','14.277.175'),(otp,m.otp_text,'5,18%-ot','5,17%-ot'),(spp,m.spp_text,'22 797 618','22 797 619'),(spp,m.spp_text,'56,46%','56,47%'),(spp,m.spp_text,'41,94%','41,93%')]:
   with self.assertRaises(ValueError):parser(fixture().replace(old,new))
 def test_stage(self):
  for key,fixture,n,q in [(m.OTP,otp,5,6),(m.SPP,spp,15,18)]:
   x=m.SAMPLES[key];h=f"<p>{key} {x['issuer']} {x['registry']} hu-HU negyedéves jelentés {x['attachment']} {x['file']}</p><p>Dokumentum eredete: Eredeti Publikálás dátuma: {x['display']}</p>"
   f=dict(**m.metadata(key,h.encode()),**m.parse(key,fixture()),raw_pdf_sha256=m.sha(key.encode()),raw_pdf_bytes=100,retrieved_at='2026-12-26T03:53:00Z')
   with tempfile.TemporaryDirectory() as td:
    root=Path(td);i=m.stage(f,root);self.assertEqual(i,m.stage(f,root));self.assertEqual(i['counts']['positions'],n);self.assertEqual(i['counts']['quarantined'],q)
    rows=[json.loads(z) for z in (root/i['bundle']/'positions.jsonl').read_text().splitlines()]
    self.assertEqual(len({r['source_position_group_id'] for r in rows}),5)
    self.assertTrue(all(r['trade_date'] is None and r['latest_position_specific_amendment_date'] is None and r['native_currency'] is None and r['ultimate_parent_id'] is None for r in rows))
if __name__=='__main__':unittest.main()
