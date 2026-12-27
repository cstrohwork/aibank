import sys,json,tempfile,unittest,html
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_fca_saints_h1_r39 as a
def fixture():
    def row(c):return '<tr>'+''.join('<td>'+html.escape(str(x))+'</td>' for x in c)+'</tr>'
    h=['Name','Business','30 June 2026 Value £’000','30 June 2026 % of total assets']
    rows=[h]
    for g,label in [('global_equities','Global equities'),('infrastructure_equities','Infrastructure equities'),('bonds','Bonds')]:
        if g=='bonds':
            rows.append(['Direct Property','see separate table',a.PROPERTY,'9.6'])
            rows.append(['Issue','Currency','30 June 2026 Value £’000','30 June 2026 % of total assets'])
        rows.append([label,'','',''])
        for n,v,w in a.ANCHORS[g]: rows.append([n,a.BOND_DENOMS[n] if g=='bonds' else 'business not retained',v,w])
        rows.append(['Total '+label,'',*a.SCOPE_TOTALS[g]])
    rows.extend([['Total Investments','',a.INVESTMENTS,'99.7'],['Net Liquid Assets','',a.LIQUID,'0.3'],['Total Assets (before deduction of borrowings)','',a.ASSETS,'100.0']])
    return ('<html><body><p>RNS Number : 4485O</p><p>Scottish American Investment Co PLC</p><p>30 July 2026</p><p>'+a.LEI+'</p><p>approved by the Board on 29 July 2026</p><h2>List of investments</h2><p>as at 30 June 2026 (unaudited)</p><table>'+''.join(row(r) for r in rows)+'</table><table>'+row(['Investments - securities','','832243','','879868',''])+'</table></body></html>').encode()
class TestSaintsH1(unittest.TestCase):
 def test_parse_and_scope(self):
    f=a.parse(fixture(),'2026-12-26T00:10:00+00:00')
    self.assertTrue(a.verify(f));self.assertNotIn('business not retained',json.dumps(f))
    self.assertEqual(sum(r['reported_value_gbp_thousands'] for r in f['positions']),832243)
    self.assertEqual(len(f['positions']),69)
    self.assertEqual([sum(r['reported_security_scope']==g for r in f['positions']) for g in a.SCOPE_TOTALS],[54,5,10])
 def test_replay_and_dates(self):
    f=a.parse(fixture(),'2026-12-26T00:10:00+00:00')
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);e=a.stage(f,root);self.assertEqual(e,a.stage(f,root))
        p=[json.loads(x) for x in ((root/e['manifest_path']).parent/'positions.jsonl').read_text().splitlines()]
        self.assertTrue(all(x['shares'] is None and x['trade_date'] is None and x['pct_portfolio'] is None and x['original_public_filing_date'] is None and x['latest_position_specific_amendment_date'] is None for x in p))
        self.assertTrue(all(x['portfolio_as_of_date']==a.ASOF and x['source_document_publication_date']==a.PUB and x['source_report_board_approval_date']==a.APPROVED for x in p))
        self.assertTrue(all(x['native_currency'] is None for x in p if x['reported_security_scope']!='bonds'))
        self.assertEqual({x['native_currency'] for x in p if x['reported_security_scope']=='bonds'},{'GBP','BRL','MXN','EUR'})
 def test_reject_wrong_total_or_date_or_scope(self):
    for raw in [fixture().replace(b'832243',b'832242'),fixture().replace(b'30 July 2026',b'31 July 2026'),fixture().replace(b'43376',b'43377'),fixture().replace(b'29 July 2026',b'30 July 2026'), fixture().replace(b'Mexican peso denominated',b'Sterling denominated')]:
        with self.assertRaises(a.StageError):a.parse(raw,'2026-12-26T00:10:00+00:00')
if __name__=='__main__':unittest.main()
