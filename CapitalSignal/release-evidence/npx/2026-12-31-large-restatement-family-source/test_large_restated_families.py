import gzip,hashlib,io,json,os,pathlib,sys,tempfile,unittest,xml.etree.ElementTree as ET
sys.path.insert(0,os.environ['NPX_PARSER_DIR'])
import npx_voting as n
from replay_large_restated_families import row,stream,create_db,multiset_compare
from stream_archive_pins import select_json,verify
from verify_retained_atom_roster import git,sha
def original(q='4',s='4',series='S1'):
 return ('<SEC-HEADER>\nCONFORMED PERIOD OF REPORT: 20260630\n</SEC-HEADER>\n<XML><edgarSubmission><periodOfReport>06/30/2026</periodOfReport></edgarSubmission></XML><XML><proxyVoteTable><proxyTable><issuerName>Test</issuerName><cusip>111111111</cusip><meetingDate>06/01/2026</meetingDate><voteDescription>Test proposal</voteDescription><voteSource>ISSUER</voteSource><sharesVoted>'+q+'</sharesVoted><vote><voteRecord><howVoted>FOR</howVoted><sharesVoted>'+s+'</sharesVoted></voteRecord></vote><voteSeries>'+series+'</voteSeries></proxyTable></proxyVoteTable></XML>').encode()
def rec(a,b):return {'accession':a,'source':'https://www.sec.gov/Archives/x','sha256':sha(b),'raw_bytes':len(b)}
class Test(unittest.TestCase):
 def test_archive_target_and_digest(self):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/'a.gz';g=gzip.compress(json.dumps({'skip':{'big':'a'*300000},'x':{'v':1},'z':{}}).encode());p.write_bytes(g)
   r,n=select_json(p,{'x'});self.assertEqual((r,n),({'x':{'v':1}},3));self.assertEqual(verify(p,{'compressed_bytes':len(g),'sha256':sha(g),'git_blob':git(g)})['size'],len(g))
   with self.assertRaises(ValueError):verify(p,{'compressed_bytes':len(g),'sha256':'0'*64,'git_blob':git(g)})
 def test_archive_duplicate_target(self):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/'a.gz';p.write_bytes(gzip.compress(b'{"x":{},"x":{}}'))
   with self.assertRaises(ValueError):select_json(p,{'x'})
 def test_exact_vs_changed(self):
  db=create_db(':memory:')
  try:
   o=original();a=original('5','5')
   ro=stream(io.BytesIO(o),rec('O',o),db,n.SubmissionScanner);ra=stream(io.BytesIO(a),rec('A',a),db,n.SubmissionScanner)
   q=multiset_compare(db,'O','A');self.assertEqual(ro['quantity_status'],{'exact_sum':1});self.assertEqual(ra['raw_ordinals'],1)
   self.assertEqual(q['identity_multiset']['multiset_intersection'],1);self.assertEqual(q['literal_content_multiset']['old_excess'],1);self.assertFalse(q['annual_admission'])
  finally:db.close()
 def test_mismatch_preserved(self):
  db=create_db(':memory:')
  try:
   b=original('4','5');r=stream(io.BytesIO(b),rec('A',b),db,n.SubmissionScanner)
   self.assertEqual(r['quantity_status'],{'numeric_mismatch':1});self.assertEqual(r['sample_held_quantities'][0]['literal_parent'],'4')
  finally:db.close()
 def test_raw_pin_rollback(self):
  db=create_db(':memory:')
  try:
   b=original()
   with self.assertRaises(ValueError):stream(io.BytesIO(b),dict(rec('A',b),sha256='0'*64),db,n.SubmissionScanner)
   self.assertEqual(db.execute('SELECT count(*) FROM row_evidence').fetchone()[0],0)
  finally:db.close()
if __name__=='__main__':unittest.main()
