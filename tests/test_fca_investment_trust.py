import tempfile, unittest, json
from pathlib import Path
from stage_fca_investment_trust import *
def row(*cells):return '<tr>'+''.join('<td>'+str(c)+'</td>' for c in cells)+'</tr>'
def fixture():
    rows=[row("Investments","business","Cost £'000","Opening value","invested","Fair value","Closing value £'000","% of net assets")]
    for lab,c,v,w in INDEX:
        rows.append(row(lab,c,1,1,'-',1,v if v is not None else '-',w if w is not None else '-'))
    rows += [row("Total investments","",598559,819449,3709,"(191140)",632018,"97.7"),row("Cash and cash equivalents",28166,"4.4"),row("Other net liabilities","(13412)","(2.1)"),row("Total net assets",646772,"100.0")]
    return ('<html><p>RNS Number : 2639K</p><p>Chrysalis Investments Limited</p><p>30 June 2026</p><p>30 June 2026</p><h2>Portfolio Statement</h2><p>As at 31 March 2026</p><table>'+''.join(rows)+'</table></html>').encode()
NOW='2026-12-24T12:03:00+00:00'
class StageTrust(unittest.TestCase):
    def test_complete_facts_and_replay(self):
        f=parse(fixture(),NOW);self.assertTrue(verify(f));self.assertEqual(len(f['reported_no_closing_valuation_rows']),3)
        with tempfile.TemporaryDirectory() as t:
            a=stage(f,Path(t));self.assertEqual(a,stage(f,Path(t)));self.assertEqual(a['counts'],dict(positions=9,quarantined=9,entities=1,securities=9,source_documents=1))
            pos=[json.loads(l) for l in (Path(t)/a['manifest_path']).parent.joinpath('positions.jsonl').read_text().splitlines()]
            self.assertTrue(all(x[k] is None for x in pos for k in ['shares','native_currency','reported_isin','trade_date','pct_portfolio']))
    def test_source_guard(self):
        for old,new in [(b'374689',b'374690'),(b'St arling',b'Wrong'),(b'30 June 2026',b'29 June 2026'),(b'31 March 2026',b'31 March 2025'),(b'646772',b'646773'),(b'Featurespace Limited',b'Wrong'),(b'97.7',b'97.8')]:
            if old not in fixture():continue
            with self.assertRaises(StageError):parse(fixture().replace(old,new),NOW)
    def test_lineage_and_replay_tamper(self):
        f=parse(fixture(),NOW)
        for k,v in [('original_public_filing_date','2026-06-30'),('portfolio_as_of_date','2026-06-30')]:
            bad=dict(f);bad[k]=v
            with self.assertRaises(StageError):verify(bad)
        with tempfile.TemporaryDirectory() as t:
            a=stage(f,Path(t));(Path(t)/a['manifest_path']).parent.joinpath('positions.jsonl').write_text('tamper')
            with self.assertRaises(StageError):stage(f,Path(t))
if __name__=='__main__':unittest.main()
