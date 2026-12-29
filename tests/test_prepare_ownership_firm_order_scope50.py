"""Regression fixtures for held-only 13F evidence."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import prepare_ownership_firm_order_scope50 as s


class OrderHolds(unittest.TestCase):
    def setUp(self):
        self.a = dict(accession='a',form='13F-HR',reporter_id='cik:0001845943',
                      portfolio_date=s.PERIOD,public_filing_date='2026-10-27',
                      accepted_at='2026-10-27T11:25:42-04:00')
        self.b = dict(self.a,accession='b',form='13F-HR/A',amendment_type='RESTATEMENT',
                      amendment_number='1',accepted_at='2026-10-27T16:23:59-04:00')
        self.x = dict(accession='a',ordinal=1,security_id_candidate='cusip:00287Y109',
                      issuer='ABBVIE INC',quantity='2328',value_usd='608895',quantity_unit='SH',
                      put_call='',**{'class':'COM'})
        self.y = dict(self.x,accession='b')

    def test_day(self):
        e = dict(form='13F-HR',filing_date='2026-10-27')
        self.assertTrue(s.day_collision([e,dict(e,form='13F-HR/A')]))
        self.assertFalse(s.day_collision([e,e]))

    def test_order(self):
        self.assertEqual(s.sequence([self.a,self.b]),[])
        self.assertIn('acceptance_collision_or_inversion',s.sequence(
            [self.a,dict(self.b,accepted_at=self.a['accepted_at'])]))

    def test_naive(self):
        with self.assertRaises(ValueError):
            s.sequence([self.a,dict(self.b,accepted_at='2026-10-27T16:23:59')])

    def test_second_original(self):
        self.assertIn('baseline_conflict',s.sequence([self.a,self.b,dict(self.a,accession='c')]))

    def test_gap(self):
        self.assertIn('nonsequential_or_nonreplacement',s.sequence(
            [self.a,dict(self.b,amendment_number='2')]))

    def test_unrelated_reporter(self):
        with self.assertRaises(ValueError):
            s.sequence([self.a,dict(self.b,reporter_id='cik:0001286534')])

    def test_preserved_amount_is_not_same_security(self):
        summary,rows = s.transition([self.x],[dict(self.y,security_id_candidate='cusip:02079K305')])
        self.assertTrue(summary['equal_value_multiset'])
        self.assertEqual(summary['comparison'],{'added':1,'removed':1})
        self.assertFalse(any(r['canonical_eligible'] for r in rows))

    def test_no_summing(self):
        with self.assertRaises(ValueError):
            s.transition([self.x,self.x],[self.y])

    def test_line_attributes(self):
        for change,event in [({'quantity':'2328.00'},'unchanged'),({'quantity':'2329'},'changed'),
                             ({'class':'PFD'},'attribute_change')]:
            self.assertEqual(s.transition([self.x],[dict(self.y,**change)])[1][0]['comparison'],event)

    def test_projected_source_drift(self):
        r = dict(self.x,reporter_id=self.a['reporter_id'],portfolio_date=s.PERIOD,
                 source_url='source',ledger_filing_date='2026-10-28')
        p = dict(lane='firm',report_period=s.PERIOD,reporter_id=r['reporter_id'],accession='a',
                 source_row=1,security_id=r['security_id_candidate'],issuer_name=r['issuer'],
                 source_url='source',filing_date=r['ledger_filing_date'],shares='2328.00',value_usd='608895')
        s.match(p,r)
        for change in [dict(lane='fund'),dict(shares='2329'),dict(source_row=2),
                       dict(filing_date='2026-10-27'),dict(accession='b')]:
            with self.assertRaises(ValueError):
                s.match(dict(p,**change),r)
