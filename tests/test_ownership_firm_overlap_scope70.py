"""Bounded 13F projection regression tests."""
from copy import deepcopy
import unittest

from scripts import prepare_ownership_firm_overlap_scope70 as p


def pair():
    h = dict(cusip='123456782',issuer='I',shares='101',value_usd=10,
             share_type='SH',put_call='',**{'class':'Com'})
    return dict(original=dict(filing_date='2026-10-02',accession='a',holdings=[h]),
                add=dict(filing_date='2026-10-03',accession='b',holdings=[deepcopy(h)]))


class Overlap(unittest.TestCase):
    def setUp(self):
        self.group = pair()
        self.add = self.group['add']['holdings']

    def outcomes(self):
        return [x[4] for x in p.classify(self.group)]

    def test_pair_label(self):
        self.add[0].update(issuer='II',shares='101.000',**{'class':' COM '})
        self.assertEqual(self.outcomes(),[p.OVERLAP]*2)
        self.assertEqual(next(p.classify(self.group))[5],['b',1,False])

    def test_class_or_amount(self):
        for field,value in [('class','CL B'),('value_usd',11),('shares','101.1')]:
            with self.subTest(field=field):
                self.add[0] = pair()['add']['holdings'][0] | {field:value}
                self.assertEqual(self.outcomes(),['published']*2)

    def test_same_leg_preserved(self):
        self.add[0]['shares'] = '202'
        self.add.append(self.add[0].copy())
        self.assertEqual(self.outcomes(),['published']*3)
        self.assertEqual(list(p.classify(self.group))[-1][-1],[1,2])

    def test_no_arbitrary_pair(self):
        self.add.append(self.add[0].copy())
        with self.assertRaises(ValueError):
            self.outcomes()

    def test_instrument(self):
        self.add[0]['put_call'] = 'Call'
        self.assertEqual(self.outcomes(),['published','ineligible_instrument'])

    def test_bad_identifier_first(self):
        self.add[0].update(cusip='000000000',put_call='Call')
        self.assertEqual(self.outcomes(),['published','unresolved_security_identifier'])

    def test_same_day(self):
        self.group['add']['filing_date'] = '2026-10-02'
        with self.assertRaises(ValueError):
            self.outcomes()

    def test_bad_decimal(self):
        self.add[0]['shares'] = 'NaN'
        with self.assertRaises(ValueError):
            self.outcomes()

    def test_leaked_or_double_counted(self):
        for holds,rows in [({('a',1):'partial_add_portfolio'},{}),({},{('a',1):['leak']})]:
            with self.assertRaisesRegex(ValueError,'pre-market'):
                list(p.reconcile({'r':self.group},{},holds,rows))

    def test_unmatched(self):
        with self.assertRaisesRegex(ValueError,'unmatched'):
            list(p.reconcile({}, {}, {}, {('a',1):['unexpected']}))
