"""Read-only release boundary/fail-closed tests on actual candidate rows."""
import unittest,sqlite3,pathlib,json,gzip,hashlib,sys,re,datetime
from xml.dom.minidom import parseString
from independent import lei_valid
P=pathlib.Path
base=P(sys.argv.pop(1)) if len(sys.argv)>1 else P('run41')
class Gate(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.d=sqlite3.connect('file:'+str(base/'dated-lei-review.sqlite')+'?mode=ro&immutable=1',uri=True)
  cls.d.row_factory=sqlite3.Row
 def test_stage_raw_sql_identity(self):
  b=base/'stage'
  man=json.loads((b/'manifest.json').read_text())
  for path,digest in man.items():self.assertEqual(hashlib.sha256((b/path).read_bytes()).hexdigest(),digest)
  raw=gzip.decompress((b/'source-original-member.gz').read_bytes())
  self.assertEqual(hashlib.sha256(raw).hexdigest(),'b44bf754cb1027b45716942bbd381aab19a8845334e79ff81f4f4e4a861ab237')
  doc=parseString(re.findall(rb'<XML>\s*(.*?)\s*</XML>',raw,re.S)[1].strip())
  def val(x,k):
   n=x.getElementsByTagNameNS('*',k)
   return ''.join(y.data for y in n[0].childNodes if y.nodeType==y.TEXT_NODE).strip()
  actual=[]
  for i,x in enumerate(doc.getElementsByTagNameNS('*','proxyTable'),1):
   actual.append(('0001903883-26-000002',i,val(x,'cusip'),val(x,'isin'),val(x,'issuerName'),datetime.datetime.strptime(val(x,'meetingDate'),'%m/%d/%Y').date().isoformat()))
  expected=[tuple(x) for x in self.d.execute('select accession,ordinal,cusip,isin,as_filed_issuer,meeting_date from proposal order by ordinal')]
  self.assertEqual(actual,expected)
  src=sqlite3.connect('file:'+str(b/'slice.sqlite')+'?mode=ro&immutable=1',uri=True)
  reader=sqlite3.connect('file:'+str(b/'reader.sqlite')+'?mode=ro&immutable=1',uri=True)
  self.assertEqual(actual,[tuple(x) for x in src.execute('select accession,ordinal,cusip,isin,issuer_name,meeting_date from proposals order by ordinal')])
  self.assertEqual([(a,n,'cusip:'+c,nm,t) for a,n,c,i,nm,t in actual],reader.execute('select accession,ordinal,security_id,issuer_name,meeting_date from proposal order by ordinal').fetchall())
  self.assertEqual(src.execute('select count(*) from vote_splits').fetchone()[0],205)
  self.assertEqual(src.execute('select count(*) from proposal_categories').fetchone()[0],205)
  self.assertEqual(reader.execute('select count(*) from proposal where eligible_shares is not null or eligible_not_voted is not null or participation_rate is not null').fetchone()[0],0)
 def test_conflicts_not_admitted(self):
  self.assertEqual(self.d.execute('select count(*) from proposal_disposition where distinct_valid_leis>1 and status="conflicting_valid_lei_hold"').fetchone()[0],12)
  self.assertEqual(self.d.execute('select count(*) from proposal_disposition where distinct_valid_leis>1 and status<>"conflicting_valid_lei_hold"').fetchone()[0],0)
 def test_cross_issuer_collision(self):
  rows=self.d.execute('select distinct cusip from strict_observation where issuer_lei="UMI46YPGBLUE4VGNNT48" order by cusip').fetchall()
  self.assertEqual([x[0] for x in rows],['21037T109','65339F101'])
 def test_bad_lei_checks(self):
  self.assertTrue(lei_valid('549300S4KLFTLO7GSQ80'))
  self.assertFalse(lei_valid('549300S4KLFTLO7GSQ81'))
  self.assertFalse(lei_valid('N/A'));self.assertFalse(lei_valid('549300s4klftlo7gsq80'))
 def test_strict_exclusions(self):
  self.assertEqual(self.d.execute("select count(*) from strict_observation where units<>'NS' or payoff_profile<>'Long' or asset_category<>'EC' or lei_valid<>1 or exact_proposal_isin<>1 or non_equity_structure<>0").fetchone()[0],0)
  self.assertGreater(self.d.execute('select count(*) from security_observation where payoff_profile="Short"').fetchone()[0],0)
 def test_prior_and_exact_day_not_continuity(self):
  self.assertEqual(self.d.execute('select count(*) from proposal_disposition where status="exact_report_date_review_not_continuity"').fetchone()[0],2)
  self.assertEqual(self.d.execute('select count(*) from proposal_disposition where meeting_day_filed>0').fetchone()[0],0)
  self.assertEqual(self.d.execute('select count(*) from proposal_disposition where canonical_issuer_id is not null or canonical_security_id is not null').fetchone()[0],0)
 def test_nvda_kdp(self):
  for c,l,n in [('67066G104','549300S4KLFTLO7GSQ80',40),('49271V100','DYTQ8KRTKO7Y2BVU5K74',10)]:
   self.assertEqual([x[0] for x in self.d.execute('select distinct issuer_lei from strict_observation where cusip=?',(c,))],[l])
   self.assertEqual(self.d.execute('select public_before_meeting from proposal_disposition where cusip=?',(c,)).fetchone()[0],n)
 def test_no_registry_lei_cik_bridge(self):
  self.assertEqual(self.d.execute('select count(*) from exact_registry_witness').fetchone()[0],0)
 def test_constraints(self):
  temp=sqlite3.connect(':memory:');self.d.backup(temp)
  with self.assertRaises(sqlite3.IntegrityError):temp.execute("update proposal_disposition set canonical_issuer_id='invented' where ordinal=183")
  with self.assertRaises(sqlite3.IntegrityError):temp.execute("update proposal_disposition set canonical_security_id='invented' where ordinal=183")
if __name__=='__main__':unittest.main(verbosity=2)
