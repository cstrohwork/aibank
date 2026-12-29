import gzip,json,pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
import scan,build
P=pathlib.Path(__file__).resolve().parent
class Gate(unittest.TestCase):
 def setUp(self):
  self.meeting='2026-06-30';self.a={'subject_cik':'0001090012','security_class':'Common Stock','event_date':'2026-06-30','filing_date':'2026-07-31'}
 def test_exact_not_public(self):
  self.assertEqual(build.decide(self.meeting,[self.a]),'exact_event_day_direct_observation_review')
 def test_other_cik_hold(self):
  self.assertEqual(build.decide(self.meeting,[self.a,dict(self.a,subject_cik='0000000001')]),'conflicting_subject_cik_hold')
 def test_other_class_hold(self):
  self.assertEqual(build.decide(self.meeting,[self.a,dict(self.a,security_class='Class B Common Stock')]),'class_title_variance_hold')
 def test_prior_public_not_effective(self):
  self.assertEqual(build.decide(self.meeting,[dict(self.a,event_date='2026-03-01',filing_date='2026-03-02')]),'prior_public_observation_no_effective_interval')
 def test_bracket_not_effective(self):
  self.assertEqual(build.decide(self.meeting,[dict(self.a,event_date='2026-03-01'),dict(self.a,event_date='2026-07-01')]),'bracketed_dates_not_effective_interval')
 def test_post_meeting_filing(self):
  self.assertEqual(build.decide(self.meeting,[dict(self.a,event_date='2026-06-29')]),'prior_event_published_after_meeting')
 def test_missing_direct(self):self.assertEqual(build.decide(self.meeting,[]),'no_direct_cover_observation')
 def test_singular_legacy_actual(self):
  a='0000102909-26-000342';r=json.loads((P/'scan.json').read_text())['source_members'][a]
  raw=gzip.decompress((P/r['local_member']).read_bytes());o,err=scan.parse(raw,r)
  self.assertIsNone(err);self.assertEqual(o[0]['cusip'],'149123101')
 def test_multi_blank_actual_held(self):
  r=next(x for x in json.loads((P/'hold_details.json').read_text()) if x['reason']=='multiple_cover_cusips_hold')
  a=r['accession'];raw=gzip.decompress((P/'held-originals'/(a+'.txt.gz')).read_bytes())
  o,err=scan.parse(raw,{'accession':a,'form':'SCHEDULE 13D/A','filing_date':r['filing_date']})
  self.assertFalse(o);self.assertEqual(err,'multiple_cover_cusips_hold')
 def test_header_mismatch(self):
  a='0000102909-26-000342';r=json.loads((P/'scan.json').read_text())['source_members'][a]
  raw=gzip.decompress((P/r['local_member']).read_bytes());o,err=scan.parse(raw,dict(r,filing_date='2026-03-06'))
  self.assertFalse(o);self.assertEqual(err,'source_header_mismatch')
if __name__=='__main__':unittest.main()
