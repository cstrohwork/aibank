"""Review-only overlay gate tests; test fixtures are not authoritative filings."""
import copy,json,pathlib,sqlite3,sys,unittest
from contextlib import closing
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
import npx_policy_candidate_rehearsal as r
import npx_voting as v

class PolicyCandidateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bound=json.loads((pathlib.Path(__file__).resolve().parents[1]/'CapitalSignal/validation/2026-12-28-npx-review-queue-binding.json').read_bytes())

    def test_fresh_metadata_only(self):
        fresh=copy.deepcopy(self.bound);fresh['latest_archive']['main']='fresh';fresh['latest_archive_receipt_sha256']='different';r.same_policy(self.bound,fresh)
        fresh['groups'][0]['entries'][0].pop('cover_series')
        with self.assertRaises(ValueError):r.same_policy(self.bound,fresh)
        fresh=copy.deepcopy(self.bound);fresh['latest_archive']['added']=['new']
        with self.assertRaises(AssertionError):r.same_policy(self.bound,fresh)

    def test_exact_current_keys_never_include_notice_or_historical(self):
        keys=r.expected_ballot_keys(self.bound)
        self.assertEqual(len(keys),16490)
        for _,e in r.entries(self.bound).values():
            if e['disposition']=='historical_hold' or e['report_type']=='FUND NOTICE REPORT':
                self.assertFalse(any(a==e['accession'] for a,o in keys))

    def test_overlay_does_not_modify_canonical_view(self):
        with closing(v.open_db(':memory:')) as db:
            before=db.execute("SELECT sql FROM sqlite_master WHERE name='annual_votes'").fetchone()
            db.executescript(r.POLICY_SQL)
            self.assertEqual(before,db.execute("SELECT sql FROM sqlite_master WHERE name='annual_votes'").fetchone())
            self.assertEqual(db.execute('SELECT count(*) FROM review_candidate_votes').fetchone(),(0,))
            self.assertEqual(db.execute('SELECT count(*) FROM annual_votes').fetchone(),(0,))

if __name__=='__main__':unittest.main()
