import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_tw_blf_2023h2_r43 as s
class Tests(unittest.TestCase):
 def test_exact_scopes_and_disjoint(self):
    self.assertEqual(len(s.DOCS),2)
    self.assertEqual(sum(map(len,s.TABLES.values())),9)
    self.assertEqual([x[0] for x in s.TABLES['npif']],[1,2,7])
    self.assertEqual(len({x[1]+':'+x[2] for t in s.TABLES.values() for x in t}),9)
 def test_all_tables_date_basis_and_evidence_guard(self):
    for t in s.TABLES.values():
      for spec in t:
        page,holder,scope,title,guard=spec
        r=s.expected(guard); body='\n'.join(' '.join(v) for v in r)
        header=s.HOLDERS[holder]+' '+title+' 112年12月31日 占全部股票投資比率(%) 不含ETF 受益憑證 '
        if holder in ('old','new'):header+='資料時間 '+('112.12.30' if page==5 else '112.12.31')
        if holder=='old' and scope!='outsourced_domestic_equity':header+=' 特別股'
        if scope!='outsourced_domestic_equity':
          header+=' 十大債券 占全部債券'
          self.assertEqual(s.parse_page(header,spec,body),r)
          with self.assertRaises(s.StageError):s.parse_page(header,spec)
        else:self.assertEqual(s.parse_page(header+'\n'+body,spec),r)
        with self.assertRaises(s.StageError):s.parse_page(header.replace('112年12月31日','113年12月31日')+'\n'+body,spec,body)
 def test_date_conflict_guard(self):
    spec=s.TABLES['retirement'][4]
    r=s.expected(spec[-1])
    t=s.HOLDERS['new']+' 委外投資前十大持股 112年12月31日 占全部股票投資比率(%) 不含ETF 受益憑證 資料時間 112.12.31\n'+'\n'.join(' '.join(v) for v in r)
    with self.assertRaises(s.StageError):s.parse_page(t,spec)
if __name__=='__main__':unittest.main()
