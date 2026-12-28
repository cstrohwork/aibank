"""Independent Decimal readback oracle guardrails."""
import pathlib,sys,unittest
from decimal import Decimal as D
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from npx_policy_candidate_metrics_readback import oracle

def split(v,n,m='FOR'):return {'howVoted':v,'sharesVoted':n,'managementRecommendation':m}
class CandidateMetricOracleTest(unittest.TestCase):
    def test_abstain_cast_and_not_voted_not_denominator(self):
        s,t,e,l,c,r=oracle({'sharesVoted':'10','sharesOnLoan':'50'},[split('ABSTAIN','3','AGAINST'),split('FOR','7','FOR'),split('NOT VOTED','0')])
        self.assertEqual((s,t,e,l,c),('reconciled',D(10),True,D(50),['ABSTAIN','FOR','NOT_VOTED']))
        self.assertEqual((r[8],r[9],r[10]),(D(0),D('.3'),D('.7')))
    def test_frequency_unknown_management_and_mismatch(self):
        s,t,e,l,c,r=oracle({'sharesVoted':'2'},[split('ONE YEAR','2','NONE')])
        self.assertEqual((s,r[8],r[9],r[10],r[11]),('reconciled',None,None,None,D(0)))
        s,t,e,l,c,r=oracle({'sharesVoted':'2'},[split('FOR','1')])
        self.assertEqual((s,t,r),('numeric_mismatch',None,[None]*12))
        s,t,e,l,c,r=oracle({'sharesVoted':'2'},[split('NOT VOTED','2')])
        self.assertEqual((s,c,r),('unresolved_direction',['UNRESOLVED'],[None]*12))
if __name__=='__main__':unittest.main()
