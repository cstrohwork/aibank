import unittest
from scripts.prepare_ownership_firm_cover_scope74 import bind, cover, PERIOD


class CoverTest(unittest.TestCase):
    def setUp(self):
        self.doc = dict(accession='a', cik='1', form='13F-HR', source='url',
                        amendment_type='', value_unit='USD', report_date=PERIOD,
                        filing_date='2026-11-02')
        self.proof = dict(self.doc, portfolio_date=PERIOD, filed_as_of='2026-11-02',
                          sec_acceptance_header='20261101143000', raw_sha256='raw',
                          verified_ordinal_count=1, table_rows=1, table_value_literal=10,
                          cover_rows=1, cover_value_literal=10, table_rows_less_cover=0,
                          table_value_less_cover=0)
        self.row = ['cusip:X','A','cik:1','B','1','10','a',1,'2026-11-02','url',
                    PERIOD,'original']+[None]*4
        self.e = dict(candidate=dict(row=self.row,sha256='pin',flag=None), key=['a',1],
                      normalized=dict(cusip='X'), lineage_holds=[])

    def test_exact(self):
        self.assertEqual(cover(self.doc,self.proof,(1,10)),[0,0])

    def test_ordinal_mismatch(self):
        with self.assertRaises(ValueError):
            cover(self.doc,self.proof,(2,10))

    def test_wrong_proof(self):
        for change in [dict(cik='2'),dict(portfolio_date='2026-06-30'),dict(cover_rows=2),
                       dict(sec_acceptance_header='20261302123456'),dict(table_value_literal=11)]:
            with self.assertRaises(ValueError):
                cover(self.doc,dict(self.proof,**change),(1,10))

    def test_independent_veto(self):
        for delta in [[-1,0],[0,2]]:
            r = bind(self.e,self.proof,delta)
            self.assertTrue(r['cover_hold'])
            self.assertFalse(r['valuation_flag'] or r['lineage_hold'])

    def test_overlap(self):
        self.e['candidate']['flag']='low'
        self.e['lineage_holds']=['conflict']
        r=bind(self.e,self.proof,[1,-1])
        self.assertTrue(r['cover_hold'] and r['lineage_hold'] and r['valuation_flag'])

    def test_no_clock_substitution(self):
        r=bind(self.e,self.proof,[0,0])
        self.assertEqual(r['sec_acceptance_header'],'20261101143000')
        self.assertEqual(r['filed_as_of'],'2026-11-02')
        for key in ('first_public_filed_on','latest_public_update_on','trade_date','effective_date'):
            self.assertIsNone(r[key])

    def test_wrong_key_or_clock(self):
        for i in (0,2,6,7,8,9,10,12,13,14,15):
            with self.subTest(column=i), self.assertRaises(ValueError):
                r = self.row.copy()
                r[i]='other'
                bind(dict(self.e,candidate=dict(self.e['candidate'],row=r)),self.proof,[0,0])
