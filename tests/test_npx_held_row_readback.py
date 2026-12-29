"""Independent strict gate witnesses do not resolve ambiguous meeting dates."""
import gzip,hashlib,io,pathlib,sys,tarfile,unittest,xml.etree.ElementTree as ET
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from npx_held_row_review_readback import strict_row_witness,independent_original,direct,independent_ranges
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
class IndependentStreamingWitness(unittest.TestCase):
    raw=(b'<SEC-HEADER>header</SEC-HEADER><XML><edgarSubmission><cik>1</cik>'
         b'</edgarSubmission></XML><XML><proxyVoteTable xmlns="urn:test">'
         b'<proxyTable><issuerName>First</issuerName></proxyTable>'
         b'<proxyTable><issuerName>Second</issuerName><voteRecord><sharesVoted>1</sharesVoted></voteRecord></proxyTable>'
         b'</proxyVoteTable></XML>')
    def read(self,raw,limit=None,wrong_hash=False):
        packed=gzip.compress(raw);blob=io.BytesIO()
        with tarfile.open(fileobj=blob,mode='w') as t:
            m=tarfile.TarInfo('source.gz');m.size=len(packed);t.addfile(m,io.BytesIO(packed))
        blob.seek(0);h=hashlib.sha256(raw).hexdigest()
        source={'raw_bytes':len(raw),'sha256':h};rec={'source_bytes':len(raw),'source_sha256':h if not wrong_hash else '0'*64}
        with tarfile.open(fileobj=blob) as t:
            with independent_original(t,t.getmembers()[0],source,len(raw) if limit is None else limit,rec) as (header,covers,rows,size):
                return header,len(covers),[direct(row) for row in rows],size
    def test_stream_matches_full_tree_and_order(self):
        h,c,rows,size=self.read(self.raw)
        self.assertEqual((h,c,size),(b'<SEC-HEADER>header</SEC-HEADER>',1,len(self.raw)))
        self.assertEqual(rows,[{'issuerName':'First'},{'issuerName':'Second'}])
    def test_bound_raw_digest_and_late_xml_fail_closed(self):
        for raw in [self.raw[:-6],self.raw.replace(b'</proxyVoteTable>',b'<late></proxyVoteTable>'),
                    self.raw.replace(b'<proxyVoteTable',b'<!DOCTYPE x><proxyVoteTable'),
                    self.raw.replace(b'<XML><proxyVoteTable',b'<XML><XML><proxyVoteTable')]:
            with self.assertRaises((AssertionError,ET.ParseError)):self.read(raw)
        with self.assertRaises(AssertionError):self.read(self.raw,len(self.raw)-1)
        with self.assertRaises(AssertionError):self.read(self.raw,wrong_hash=True)
    def test_duplicate_cover_refused(self):
        raw=self.raw.replace(b'<XML><proxyVoteTable',b'<XML><edgarSubmission/></XML><XML><proxyVoteTable')
        with self.assertRaises(AssertionError):self.read(raw)
if __name__=='__main__':unittest.main()
