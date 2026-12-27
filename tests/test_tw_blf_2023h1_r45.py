import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_tw_blf_2023h1_r45 as s
class Tests(unittest.TestCase):
 def test_exact_scopes_and_disjoint(self):
    self.assertEqual(len(s.DOCS),2)
    self.assertEqual(set(s.DOCS),{'insurance','npif'})
    self.assertEqual([x[0] for x in s.TABLES['insurance']],[1,2,3])
    self.assertEqual([x[0] for x in s.TABLES['npif']],[1,2,7])
    self.assertEqual(len({x[1]+':'+x[2] for t in s.TABLES.values() for x in t}),6)
    self.assertEqual(len({d["record"] for d in s.DOCS.values()}),2)
 def test_all_tables_date_basis_and_evidence_guard(self):
    for specs in s.TABLES.values():
      for spec in specs:
        page,holder,scope,title,guard=spec
        r=s.expected(guard); body='\n'.join(' '.join(v) for v in r)
        header=s.HOLDERS[holder]+' '+title+' 112年6月30日 占全部股票投資比率(%) 不含ETF 受益憑證'
        if scope!='outsourced_domestic_equity':
          header+=' 十大債券 占全部債券'
          self.assertEqual(s.parse_page(header,spec,body),r)
          with self.assertRaises(s.StageError):s.parse_page(header,spec)
        else:self.assertEqual(s.parse_page(header+'\n'+body,spec),r)
        with self.assertRaises(s.StageError):s.parse_page(header.replace('112年6月30日','113年6月30日')+'\n'+body,spec,body)
 def test_split_dual_weight_header(self):
    spec=s.TABLES['npif'][0]
    rows=s.expected(spec[-1])
    body='\n'.join(' '.join(v) for v in rows)
    header="國民年金保險基金 前十大持股及債券 112年6月30日\n占全部債券 占全部股票 十大個股 十大債券 投資比率\n投資比率(%)\n(%)\n備註:不含 ETF 、受益憑證"
    self.assertEqual(s.parse_page(header,spec,body),rows)
    with self.assertRaises(s.StageError):s.parse_page(header.replace('投資比率(%)','其他值(%)'),spec,body)
    with self.assertRaises(s.StageError):s.parse_page(header,spec)
 def test_bad_weight_guard(self):
    spec=s.TABLES['npif'][2]
    r=s.expected(spec[-1])
    t=s.HOLDERS['npif']+' 國內委外投資之前十大持股 112年6月30日 占全部股票投資比率(%) 不含ETF 受益憑證\n'+'\n'.join(' '.join(v) for v in r)
    with self.assertRaises(s.StageError):s.parse_page(t.replace('11.38','11.39'),spec)
if __name__=='__main__':unittest.main()
