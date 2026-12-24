import unittest,sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from stage_tw_blf_npif_ranked_equity import *
class SplitHeader(unittest.TestCase):
    def sample(self,s):
        page,h,scope,title,g=s
        return HOLDERS[h]+"\n"+title+"\n115 年 6 月 30 日\n占全部股票\n十大個股\n投資比率(％)\n"+"\n".join(n+"    "+v for n,v in expected(g))+"\n註:不含 ETF、受益憑證\n"
    def test_exact_split_header_only_outsourced(self):
        outer=TABLES["npif"][-1]
        txt=self.sample(outer)
        self.assertEqual(parse_page(txt,outer),expected(outer[-1]))
        with self.assertRaises(StageError):parse_page(self.sample(TABLES["npif"][0]),TABLES["npif"][0])
        with self.assertRaises(StageError):parse_page(txt.replace("占全部股票","占全部債券"),outer)
        with self.assertRaises(StageError):parse_page(txt.replace("18.20","18.21"),outer)
if __name__=="__main__":unittest.main()
