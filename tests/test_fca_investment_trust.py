import copy,json,tempfile,unittest
from pathlib import Path
from stage_fca_investment_trust import *
def row(*cells):return '<tr>'+''.join('<td>'+str(c)+'</td>' for c in cells)+'</tr>'
def fixture():
    rows=[row('',"£'000",'%')]
    for lab,v,w in INDEX:
        rows.append(row(lab,v,w+'%' if lab.startswith('Total ') else w))
    return ('<html><p>RNS Number : 0344K</p><p>Schroder UK Mid Cap Fund plc</p><p>29 June 2026</p><h2>Investment Portfolio</h2><p>as at 31 March 2026</p><p>All investments are equities, listed on a recognised stock exchange.</p><table>'+''.join(rows)+'</table></html>').encode()
NOW='2026-12-24T11:02:00+00:00'
class StageTrust(unittest.TestCase):
    def test_complete_facts_replay(self):
        f=parse(fixture(),NOW);self.assertTrue(verify(f))
        with tempfile.TemporaryDirectory() as t:
            a=stage(f,Path(t));self.assertEqual(a,stage(f,Path(t)));self.assertEqual(a['counts'],dict(positions=55,quarantined=55,entities=1,securities=55,source_documents=1))
            pos=[json.loads(l) for l in (Path(t)/a['manifest_path']).parent.joinpath('positions.jsonl').read_text().splitlines()]
            self.assertTrue(all(x['shares'] is None and x['native_currency'] is None and x['reported_isin'] is None and x['trade_date'] is None for x in pos))
    def test_source_exact_name_value_date_and_scope_guards(self):
        for old,new in [(b'7261',b'7262'),(b'QinetiQ Group',b'Wrong Group'),(b'29 June 2026',b'28 June 2026'),(b'31 March 2026',b'31 March 2025'),(b'All investments are equities',b'Some investments are equities'),(b'54677',b'54676')]:
            with self.assertRaises(StageError):parse(fixture().replace(old,new),NOW)
    def test_lineage_and_replay_tamper(self):
        f=parse(fixture(),NOW)
        for k,v in [('original_public_filing_date','2026-06-29'),('portfolio_as_of_date','2026-06-29')]:
            bad=dict(f);bad[k]=v
            with self.assertRaises(StageError):verify(bad)
        with tempfile.TemporaryDirectory() as t:
            a=stage(f,Path(t));(Path(t)/a['manifest_path']).parent.joinpath('positions.jsonl').write_text('tamper')
            with self.assertRaises(StageError):stage(f,Path(t))
if __name__=='__main__':unittest.main()
