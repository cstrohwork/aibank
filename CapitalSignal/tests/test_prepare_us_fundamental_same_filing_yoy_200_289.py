import copy, tempfile, unittest
from pathlib import Path
import prepare_us_fundamental_same_filing_yoy_200_289 as m
class ScopeTests(unittest.TestCase):
    def test_duplicate_cik_and_file_rejected(self):
        for rows in ([{'path':'x','ciks':['a','a']}],[{'path':'x','ciks':['a']},{'path':'x','ciks':['b']}]):
            with self.assertRaises(ValueError):m.census(rows,2,len(rows))
    def test_census_permutation_digest(self):
        self.assertEqual(m.digest_roster(['a','b']),m.digest_roster(['b','a']))
        self.assertNotEqual(m.digest_roster(['a','b']),m.digest_roster(['a','c']))
    def test_receipt_tamper(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'r.json'; p.write_text('{}');pin=m.core.pin(p)['sha256'];self.assertEqual(m.exact_receipt(p,pin),{})
            p.write_text('{ }')
            with self.assertRaises(ValueError):m.exact_receipt(p,pin)
    def test_overlap_rejected(self):
        def rosters(n,sz,offset):
            c=[str(i) for i in range(offset,offset+n)];return {'cohorts':[{'path':str(i),'ciks':c[i::sz]} for i in range(sz)]}
        with self.assertRaisesRegex(ValueError,'overlapping'):
            m.verify_scope(rosters(308,79,0),[rosters(158,40,100),rosters(198,50,500)])
