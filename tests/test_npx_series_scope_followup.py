"""Complete roster selection, bounded raw budget, prior cohorts and notices."""
import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from npx_series_scope_followup import select
def fixture(cik,ballots,sizes,assets=None):
    rows=[];state={};assets=assets or ['hash']*len(sizes)
    for i,(b,n,h) in enumerate(zip(ballots,sizes,assets)):
        a=f'{cik}-{i}';rows.append({'accession':a,'form':'N-PX','report_period':'2026-06-30','parse_state':'parsed' if b else 'notice','source_error':None,'filer_has_amendment':False,'filer_has_unresolved':False,'same_period_filing_count':len(sizes),'annual_proposals':0,'disposition':'same_cycle_multiple_reports' if b else 'notice_no_ballot','as_filed_proposals':b})
        state[a]={'cik':cik[4:],'status':'archived','raw_bytes':n,'release_asset_sha256':h}
    return rows,state
class FollowupTest(unittest.TestCase):
    def test_atomic_budget_and_prior(self):
        a,sa=fixture('cik:0000000001',[10,0],[5,5]);b,sb=fixture('cik:0000000002',[20,0],[6,6]);c,sc=fixture('cik:0000000003',[0,0],[1,1])
        by={'cik:0000000001':a,'cik:0000000002':b,'cik:0000000003':c};state=sa|sb|sc
        selected,deferred,used=select(by,state,{},'hash',set(),14)
        self.assertEqual(([k for k,_ in selected],used),(['cik:0000000002'],12))
        self.assertEqual({d['reason'] for d in deferred},{'whole_roster_exceeds_remaining_budget','zero_ballot_roster'})
        selected,_,used=select(by,state,{},'hash',{'cik:0000000002'},14)
        self.assertEqual(([k for k,_ in selected],used),(['cik:0000000001'],10))
    def test_no_partial_asset_or_new_roster(self):
        a,sa=fixture('cik:0000000001',[10,0],[5,5],['hash','other']);by={'cik:0000000001':a}
        self.assertEqual(select(by,sa,{},'hash',set())[0],[])
        with self.assertRaises(AssertionError):select(by,sa|{'extra':{'cik':'0000000001'}},{},'hash',set())
        with self.assertRaises(AssertionError):select(by,sa,{'gap':{'cik':'0000000001'}},'hash',set())
if __name__=='__main__':unittest.main()
