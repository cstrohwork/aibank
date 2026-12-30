import unittest
from collections import Counter
from scripts import prepare_ownership_firm_partition_scope61 as p


class PartitionTests(unittest.TestCase):
    def setUp(self):
        self.row = ('cusip:037833100','name','cik:0000000001','manager','1','2',
                    'a',1,'2026-11-12','url',p.seal.PERIOD)
        self.item = self.row + ('original',) + p.seal.NULLS

    def test_routing(self):
        for counts in ([1,4,0,3], [0,0,0,0], [3,1,5,7], [0,8,0,0]):
            pieces = [[(i,j) for j in range(n)] for i,n in enumerate(counts)]
            for offset in range(20):
                for limit in (1,3,9,20):
                    actual = [x for i,s,n in p.plan(counts,offset,limit)
                              for x in pieces[i][s:s+n]]
                    self.assertEqual(actual, sum(pieces,[])[offset:offset+limit])

    def test_bad_page(self):
        for args in (([1]*3,0,1),([0]*4,-1,1),([0]*4,0,False),([2,-1,1,1],0,1)):
            with self.assertRaises(ValueError):
                list(p.plan(*args))

    def test_skew(self):
        for j in range(10):
            assignment = list(p.ranges({i:1000 if i==j else 1 for i in range(10)}))
            self.assertEqual([i for i,_ in assignment],list(range(10)))
            parts = [i for _,i in assignment]
            self.assertEqual(sorted(parts),parts)
            self.assertEqual(set(parts),set(range(4)))

    def test_domain_and_ordinal(self):
        for row in [('fund',*self.row), ('firm',*self.row[:-1],'2026-06-30'),
                    ('firm',*self.row[:7],True,*self.row[8:])]:
            with self.assertRaises(ValueError):
                list(p.normalize([row],{}, {}, {'a':'original'},Counter()))

    def test_hold(self):
        held = {('a',1):{'market_security':self.row[0],'disposition':'manager_role'}}
        counts = Counter()
        self.assertEqual(list(p.normalize([('firm',*self.row)],held,{}, {},counts)),[])
        self.assertEqual(counts,{'manager_role':1})
        self.assertEqual(held,{})

    def test_prior_and_rollback(self):
        leaf = list(p.seal.leaves([self.item]))
        self.assertFalse(p.check_group([self.item],leaf,[self.item]))
        drift = ('cusip:49271V100',*self.item[1:])
        with self.assertRaises(ValueError):
            p.check_group([drift],leaf,[self.item])
        with self.assertRaises(ValueError):
            p.check_group([self.item],leaf,[drift])
        with self.assertRaises(ValueError):
            p.check_group([self.item,self.item],leaf,[self.item])

    def test_no_clock_borrow(self):
        rows = [('firm',*self.row)]
        clocks = {('a',2):self.item}
        self.assertEqual(list(p.normalize(rows,{},clocks,{'a':'original'},Counter())),[self.item])
        self.assertIn(('a',2),clocks)
        with self.assertRaises(ValueError):
            list(p.normalize(rows,{}, {('a',1):('bad',*self.item[1:])},
                             {'a':'original'},Counter()))
