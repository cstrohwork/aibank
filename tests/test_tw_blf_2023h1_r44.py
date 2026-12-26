import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_tw_blf_2023h1_r44 as s
class Tests(unittest.TestCase):
 def test_exact_scopes_and_disjoint(self):
    self.assertEqual(len(s.DOCS),1)
    self.assertEqual(len(s.TABLES['retirement']),6)
    self.assertEqual([x[0] for x in s.TABLES['retirement']],list(range(1,7)))
    self.assertEqual(len({x[1]+':'+x[2] for x in s.TABLES['retirement']}),6)
 def test_all_tables_date_basis_and_evidence_guard(self):
    for spec in s.TABLES['retirement']:
        page,holder,scope,title,guard=spec
        r=s.expected(guard); body='\n'.join(' '.join(v) for v in r)
        header=s.HOLDERS[holder]+' '+title+' 112年6月30日 占全部股票投資比率(%) 不含ETF 受益憑證 資料時間 112.6.30'
        if holder=='old' and scope!='outsourced_domestic_equity':header+=' 特別股'
        if scope!='outsourced_domestic_equity':
          header+=' 十大債券 占全部債券'
          self.assertEqual(s.parse_page(header,spec,body),r)
          with self.assertRaises(s.StageError):s.parse_page(header,spec)
        else:self.assertEqual(s.parse_page(header+'\n'+body,spec),r)
        with self.assertRaises(s.StageError):s.parse_page(header.replace('112年6月30日','113年6月30日')+'\n'+body,spec,body)
        with self.assertRaises(s.StageError):s.parse_page(header.replace('112.6.30','112.6.29')+'\n'+body,spec,body)
 def test_split_dual_weight_header(self):
    spec=s.TABLES['retirement'][1]
    rows=s.expected(spec[-1])
    body='\n'.join(' '.join(v) for v in rows)
    # Exact source's interleaved column headings, with the percentage suffix
    # on the following PDF line. Geometry/left-column evidence remains required.
    header="舊制勞工退休基金 前十大持股及債券 112年6月30日 (資料時間112.6.30)\n占全部債券 占全部股票 十大個股 十大債券 投資比率\n投資比率(%)\n(%)\n備註:不含 ETF 、特別股及受益憑證"
    self.assertEqual(s.parse_page(header,spec,body),rows)
    with self.assertRaises(s.StageError):s.parse_page(header.replace('投資比率(%)','其他值(%)'),spec,body)
    with self.assertRaises(s.StageError):s.parse_page(header,spec)
 def test_bad_weight_guard(self):
    spec=s.TABLES['retirement'][4]
    r=s.expected(spec[-1])
    t=s.HOLDERS['new']+' 委外投資前十大持股 112年6月30日 占全部股票投資比率(%) 不含ETF 受益憑證 資料時間 112.6.30\n'+'\n'.join(' '.join(v) for v in r)
    with self.assertRaises(s.StageError):s.parse_page(t.replace('18.53','18.54'),spec)
if __name__=='__main__':unittest.main()
