"""Fail closed on same-day ambiguity, additive overlap and identity changes."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import prepare_ownership_firm_same_day_scope49 as s


class FirmClock(unittest.TestCase):
    def setUp(self):
        self.p=dict(form='13F-HR',reporter_id='cik:0001024431',portfolio_date=s.PERIOD,
                    public_filing_date='2026-11-03',accepted_at='2026-11-03T11:14:29-05:00',
                    amendment_number=None)
        self.q=dict(self.p,form='13F-HR/A',accepted_at='2026-11-03T13:28:52-05:00',
                    amendment_type='RESTATEMENT',amendment_number='1')
        self.line=dict(holds=[],security_id_candidate='cusip:46138E362',issuer='INVESCO EXCH TRADED FD TR II',
                       quantity='29146',value_usd='1',quantity_unit='SH',put_call='',investment_discretion='SOLE',
                       voting_authority_reported={},other_managers=[],**{'class':'S&P500 HDL VOL'})

    def test_observed_clock(self):
        self.assertEqual(s.order(self.p,self.q),8063)

    def test_equal_naive_and_reverse(self):
        for v in [self.p['accepted_at'],'2026-11-03T12:00:00','2026-11-03T10:00:00-05:00']:
            with self.assertRaises(ValueError):
                s.order(self.p,dict(self.q,accepted_at=v))

    def test_wrong_chain(self):
        for bad in [dict(reporter_id='series:S000000001'),dict(amendment_number='2'),
                    dict(portfolio_date='2026-06-30'),dict(public_filing_date='2026-11-04')]:
            with self.assertRaises(ValueError):
                s.order(self.p,dict(self.q,**bad))

    def test_unmodified_vs_quantity(self):
        for qty,result in [('29146.00','unchanged'),('29147','amended')]:
            self.assertEqual(s.event([self.line],[dict(self.line,quantity=qty)],'RESTATEMENT',False),result)

    def test_additive(self):
        for left,right,result in [([], [self.line],'new'),([self.line],[],'retained_original'),
                                  ([self.line],[self.line],'hold_additive_overlap')]:
            self.assertEqual(s.event(left,right,'NEW HOLDINGS',False),result)

    def test_restatement_absence(self):
        self.assertEqual(s.event([self.line],[],'RESTATEMENT',False),'removed')
        self.assertEqual(s.event([self.line],[],'RESTATEMENT',True),'hold_incomplete_scope')

    def test_multiple_or_held(self):
        for rows in [[self.line]*2,[dict(self.line,holds=['identity'])]]:
            self.assertEqual(s.event(rows,[self.line],'RESTATEMENT',False),'hold_identity')

    def test_role_or_option(self):
        for bad in [dict(other_managers=['1']),dict(put_call='CALL'),dict(investment_discretion='DFND')]:
            self.assertEqual(s.event([dict(self.line,**bad)],[],'RESTATEMENT',False),'hold_instrument_or_role')

    def test_class(self):
        self.assertEqual(s.event([self.line],[dict(self.line,**{'class':'B'})],'RESTATEMENT',False),
                         'hold_attributes')

    def test_no_overwrite(self):
        with self.assertRaisesRegex(ValueError,'immutable_output'):
            s.build(Path('.'),Path('.'))
