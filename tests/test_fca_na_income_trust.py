import json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_fca_na_income_trust as a
def fixture(pi):
    st,en=(0,20) if pi==15 else (20,50)
    s=[a.FUND,'Investment portfolio'+(' continued' if pi==16 else ''),'as at 31 July 2026',
       " "*49+"Valuation 2026 £'000    % of portfolio",
       f"{'Company':<42}{'Industry classification':<38}"]
    for (name,v,w),rank in a.sequence(st,en):
        s.append(f"{name:<42}{('PRIVATE_CLASSIFICATION_FIXTURE' if rank else ''):<38}{v:>10,}  {w}")
    return '\n'.join(s)
def facts():
    return a.parse_facts([a.page_facts(pi,fixture(pi)) for pi in (15,16)],'a'*64,100,'2026-12-24T09:00:00Z')
class Tests(unittest.TestCase):
    def test_full_scope_and_totals(self):
        f=facts();self.assertEqual(len(f['positions']),50);self.assertEqual(f['reported_investment_total_gbp_thousands'],540574)
        self.assertEqual(f['page_counts'],{'15':20,'16':30})
        self.assertTrue(a.verify(f));self.assertNotIn('PRIVATE_CLASSIFICATION_FIXTURE',json.dumps(f))
    def test_reject_date_unit_missing_or_wrong_name(self):
        for old,new in [('31 July 2026','31 July 2025'),("£'000",'USD'),('Chevron','Wrong Corp'),('27,065','27,066'),('Ten largest investments','Wrong subtotal'),('5.0','9.0')]:
            pages=[a.page_facts(15,fixture(15).replace(old,new,1)),a.page_facts(16,fixture(16))]
            with self.assertRaises(a.StageError):a.parse_facts(pages,'a'*64,100,'2026-12-24T09:00:00Z')
    def test_fifty_rows_nonadditive_totals_replay(self):
        f=facts()
        with tempfile.TemporaryDirectory() as d:
            o=Path(d);r=a.stage(f,o);self.assertEqual(r,a.stage(f,o));self.assertEqual(r['counts']['positions'],50);self.assertEqual(r['counts']['quarantined'],50)
            b=(o/r['manifest_path']).parent
            ps=[json.loads(x) for x in (b/'positions.jsonl').read_text().splitlines()]
            self.assertTrue(all(x[k] is None for x in ps for k in ('reported_isin','native_currency','shares','market_value','ultimate_parent_id','trade_date','original_public_filing_date','latest_position_specific_amendment_date')))
            self.assertFalse(list(o.rglob('*.pdf')))
            self.assertNotIn('PRIVATE_CLASSIFICATION_FIXTURE',(b/'source.json').read_text())
            (b/'positions.jsonl').write_text('tampered')
            with self.assertRaises(a.StageError):a.stage(f,o)
if __name__=='__main__':unittest.main()
