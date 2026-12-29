import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import prepare_ownership_firm_votes_scope55 as m


def votes(a, b, c):
    return [dict(zip(('Sole','Shared','None'), ([str(v)] for v in (a,b,c))))]


class TestCorrection(unittest.TestCase):
    def setUp(self):
        self.x = dict(family='firm', reporter_id_candidate=m.REPORTER, security_id_candidate='cusip:example',
                      quantity='10', value_usd='99', currency='USD', issuer='test', quantity_unit='SH',
                      investment_discretion='SOLE', other_managers=[], pair_holds=[], holds=[], put_call='',
                      review_event='hold_attributes', voting_authority_reported=votes(2,0,8))
        self.x['class'] = 'COM'
        self.y = dict(self.x, voting_authority_reported=votes(0,0,10))

    def test_vote_only(self):
        self.assertEqual(m.compare(self.x,self.y)[2], 2)

    def test_unchanged(self):
        y = dict(self.y, review_event='unchanged')
        self.assertEqual(m.compare(y,y)[2], 0)

    def test_invalid_votes(self):
        for v in (votes(0,0,0), votes(0,0,11), votes(0,1,9), votes(1,0,9), votes(-1,0,11)):
            with self.assertRaises(ValueError):
                m.compare(self.x,dict(self.y,voting_authority_reported=v))

    def test_reversal(self):
        with self.assertRaises(ValueError):
            m.compare(self.y,self.x)

    def test_conflict(self):
        for k,v in dict(currency='CAD', issuer='other', security_id_candidate=None,
                        quantity='11', value_usd='98', review_event='unchanged',
                        reporter_id_candidate='different', family='fund', put_call='Call',
                        investment_discretion='DFND', holds=['unresolved'], pair_holds=['role'],
                        other_managers=['1'], quantity_unit='PRN', **{'class':'CL A'}).items():
            with self.subTest(field=k), self.assertRaises(ValueError):
                m.compare(self.x,dict(self.y,**{k:v}))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            m.index([self.x,self.y])

    def test_multiple_components(self):
        self.x['voting_authority_reported'][0]['None'].append('0')
        with self.assertRaises(ValueError):
            m.compare(self.x,self.y)

    def test_no_overwrite(self):
        with self.assertRaises(ValueError):
            m.build(Path('.'),Path('.'))

    def test_partial_population(self):
        with self.assertRaises(ValueError):
            m.build(Path('.'),Path('never-created'),Path('ledger'))
