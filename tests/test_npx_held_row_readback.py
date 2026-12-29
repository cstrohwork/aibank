"""Independent strict gate witnesses do not resolve ambiguous meeting dates."""
import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from npx_held_row_review_readback import strict_row_witness
class IndependentRowWitness(unittest.TestCase):
    def test_numeric_conflict(self):
        f={'issuerName':'Issuer','voteDescription':'Item','meetingDate':'06/05/2026','sharesVoted':'10'}
        g,e,k,m,*_=strict_row_witness(f,[{'sharesVoted':'9'}],1)
        self.assertEqual((g,k,m),('strict_row_rejected','numeric',True))
        self.assertIn('source row 1, reported 10, split sum 9',e)
    def test_literal_source_precision_conflict(self):
        for ordinal,total,split in [(155,'248824.33','248824.33000000002'),(317,'98831.21','98831.20999999999')]:
            f={'issuerName':'Issuer','voteDescription':'Item','meetingDate':'06/30/2026','sharesVoted':total}
            g,e,k,m,*_=strict_row_witness(f,[{'sharesVoted':split}],ordinal)
            self.assertEqual((g,k,m),('strict_row_rejected','numeric',True))
            self.assertIn(f'source row {ordinal}, reported {total}, split sum {split}',e)
    def test_field_before_numeric_and_no_inference(self):
        f={'issuerName':'Issuer','voteDescription':'Item','meetingDate':'17/06/2026','sharesVoted':'10'}
        self.assertEqual(strict_row_witness(f,[{'sharesVoted':'9'}],2)[:4],('strict_row_rejected','proposal 2 lacks issuer, description or valid date','field',True))
        self.assertEqual(strict_row_witness(f|{'meetingDate':'06/05/2026'},[{'sharesVoted':'10'}],3)[:4],('strict_row_pass',None,None,False))
        self.assertEqual(strict_row_witness(f|{'meetingDate':'06/05/2026','voteDescription':''},[{'sharesVoted':'10'}],4)[:3],('strict_row_rejected','proposal 4 lacks issuer, description or valid date','field'))
    def test_placeholder_and_missing_quantity(self):
        self.assertEqual(strict_row_witness({'issuerName':'NONE','voteDescription':'N/A'},[],1)[:4],('placeholder',None,None,False))
        f={'issuerName':'Issuer','voteDescription':'Item','meetingDate':'2026-06-05','sharesVoted':'10'}
        self.assertEqual(strict_row_witness(f,[{'sharesVoted':'N/A'}],1)[:4],('strict_row_pass',None,None,False))
if __name__=='__main__':unittest.main()
