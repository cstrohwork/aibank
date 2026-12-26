import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_tw_blf_2023h2_r42 as s
class Tests(unittest.TestCase):
    def test_outsource_table(self):
        spec=s.TABLES['insurance'][2];r=s.expected(spec[-1]);t='勞工保險基金 委外投資之前十大持股 112年12月31日 占全部股票投資比率(%) 不含ETF 受益憑證\n'+'\n'.join(' '.join(v) for v in r)
        self.assertEqual(s.parse_page(t,spec),r)
        with self.assertRaises(s.StageError):s.parse_page(t.replace('112年12月31日','113年12月31日'),spec)
        with self.assertRaises(s.StageError):s.parse_page(t.replace('11.60','11.61'),spec)
    def test_combined_scope_requires_left_column(self):
        spec=s.TABLES['insurance'][0];r=s.expected(spec[-1]);t='勞工保險基金 前十大持股及債券 112年12月31日 占全部股票投資比率(%) 十大債券 占全部債券 不含ETF 受益憑證'
        with self.assertRaises(s.StageError):s.parse_page(t,spec)
        self.assertEqual(s.parse_page(t,spec,'\n'.join(' '.join(v) for v in r)),r)
if __name__=='__main__':unittest.main()
