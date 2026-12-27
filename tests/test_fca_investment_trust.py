import tempfile, unittest, json
from pathlib import Path
from stage_fca_investment_trust import *
def row(*cells):return '<tr>'+''.join('<td>'+str(c if c is not None else '')+'</td>' for c in cells)+'</tr>'
def fixture():
    rows=[row("Company","Stock Exchange Identifier","% of net assets","Cost £'000","Equity Exposure £'000","% of investee company","NFV / Market capitalisation","EV/EBIT")]
    for name,code,wt,cost,exp,ip,nfv,ev in INDEX:
        rows.append(row(name,code,wt+'%',cost,exp,ip+'%' if ip else '',nfv+'%' if nfv else '',ev))
    for name,wt,v in FOOTER:
        wt='('+wt[1:]+'%)' if wt.startswith('-') else wt+'%'
        v='('+str(-v)+')' if v<0 else str(v)
        rows.append(row(name,'',wt,'',v,'','',''))
    return ('<html><p>RNS Number : 0943V</p><p>AVI Japan Opportunity Trust PLC</p><p>17 September 2026</p><p>LEI: '+LEI+'</p><h2>INVESTMENT PORTFOLIO</h2><p>As at 30 June 2026</p><table>'+''.join(rows)+'</table></html>').encode()
NOW='2026-12-24T12:57:00+00:00'
class StageTrust(unittest.TestCase):
    def test_complete_facts_and_replay(self):
        f=parse(fixture(),NOW);self.assertTrue(verify(f));self.assertEqual(len(f['positions']),27)
        self.assertEqual(sum(r['reported_equity_exposure_gbp_thousands'] for r in f['positions']),399783)
        self.assertEqual(sum(r['reported_cost_gbp_thousands'] for r in f['positions']),389097)
        with tempfile.TemporaryDirectory() as t:
            a=stage(f,Path(t));self.assertEqual(a,stage(f,Path(t)));self.assertEqual(a['counts'],dict(positions=27,quarantined=27,entities=1,securities=27,source_documents=1))
            pos=[json.loads(l) for l in (Path(t)/a['manifest_path']).parent.joinpath('positions.jsonl').read_text().splitlines()]
            self.assertEqual(sum(x['reported_ticker'] is not None for x in pos),23)
            self.assertTrue(all(x[k] is None for x in pos for k in ['shares','native_currency','reported_isin','trade_date','pct_portfolio','market_value','ownership_pct','ownership_denominator_shares']))
            self.assertEqual(pos[0]['reported_pct_investee_company'],'25.3')
    def test_source_guard(self):
        for old,new in [(b'40077',b'40078'),(b'17 September 2026',b'16 September 2026'),(b'30 June 2026',b'30 June 2025'),(b'378631',b'378632'),(b'Asoview',b'Asoviev'),(b'25.3%',b'25.2%'),(b'TSE: 3989',b'TSE: 3988'),(b'100.1%',b'100.2%')]:
            with self.assertRaises(StageError):parse(fixture().replace(old,new),NOW)
    def test_lineage_and_replay_tamper(self):
        f=parse(fixture(),NOW)
        for k,v in [('original_public_filing_date','2026-09-17'),('portfolio_as_of_date','2026-09-17')]:
            bad=dict(f);bad[k]=v
            with self.assertRaises(StageError):verify(bad)
        with tempfile.TemporaryDirectory() as t:
            a=stage(f,Path(t));(Path(t)/a['manifest_path']).parent.joinpath('positions.jsonl').write_text('tamper')
            with self.assertRaises(StageError):stage(f,Path(t))
if __name__=='__main__':unittest.main()
