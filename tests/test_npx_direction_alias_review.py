import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from npx_direction_alias_review import candidate_one_year
class DirectionAliasReviewTest(unittest.TestCase):
    def test_exact_hyphen_source(self):
        self.assertEqual(candidate_one_year('Advisory Vote on Say on Pay Frequency','16000',[{'howVoted':'1-YEAR','sharesVoted':'16000'}]),'ONE_YEAR')
    def test_exact_abbreviated_source(self):
        self.assertEqual(candidate_one_year('To approve, on an advisory basis, the frequency of future advisory votes to approve the compensation of our named executive officers.','20833',[{'howVoted':'1 yr','sharesVoted':'20833'}]),'ONE_YEAR')
    def test_context_required(self):
        self.assertIsNone(candidate_one_year('Elect director for a one-year term','16000',[{'howVoted':'1-YEAR','sharesVoted':'16000'}]))
    def test_no_inference_from_numeric_or_no_vote(self):
        for direction in ('1','Aganst','TAKE NO ACTION','Do Not Vote','ECHO','Split','ABSTAIN','Not Voted'):
            self.assertIsNone(candidate_one_year('Say on Pay Frequency','16000',[{'howVoted':direction,'sharesVoted':'16000'}]))
    def test_conflicts_and_multiple_splits_fail_closed(self):
        for reported,splits in [('16001',[{'howVoted':'1-YEAR','sharesVoted':'16000'}]),('0',[{'howVoted':'1-YEAR','sharesVoted':'0'}]),('NaN',[{'howVoted':'1-YEAR','sharesVoted':'1'}]),('2',[{'howVoted':'1-YEAR','sharesVoted':'1'},{'howVoted':'FOR','sharesVoted':'1'}])]:
            self.assertIsNone(candidate_one_year('Say on Pay Frequency',reported,splits))
