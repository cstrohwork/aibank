import copy
import unittest

from scripts import prepare_ownership_firm_reciprocal_scope65 as p


class Reciprocal(unittest.TestCase):
    def setUp(self):
        self.s = 'cusip:49271V100'
        self.r = 'cik:0000001234'
        self.row = [self.s,'Example',self.r,'Firm','1.000','2.300','0000001234-26-000001',
                    1,'2026-11-03','example',p.seal.PERIOD,'original',None,None,None,None]
        self.rows = [self.row[:7] + [n] + self.row[8:] for n in range(1,p.WIDTH+2)]
        self.a = 'security_id'
        self.records = [dict(zip(p.FIELDS,p.project(r),strict=True)) for r in self.rows]
        self.stream = [[self.records[:-1], True], [self.records[-1:], False]]
        self.plan = self.build(self.rows)

    def build(self, rows, held=False):
        pages, _, _ = p.collect(((row,held) for row in rows), {self.r:0})
        return {'pages':pages}

    def check(self, stream):
        p.compare(self.plan,self.a,self.s,stream)

    def test_both_directions(self):
        self.check(self.stream)
        p.compare(self.plan,'reporter_id',self.r,self.stream)

    def test_exact_limit(self):
        self.plan = self.build(self.rows[:-1])
        self.check([[self.records[:-1],False]])

    def test_held_only_requires_actual_empty(self):
        self.plan = self.build([self.row], True)
        self.check([[[],False]])
        for bad in ([], [[[],True]], [[[],False],[[],False]], [[self.records[:1],False]]):
            with self.assertRaises(ValueError):
                self.check(bad)

    def test_wrong_route(self):
        with self.assertRaises(KeyError):
            p.compare(self.plan,self.a,self.r,self.stream)

    def test_duplicate_and_reorder(self):
        for rows in ([self.row,self.row], self.rows[::-1]):
            with self.assertRaises(ValueError):
                self.build(rows)

    def test_wrong_field(self):
        for name in p.FIELDS:
            stream = copy.deepcopy(self.stream)
            stream[0][0][0][name] = 'altered'
            with self.subTest(name=name), self.assertRaises((ValueError,TypeError)):
                self.check(stream)

    def test_missing_extra(self):
        for stream in (self.stream[:1],self.stream + [[[],False]]):
            with self.assertRaises(ValueError):
                self.check(stream)

    def test_wrong_flag(self):
        for flag in (False,1,None):
            with self.assertRaises(ValueError):
                self.check([[self.records[:-1],flag],self.stream[1]])

    def test_unsupported_clock_and_currency(self):
        self.assertEqual(p.project(self.row)[11:],(None,None,None,None))
        self.row[12:] = ['2026-11-03',None,'2026-11-03T16:00:00-05:00','digest']
        self.assertEqual(p.project(self.row)[11:],(None,*self.row[12:15]))

    def test_schema(self):
        self.records[0]['other'] = None
        with self.assertRaises(ValueError):
            self.check(self.stream)

    def test_bad_period(self):
        self.row[10] = '2026-06-30'
        with self.assertRaises(ValueError):
            p.project(self.row)

    def test_cross_range(self):
        second = self.row.copy()
        second[2] = 'cik:0000004567'
        pages, vectors, _ = p.collect([(self.row,False),(second,False)],{self.r:0,second[2]:2})
        self.assertEqual(vectors[self.s],[1,0,1])
        self.assertEqual(pages[self.a][self.s][0][0],2)
