import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_mbh_quarterly_r36 as a
import recover_mnb_mbh_r36 as r
class TestRecovery(unittest.TestCase):
    def test_single_digit_hour(self):
        raw=b'<p>K431438/2026 MBH Bank Nyrt. 10011922 hu-HU els\xc5\x91 f\xc3\xa9l\xc3\xa9vi eredm\xc3\xa9nyr\xc5\x91l K476067/2026</p><p>Publik\xc3\xa1l\xc3\xa1s d\xc3\xa1tuma: 2026.08.27. 8:57:16</p><p>Dokumentum eredete: Eredeti</p><a href="934547">link</a>'
        self.assertEqual(a.metadata(r.ORIG,raw),'2026.08.27. 8:57:16')
    def test_visual_is_not_raw_parser_recovery(self):
        f=r.visual_payload(r.MOD,'a'*64,5,'b'*64,6,'2026.09.23. 15:07:27','2026-12-24T17:02:41+00:00','independent_official_pdf_visual_factual_cells_only_raw_text_parser_failed')
        self.assertEqual(len(f['reported_rows']),7);self.assertIsNone(f['latest_position_specific_amendment_date'])
        self.assertIn('raw_text_parser_failed',f['source_cell_verification'])
if __name__=='__main__':unittest.main()
