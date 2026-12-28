import copy,json,pathlib,sys,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import npx_followup_queue_binding as b
class FollowupBindingTests(unittest.TestCase):
    def test_overlap_fails_even_if_roster_rehashed(self):
        for ext in (['a','a'],['a','b']):
            with self.assertRaises(AssertionError):b.unique_roster({'a'},ext)
        seen={'a'};b.unique_roster(seen,['b','c']);self.assertEqual(seen,{'a','b','c'})
    def test_actual_queue_review_only(self):
        p=ROOT/'CapitalSignal/validation/2026-12-28-npx-followup-queue-binding.json'
        q=json.loads(p.read_bytes());self.assertEqual((q['review_groups'],q['review_filings'],q['review_rows'],q['annual_rows_added']),(9,18,10588,0))
        prior=json.loads((ROOT/'CapitalSignal/validation/2026-12-28-npx-review-queue-binding.json').read_bytes())
        seen={e['accession'] for g in prior['groups'] for e in g['entries']}
        for g in q['groups']:
            self.assertEqual(g['roster_sha256'],b.digest(g['complete_roster']))
            b.unique_roster(seen,[e['accession'] for e in g['entries']])
            for e in g['entries']:
                self.assertIs(e['canonical_admission'],False);self.assertIsNone(e['eligible_share_denominator']);self.assertIsNone(e['class_level_vote_allocation'])
        altered=copy.deepcopy(q);altered['groups'][0]['entries'][0]['canonical_admission']=True
        with self.assertRaises(ValueError):b.require_exact(q,altered)
