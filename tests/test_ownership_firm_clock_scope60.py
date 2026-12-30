import unittest
from scripts import prepare_ownership_firm_clock_scope60 as c


class Review(unittest.TestCase):
    def setUp(self):
        self.info = dict(reporter_id='cik:'+c.CIK,name='M',public=c.DAY,source='url',
                         accepted='2026-12-28T12:12:20-05:00',source_sha256='a'*64)
        self.h = dict(source_row=2,security_id='cusip:00287Y109',issuer='Issuer',
                      shares='835',value_usd=218469,put_call='',**{'class':'COM'})
        self.row = ['cusip:00287Y109','Issuer','cik:'+c.CIK,'M','835.000','218469',
                    c.ACC,2,c.DAY,'url',c.PERIOD]

    def test_original_only(self):
        o=c.match(self.row,self.h,self.info)
        self.assertIsNone(o['position_latest_public_update_on'])
        self.assertEqual(o['position_first_public_filed_on'],c.DAY)
        self.assertNotEqual(o['portfolio_date'],c.DAY)
        self.assertNotIn('trade_date',o)

    def test_keys(self):
        for idx,value in [(0,'cusip:00287Y108'),(2,'series:bad'),(6,c.ACC+'A'),(7,2.0),
                          (7,3),(8,c.PERIOD),(9,'new'),(10,c.DAY),(4,'834.999'),(5,'218470')]:
            row=self.row.copy()
            row[idx]=value
            with self.subTest(idx=idx), self.assertRaises(ValueError):
                c.match(row,self.h,self.info)

    def test_instrument(self):
        for k,v in [('class',''),('put_call','Call'),('security_id',None)]:
            with self.assertRaises(ValueError):
                c.match(self.row,{**self.h,k:v},self.info)

    def test_identifier(self):
        self.assertEqual(c.identifier('00287y109'.upper()),self.row[0])
        self.assertIsNone(c.identifier('00287Y108'))

    def test_clock_seal(self):
        old=tuple(self.row)+('original',)+c.seal.NULLS
        expected=list(c.seal.leaves([old]))
        for rows in [[],[old,old],[old[:12]+(c.DAY,None,self.info['accepted'],'a'*64)]]:
            with self.assertRaises(ValueError):
                c.seal.compare(rows,expected)
