import unittest
from scripts.prepare_ownership_firm_class_scope75 import holds, reason, validate, match


class FirmClass(unittest.TestCase):
    def setUp(self):
        self.h = dict(issuer='X',cusip='037833100',shares='1',value_usd=12,
                      share_type='SH',put_call='')
        self.h['class']='A'
        self.d = dict(cik='1',accession='a',filing_date='2026-11-02',source='s',
                      report_date='2026-09-30')
        self.r = ['cusip:037833100','X','cik:1','M','1','12','a',1,
                  '2026-11-02','s','2026-09-30','original']

    def test_same_class(self):
        self.assertEqual(holds(self.h,[self.h,self.h]),['multiple_lines'])

    def test_distinct_class(self):
        other=dict(self.h,issuer='Y')
        other['class']='B'
        self.assertEqual(holds(self.h,[self.h,other]),
                         ['multiple_lines','different_class','different_issuer'])

    def test_excluded(self):
        for changed,expected in [(dict(put_call='Put'),'outside_share_instrument'),
                                 (dict(shares='0'),'nonpositive_shares_or_negative_value'),
                                 (dict(cusip='037833101'),'invalid_cusip')]:
            with self.assertRaises(ValueError):
                match(self.d,dict(self.h,**changed),self.r)
            self.assertEqual(reason(dict(self.h,**changed)),expected)

    def test_unknown(self):
        self.assertEqual(reason(self.h),'unmatched_share_review')

    def test_mismatch(self):
        match(self.d,self.h,self.r)
        for i in (0,2,4,5,6,8,9,10,11):
            row = self.r.copy()
            row[i]='123'
            with self.assertRaises(ValueError):
                match(self.d,self.h,row)

    def test_wrong_market(self):
        t=dict(period='2026-09-30',domain='firm',source='x',market_rows=1)
        m=dict(report_period=t['period'],assets={'ownership-firm.parquet':dict(sha256='x',rows=1)},
               outcomes_firm=dict(published=1))
        validate(m,t)
        for delta in [dict(domain='fund'),dict(source='y'),dict(market_rows=2)]:
            with self.assertRaises(ValueError):
                validate(m,dict(t,**delta))
