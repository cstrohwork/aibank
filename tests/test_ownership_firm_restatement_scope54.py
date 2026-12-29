import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import prepare_ownership_firm_restatement_scope54 as m


class TestReview(unittest.TestCase):
    def setUp(self):
        self.x = dict(quantity='12',value_usd='100',quantity_unit='SH',put_call='',issuer='Issuer',
                      investment_discretion='SOLE',security_id_candidate='sid',holds=[],review_disposition='prior_only',
                      voting_authority_reported=[{'Sole':['10'],'Shared':['0'],'None':['2']}])
        self.x['class']='COM'
        self.y = dict(self.x,review_disposition='current_review',value_usd='99')
        self.p = dict(accession='z',form='13F-HR',portfolio_date=m.PERIOD,public_filing_date='2026-11-02',
                      accepted_at='2026-11-02T09:10:00-05:00',amendment_number=None,reporter_id='cik:0000000001')
        self.q = dict(self.p,accession='a',form='13F-HR/A',amendment_type='RESTATEMENT',amendment_number='1',
                      accepted_at='2026-11-02T09:10:01-05:00')

    def test_value_only(self):
        self.assertFalse(m.gate({'sid':self.x},{'sid':self.y}))

    def test_zero_votes_quarantine(self):
        self.x['voting_authority_reported'][0]['Sole']=['0']
        self.x['voting_authority_reported'][0]['None']=['0']
        self.assertTrue(m.gate({'sid':self.x},{'sid':self.y}))

    def test_multiple_vote_fields(self):
        self.y['voting_authority_reported'][0]['None'].append('0')
        with self.assertRaises(ValueError):
            m.votes(self.y)

    def test_missing_vote(self):
        del self.y['voting_authority_reported'][0]['Shared']
        with self.assertRaises(ValueError):
            m.votes(self.y)

    def test_changed_class_or_quantity(self):
        for y in (dict(self.y,**{'class':'PFD'}),dict(self.y,quantity='13')):
            with self.assertRaises(ValueError):
                m.gate({'sid':self.x},{'sid':y})

    def test_partial(self):
        with self.assertRaises(ValueError):
            m.gate({'sid':self.x},{})

    def test_equal_or_reversed_order(self):
        for stamp in (self.p['accepted_at'],'2026-11-02T09:09:00-05:00'):
            with self.assertRaises(ValueError):
                m.resolve_pair(self.p,dict(self.q,accepted_at=stamp),None)

    def test_wrong_filer_or_domain(self):
        for q in (dict(self.q,reporter_id='cik:0000000002'),dict(self.q,form='NPORT-P/A')):
            with self.assertRaises(ValueError):
                m.resolve_pair(self.p,q,None)

    def test_duplicate_key(self):
        with self.assertRaises(ValueError):
            m.pins.unique([dict(accession='a',source_row=2)]*2)

    def test_immutable(self):
        with self.assertRaises(ValueError):
            m.build(Path('.'),Path('.'))
