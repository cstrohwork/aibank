import copy,hashlib,io,pathlib,sys,unittest,xml.etree.ElementTree as ET
from replay_direction_identity_holds import node_data,key,pair_table,add_pair,disposition,stream
sys.path.insert(0,sys.argv[1] if len(sys.argv)>1 and sys.argv[1].startswith('/') else '/dev/shm/npx-r81/scripts')
from npx_voting import SubmissionScanner
class Tests(unittest.TestCase):
 def fixture(self,cusip='',direction='Takenoaction',series='S000000001'):
  return ET.fromstring(f'<proxyTable><issuerName>Issuer</issuerName><isin>CA1363751027</isin>{cusip}<meetingDate>05/01/2026</meetingDate><voteDescription>Accounts</voteDescription><voteSource>ISSUER</voteSource><voteSeries>{series}</voteSeries><sharesVoted>814.000000</sharesVoted><voteRecord><howVoted>{direction}</howVoted><sharesVoted>814.000000</sharesVoted><managementRecommendation>NONE</managementRecommendation></voteRecord></proxyTable>')
 def test_context_never_merges_security(self):
  a=node_data(self.fixture());b=node_data(self.fixture('<cusip>136375102</cusip>'))
  self.assertEqual(a['context_sha256'],b['context_sha256'])
  self.assertNotEqual(a['content_sha256'],b['content_sha256'])
  self.assertNotIn('cusip',a['fields'])
  self.assertEqual(disposition([b],1),'one_original_one_restatement_context_review_only')
 def test_series_scope_and_direction(self):
  a=node_data(self.fixture());b=node_data(self.fixture(series='S000000002'));c=node_data(self.fixture(direction='AGAINST'))
  self.assertNotEqual(a['context_sha256'],b['context_sha256'])
  self.assertEqual(a['context_sha256'],c['context_sha256'])
  self.assertNotEqual(a['content_sha256'],c['content_sha256'])
  self.assertEqual(a['splits'][0]['howVoted'],'Takenoaction')
 def test_duplicate_context_is_held(self):
  self.assertEqual(disposition([],1),'no_original_literal_context')
  self.assertEqual(disposition([1,2],1),'duplicate_literal_context_held')
  self.assertEqual(disposition([1],2),'duplicate_literal_context_held')
 def test_pair_count_and_first_row(self):
  a=node_data(self.fixture());b=node_data(self.fixture('<cusip>136375102</cusip>'))
  t=pair_table()
  for i,x in [(7,a),(8,a),(9,b)]:add_pair(t,i,x['fields'],x['content_sha256'])
  self.assertEqual(t['CA1363751027']['[ABSENT]']['count'],2)
  self.assertEqual(t['CA1363751027']['[ABSENT]']['first_ordinal'],7)
  self.assertEqual(t['CA1363751027']['136375102']['count'],1)
 def test_stream_digest_and_order(self):
  raw=b'<SEC-HEADER>literal</SEC-HEADER><XML><edgarSubmission/></XML><XML><proxyVoteTable>'+ET.tostring(self.fixture())+b'</proxyVoteTable></XML>'
  rec={'raw_bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
  seen=[]
  self.assertEqual(stream(io.BytesIO(raw),rec,SubmissionScanner,lambda o,n:seen.append((o,node_data(n)))),1)
  self.assertEqual(seen[0][0],1);self.assertEqual(seen[0][1]['splits'][0]['howVoted'],'Takenoaction')
  with self.assertRaises(ValueError):stream(io.BytesIO(raw),dict(rec,sha256='0'*64),SubmissionScanner,lambda o,n:None)
 def test_unsafe_xml_rejected(self):
  raw=b'<SEC-HEADER>literal</SEC-HEADER><XML><edgarSubmission/></XML><XML><!DOCTYPE x><proxyVoteTable/></XML>'
  with self.assertRaises(ValueError):stream(io.BytesIO(raw),{'raw_bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()},SubmissionScanner,lambda o,n:None)
if __name__=='__main__':unittest.main()
