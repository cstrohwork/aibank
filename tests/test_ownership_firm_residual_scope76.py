import unittest
from scripts.prepare_ownership_firm_residual_scope76 import TARGET, cover, partition, identifier, triage, option_review


class TestRemainder(unittest.TestCase):
    def setUp(self):
        self.proof=dict(accession=TARGET,portfolio_date='2026-09-30',cik='1',
                        matched_ordinals=1119,table_rows=1119,cover_rows=1119,
                        table_value_literal=1119,cover_value_literal=1119000)
        self.rows=[[TARGET,j,'X','name','A','SH','','1',1,'flag' if j<=1018 else
                    'other_candidate',[],str(j)] for j in range(1,1120)]
        self.reverse=[['cusip:X','cik:1',TARGET,j,str(j)] for j in range(1,1120)]

    def test_whole_filing(self):
        result=cover(self.proof,self.rows,self.reverse)
        self.assertEqual(len(result),1119)
        self.assertEqual(sum(not r[4] for r in result),101)

    def test_mismatch(self):
        for k,v in [('portfolio_date','2026-06-30'),('cover_rows',1118),('cover_value_literal',1119)]:
            with self.assertRaises(ValueError):
                cover(dict(self.proof,**{k:v}),self.rows,self.reverse)

    def test_missing_unflagged(self):
        with self.assertRaises(ValueError):
            cover(self.proof,self.rows[:-1],self.reverse)

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            cover(self.proof,self.rows+[self.rows[0]],self.reverse)

    def test_reverse_drift(self):
        self.reverse[-1][4]='changed'
        with self.assertRaises(ValueError):
            cover(self.proof,self.rows,self.reverse)

    def test_amount(self):
        self.rows[1][8]=1000
        with self.assertRaises(ValueError):
            cover(self.proof,self.rows,self.reverse)

    def test_coverage(self):
        partition(range(293),range(17),range(17,65),range(65,293))
        with self.assertRaises(ValueError):
            partition(range(293),range(17),range(17,65),range(64,292))

    def test_sentinel(self):
        h=dict(cusip='000000000')
        self.assertEqual(identifier(h,None,'unmatched_share_review'),'sentinel_cusip')
        with self.assertRaises(ValueError):
            identifier(h,'pin','other_candidate')

    def test_priority(self):
        self.assertEqual(triage(['different_class','different_issuer']),'class_review')
        self.assertEqual(triage(['different_issuer']),'issuer_label_review')

    def test_option_text(self):
        for name in ('PUT','Calls','Fund PUT','Issuer CALL ADDED','OPTION'):
            self.assertTrue(option_review({'class':name,'share_type':'SH','put_call':''}))
        for name in ('COM','CALLABLE','PUTNAM'):
            self.assertFalse(option_review({'class':name,'share_type':'SH','put_call':''}))
        self.assertFalse(option_review({'class':'PUT','share_type':'SH','put_call':'Put'}))
