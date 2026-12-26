import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import recover_mnb_mbh_summary_r41 as r
class ExactRecovery(unittest.TestCase):
    def fixture(self):
        # Synthetic positioning, exact independently checked factual witnesses.
        rows=['Részvényes neve     Törzsrészvény (db) Tulajdoni arány  Szavazati jog (%)']
        for i,(n,p,v) in enumerate(r.prev.WITNESS):
            label=r.prev.NAMES[i]
            nums=f'{n:,}'.replace(',',' ')+' '+p.replace('.',',')+' '+v.replace('.',',')
            if i==6: rows+=['MBH Bank Munkavállalói '+nums,'Résztulajdonosi Program Szervezet']
            else:rows.append(label+' '+nums)
        ind=[a+' '+p.replace('.',',')+' % '+h for a,p,h in r.prev.RELATIONS]
        return '\f'.join(['Cover page','Some other unrelated issuer details','A Kibocsátó neve: MBH Bank Nyrt. LEI '+r.prev.LEI+' A Kibocsátó főrészvényesei:', 'Közvetlen részvényesek 2026. szeptember 30 -án:\n'+'\n'.join(rows)+'\nKözvetett befolyással rendelkező személyek 2026. szeptember 30-án:\n'+'\n'.join(ind)+'\nA Kibocsátó tudomása szerint'])
    def test_content_not_fixed_page(self):
        x=r.parse_summary_text(self.fixture())
        self.assertEqual(len(x['reported_rows']),7)
        self.assertEqual(len(x['indirect_entity_relationships']),3)
        self.assertEqual(x['reported_rows'][0]['reported_shares'],80123046)
    def test_ambiguous_heading(self):
        with self.assertRaises(ValueError):r.parse_summary_text(self.fixture()*2)
    def test_wrong_issuer_or_date(self):
        for a,b in [(r.prev.LEI,'other'),('30 -án','29 -án')]:
            with self.assertRaises(ValueError):r.parse_summary_text(self.fixture().replace(a,b))
    def test_row_change(self):
        for a,b in [('24,84','24,85'),('6,20 % Pinnacle','6,21 % Pinnacle'),('Szervezet','Zrt.')]:
            with self.assertRaises(ValueError):r.parse_summary_text(self.fixture().replace(a,b))
    def test_spurious_row(self):
        with self.assertRaises(ValueError):r.parse_summary_text(self.fixture().replace('Közvetett befolyással','Extra Holder 12 000 000 3,00 3,00\nKözvetett befolyással'))
    def test_hash_gate(self):
        with self.assertRaises(ValueError):r.guard_pdf(b'%PDF-not allowed')
if __name__=='__main__':unittest.main()
