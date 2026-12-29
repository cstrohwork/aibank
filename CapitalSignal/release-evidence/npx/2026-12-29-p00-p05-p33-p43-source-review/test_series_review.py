import copy,json,pathlib,sqlite3,unittest
from series_review import PAIRS,examine
P=pathlib.Path(__file__).resolve().parent
class Review(unittest.TestCase):
 def setUp(self):
  db=sqlite3.connect((P/'manager-scope-review.sqlite').as_uri()+'?mode=ro&immutable=1',uri=True)
  self.a,self.b=list(PAIRS)[2]
  def scope(a):return json.loads(db.execute('select evidence_json from scope where accession=?',(a,)).fetchone()[0])
  def rows(a):return [list(x) for x in db.execute('select ordinal,non_series_payload,raw_json,series_json,splits_json,topics_json from ballot where accession=? order by ordinal',(a,))]
  self.x,self.y=scope(self.a),scope(self.b);self.old,self.new=rows(self.a),rows(self.b);db.close()
 def check(self):return examine(self.a,self.b,self.x,self.y,self.old,self.new)
 def test_actual(self):
  r=self.check();self.assertEqual(r['source_exact_nonseries_rows'],2411);self.assertEqual(r['declared_but_no_ballot_series'],[]);self.assertEqual(r['annual_admissions'],0)
 def test_wrong_accession(self):
  self.y['accession']='x'
  with self.assertRaises(AssertionError):self.check()
 def test_wrong_cycle(self):
  self.y['report_period']='2025-06-30'
  with self.assertRaises(AssertionError):self.check()
 def test_bad_amendment(self):
  self.y['amendment_fields']=['Y','2','RESTATEMENT']
  with self.assertRaises(AssertionError):self.check()
 def test_missing_explicit_predecessor(self):
  self.y['explanation']=[self.y['explanation'][0].replace(self.a,'other')]
  with self.assertRaises(AssertionError):self.check()
 def test_missing_declared_series(self):
  self.y['header_series'].pop()
  with self.assertRaises(AssertionError):self.check()
 def test_prior_admitted(self):
  self.y['ledger_annual_rows']=1
  with self.assertRaises(AssertionError):self.check()
 def test_physical_not_this_scope(self):
  self.y['physical_sql_reopened']=True
  with self.assertRaises(AssertionError):self.check()
 def test_partial_roster(self):
  self.new.pop()
  with self.assertRaises(AssertionError):self.check()
 def test_duplicate_series(self):
  self.new[0][3]='["S000018569","S000018569"]'
  with self.assertRaises(AssertionError):self.check()
 def test_undeclared_series(self):
  self.new[0][3]='["S999999999"]'
  with self.assertRaises(AssertionError):self.check()
 def test_old_already_attributed(self):
  self.old[0][3]='["S000018569"]'
  with self.assertRaises(AssertionError):self.check()
 def test_split_difference(self):
  self.new[0][4]='[]'
  if self.old[0][4]=='[]':self.new[0][4]='[{}]'
  with self.assertRaises(AssertionError):self.check()
 def test_topic_difference(self):
  self.new[0][5]='["other"]'
  with self.assertRaises(AssertionError):self.check()
 def test_nonseries_payload_difference_holds_whole(self):
  self.new[0][1]='different'
  r=self.check()
  self.assertEqual(r['review_status'],'nonseries_discrepancy_hold_entire_restatement');self.assertEqual(r['annual_admissions'],0)
 def test_punctuation_actual(self):
  from series_review import run
  rr=run(P/'manager-scope-review.sqlite')
  for r,n,d in [(rr[0],4620,7),(rr[1],4565,26)]:
   self.assertEqual(r['source_exact_nonseries_rows'],n);self.assertEqual(len(r['source_nonseries_discrepancies']),d)
   self.assertEqual(r['review_status'],'nonseries_discrepancy_hold_entire_restatement')
 def test_positive_no_split_fails_closed(self):
  self.old[0][4]=self.new[0][4]='[]'
  self.new[0][2]='{"sharesVoted":"1"}'
  with self.assertRaises(AssertionError):self.check()
if __name__=='__main__':unittest.main()
