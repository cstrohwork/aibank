import copy,hashlib,io,os,sys,unittest
sys.path.insert(0,os.environ['NPX_PARSER_DIR'])
import npx_voting as n
from audit_archive_only import select,family,bounded_parse,packed,sha,LIMIT
A='0000000001-26-000001'
B='0000000001-26-000002'
raw=b'<SEC-HEADER>\nCONFORMED PERIOD OF REPORT: 20260630\n</SEC-HEADER>\n<XML><edgarSubmission><periodOfReport>06/30/2026</periodOfReport><reportType>INSTITUTIONAL MANAGER NOTICE REPORT</reportType></edgarSubmission></XML>'
r={'accession':A,'form':'N-PX','cik':'0000000001','filing_date':'2026-12-23','raw_bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'name':'Test','source':'https://www.sec.gov/Archives/example','status':'archived'}
meta={'source_sha256':r['sha256'],'raw_bytes':r['raw_bytes'],'form':r['form'],'cik':r['cik'],'filing_date':r['filing_date']}
l={'calendar_close_accepted':False,'current_full_ledger':{A:{'status':'archive_only_pinned','archive':[meta],'catalogue':[],'conflicts':[],'source_pin_in_archive_metadata':True},B:{'status':'catalogue_only','archive':[],'catalogue':[dict(meta,form='N-PX/A')],'conflicts':[],'source_pin_in_archive_metadata':False}},'current_summary':{'archive_only':1}}
l['current_summary']['full_ledger_sha256']=sha(packed(l['current_full_ledger']))
class AuditTest(unittest.TestCase):
 def test_scope(self):self.assertEqual(select(l,{A:r}),{A:r})
 def test_row_mismatch(self):
  with self.assertRaises(ValueError):select(l,{A:dict(r,filing_date='2026-12-24')})
 def test_ledger_hash(self):
  c=copy.deepcopy(l);c['current_full_ledger'][A]['status']='catalogue_only'
  with self.assertRaises(ValueError):select(c,{A:r})
 def test_closure_rejected(self):
  with self.assertRaises(ValueError):select(dict(l,calendar_close_accepted=True),{A:r})
 def test_family_no_admission(self):
  f=family(A,r,l,{})
  self.assertEqual((f['other_accessions'],f['amendment_candidates_not_adjudicated'],f['annual_admission']),(1,1,False))
  self.assertEqual(f['known_family_2026_filed'][1]['cover_reporting_period'],None)
 def test_notices_separate(self):
  f=bounded_parse(io.BytesIO(raw),r,n);self.assertEqual(f['state'],'parsed_source_only');self.assertEqual(f['parse_state'],'notice')
  self.assertEqual(f['counts']['proposals'],0);self.assertEqual(f['counts']['vote_eligibility'],0);self.assertFalse(f['annual_admission'])
 def test_mutated_hash_rolls_back(self):
  f=bounded_parse(io.BytesIO(raw+b'\n'),r,n);self.assertEqual(f['state'],'held_parse_error');self.assertEqual(f['retained_filings'],0);self.assertEqual(f['retained_proposals'],0)
 def test_large_not_attempted(self):self.assertEqual(bounded_parse(io.BytesIO(b''),dict(r,raw_bytes=LIMIT+1),n)['state'],'not_attempted_bounded_large_raw')
if __name__=='__main__':unittest.main()
