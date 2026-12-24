import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_mbh_quarterly_r36 as a

TABLE=a.HEADING+'''
Név Részvény Tulajdoni Szavazati darabszám hányad (%) hányad (%)
Zenith Asset Management Zrt. 80 123 046 24,84% 24,86%
Corvinus BHG Vagyonkezelő Zrt. 48 397 682 15,01% 15,02%
CEE Horizon Capital Zrt. 36 706 059 11,38% 11,39%
CEE Paramount Equity Zrt. 34 440 495 10,68% 10,69%
Hungary Apex Investments Zrt. 19 994 628 6,20% 6,20%
Pinnacle Asset Group Zrt. 19 990 761 6,20% 6,20%
MBH BANK MUNKAVÁLLALÓI 16 126 481 5,00% 5,00% RÉSZTULAJDONOSI PROGRAM SZERVEZET
Társaság neve: MBH Bank Nyrt.'''
def meta(key):
    attachment,pub,origin,related=a.REPORTS[key]
    return (f'<p>{key} MBH Bank Nyrt. 10011922 hu-HU első félévi eredményről {related}</p>'
           f'<p>Publikálás dátuma: {pub.replace("-",".")}. 08:57:16</p><p>Dokumentum eredete: {origin}</p><a href="{attachment}">link</a>').encode()
class TestQuarter(unittest.TestCase):
    def test_real_grain_table(self):
        rows=a.parse_table(TABLE);self.assertEqual(len(rows),7)
        self.assertEqual(rows[0]['reported_shares'],80123046)
        self.assertEqual(rows[-1]['reported_voting_pct'],'5.00')
        self.assertEqual(sum(r['reported_shares'] for r in rows),255779152)
    def test_fail_closed(self):
        for t in [TABLE.replace('2026.06.30.','2026.03.31.'),TABLE.replace('darabszám','other'),TABLE.replace('Pinnacle Asset Group Zrt.','Not classified'),TABLE.replace('Társaság neve:','Extra 1 000 1,00% 1,00% Társaság neve:')]:
            with self.assertRaises(ValueError):a.parse_table(t)
    def test_metadata_guard(self):
        for key in a.REPORTS:
            a.metadata(key,meta(key))
            with self.assertRaises(ValueError):a.metadata(key,meta(key).replace(b'10011922',b'99999999'))
            with self.assertRaises(ValueError):a.metadata(key,meta(key).replace(a.REPORTS[key][3].encode(),b'unknown'))
    def test_distinct_document_vintages_and_replay(self):
        with tempfile.TemporaryDirectory() as td,patch.object(a,'pdf_page',return_value=TABLE):
            root=Path(td);r=[]
            for key in a.REPORTS:
                f=a.report(key,meta(key),b'%PDF-different-'+key.encode(),'2026-12-24T17:00:00+00:00')
                result=a.stage(f,root/'staged');r.append(result)
                rows=[json.loads(x) for x in (root/'staged'/result['bundle']/'positions.jsonl').read_text().splitlines()]
                self.assertEqual(len(rows),7)
                for row in rows:
                    self.assertEqual(row['portfolio_as_of_date'],'2026-06-30')
                    for k in ('trade_date','original_public_filing_date','latest_position_specific_amendment_date','native_currency','market_value','reported_isin','ultimate_parent_id'):self.assertIsNone(row[k])
                self.assertEqual(result['counts']['quarantined'],7)
            self.assertNotEqual(r[0]['bundle'],r[1]['bundle'])
            self.assertEqual(a.replay(root,{'staged':r}),{'staged':r})
    def test_excluded_prior_months(self):
        self.assertFalse(set(a.AUGUST)&a.PRIOR_MONTHS)
        with self.assertRaises(ValueError):a.get(a.ROOT+'/downloadkozzetetel?did=K598012/2026&id=949299')
if __name__=='__main__':unittest.main()
