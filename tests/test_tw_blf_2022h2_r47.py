import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_tw_blf_2022h2_r47 as s
class Tests(unittest.TestCase):
 def test_exact_source_scope(self):
    self.assertEqual(set(s.DOCS),{'retirement'})
    self.assertEqual([x[0] for x in s.TABLES['retirement']],[1,2,3,4,5,6])
    self.assertEqual(len({x[2] for x in s.TABLES['retirement']}),3)
    self.assertEqual(s.DOCS['retirement']['record'],'zmfatzaj:2022-H2')
 def test_all_tables_date_basis_and_evidence_guard(self):
    for spec in s.TABLES['retirement']:
        page,holder,scope,title,guard=spec
        r=s.expected(guard); body='\n'.join(' '.join(v) for v in r)
        header=s.HOLDERS[holder]+' '+title+' 111年12月31日 資料時間111.12.31 占全部股票投資比率(%) 不含ETF 受益憑證 特別股'
        if scope!='outsourced_domestic_equity':
          header+=' 十大債券 占全部債券'
          self.assertEqual(s.parse_page(header,spec,body),r)
          with self.assertRaises(s.StageError):s.parse_page(header,spec)
        else:self.assertEqual(s.parse_page(header+'\n'+body,spec),r)
        with self.assertRaises(s.StageError):s.parse_page(header.replace('111年12月31日','112年12月31日')+'\n'+body,spec,body)
 def test_bad_weight_guard(self):
    spec=s.TABLES['retirement'][4]
    r=s.expected(spec[-1])
    t=s.HOLDERS['new']+' 委外投資十大持股 111年12月31日 資料時間111.12.31 占全部股票投資比率(%) 不含ETF 受益憑證\n'+'\n'.join(' '.join(v) for v in r)
    with self.assertRaises(s.StageError):s.parse_page(t.replace('20.74','20.75'),spec)
if __name__=='__main__':unittest.main()
