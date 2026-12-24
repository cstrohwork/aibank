import sys,json,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_fca_bguk as a
def fixture():
    def row(c):return '<tr>'+''.join('<td>'+str(x)+'</td>' for x in c)+'</tr>'
    rows=[['Name','Business','Fair value £’000','% of total assets']]
    for g,rs in a.INDEX.items():
        rows.append([g,'','',''])
        for n,v,w in rs:rows.append([n+' U' if n==a.PRIVATE else n,'business not retained',v,w])
        rows.append(['','',*a.SECTOR_TOTALS[g]])
    rows.extend([['Total Equities','',266763,'98.8'],['Net Liquid Assets','',3172,'1.2'],['Total Assets','',269935,'100.0']])
    return ('<html><body><p>RNS Number : 8534J</p><p>Baillie Gifford UK Growth Trust PLC</p><p>26 June 2026</p><p>'+a.LEI+'</p><h2>List of investments</h2><p>As at 30 April 2026</p><table>'+''.join(row(r) for r in rows)+'</table><p>U Denotes unlisted (private company) investment.</p><table>'+row(['Investments held at fair value through profit or loss','','266763','','282957'])+'</table></body></html>').encode()
class TestBGUK(unittest.TestCase):
 def test_entire_schedule(self):
    f=a.parse(fixture(),'2026-12-24T17:01:00+00:00');self.assertTrue(a.verify(f))
    self.assertEqual(len(f['positions']),36)
    self.assertNotIn('business not retained',json.dumps(f))
    self.assertEqual(sum(r['reported_value_gbp_thousands'] for r in f['positions']),266763)
 def test_exact_replay_and_class(self):
    f=a.parse(fixture(),'2026-12-24T17:01:00+00:00')
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);e=a.stage(f,root);self.assertEqual(e,a.stage(f,root))
        pp=[json.loads(x) for x in ((root/e['manifest_path']).parent/'positions.jsonl').read_text().splitlines()]
        self.assertEqual(len(pp),36);self.assertEqual([p['reported_share_class'] for p in pp if p['reported_share_class']],['Series B Pref.'])
        self.assertTrue(all(p['shares'] is None and p['native_currency'] is None and p['trade_date'] is None and p['ownership_pct'] is None for p in pp))
 def test_reject_changed_tuple_marker_and_date(self):
    for x,y in [(b'266763',b'266762'),(b'26 June 2026',b'25 June 2026'),(b'Pref. U',b'Pref.'),(b'19397',b'19396')]:
        with self.assertRaises(a.StageError):a.parse(fixture().replace(x,y,1),'2026-12-24T17:01:00+00:00')
if __name__=='__main__':unittest.main()
