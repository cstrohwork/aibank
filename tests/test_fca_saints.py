import sys,json,tempfile,unittest
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_fca_saints as a
def fixture():
    def row(c):return '<tr>'+''.join('<td>'+str(x)+'</td>' for x in c)+'</tr>'
    h=['Name','Business','2025 Value £’000','2025 % of total assets']
    rows=[h]
    for g,label in [('global_equities','Global equities'),('infrastructure_equities','Infrastructure equities'),('bonds','Bonds')]:
        vals=list(a.ANCHORS[g])
        if g=='global_equities':
            left=a.SCOPE_TOTALS[g][0]-sum(x[1] for x in vals)
            for k in range(30):
                v=left//30+(left%30 if k==29 else 0)
                vals.append(('Fixture '+str(k),v,str((Decimal(v)*100/a.ASSETS).quantize(Decimal('.1'),rounding=ROUND_HALF_UP))))
        if g=='bonds':rows.append(['Direct Property','see separate table',90350,'9.3']);rows.append(['Issue','Currency','2025 Value £’000','2025 % of total assets'])
        rows.append([label,'','',''])
        for i,(n,v,w) in enumerate(vals): rows.append([n,'Sterling denominated' if g=='bonds' else 'business not retained',v,w])
        rows.append(['Total '+label,'',*a.SCOPE_TOTALS[g]])
    rows.extend([['Total Investments','',970218,'99.7'],['Net Liquid Assets','',3164,'0.3'],['Total Assets (before deduction of borrowings)','',973382,'100.0']])
    return ('<html><body><p>RNS Number : 5756T</p><p>Scottish American Investment Co PLC</p><p>19 February 2026</p><p>'+a.LEI+'</p><h2>List of investments</h2><p>As at 31 December 2025</p><table>'+''.join(row(r) for r in rows)+'</table><table>'+row(['Investments - securities','','879868','','948345',''])+'</table></body></html>').encode()
class TestSaints(unittest.TestCase):
 def test_parse_and_scope(self):
    f=a.parse(fixture(),'2026-12-24T15:55:00+00:00')
    self.assertTrue(a.verify(f));self.assertNotIn('business not retained',json.dumps(f))
    self.assertEqual(sum(r['reported_value_gbp_thousands'] for r in f['positions']),879868)
    self.assertEqual(sum(r['reported_security_scope']=='bonds' for r in f['positions']),8)
 def test_replay_and_dates(self):
    f=a.parse(fixture(),'2026-12-24T15:55:00+00:00')
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);e=a.stage(f,root);self.assertEqual(e,a.stage(f,root))
        p=[json.loads(x) for x in ((root/e['manifest_path']).parent/'positions.jsonl').read_text().splitlines()]
        self.assertTrue(all(x['shares'] is None and x['trade_date'] is None and x['pct_portfolio'] is None for x in p))
        self.assertTrue(all(x['native_currency'] is None for x in p if x['reported_security_scope']!='bonds'))
        self.assertTrue(all(x['native_currency']=='GBP' for x in p if x['reported_security_scope']=='bonds'))
 def test_reject_wrong_total_or_date_or_scope(self):
    for raw in [fixture().replace(b'879868',b'879867'),fixture().replace(b'19 February 2026',b'20 February 2026'),fixture().replace(b'37471',b'37472')]:
        with self.assertRaises(a.StageError):a.parse(raw,'2026-12-24T15:55:00+00:00')
if __name__=='__main__':unittest.main()
