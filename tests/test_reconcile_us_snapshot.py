import unittest
from scripts.reconcile_us_snapshot import resolve


class Amendments(unittest.TestCase):
    def test_replacement_and_add(self):
        rows=[('a','01',None,'original'),('b','02',None,'add'),('c','03',None,'replace'),('d','04',None,'add')]
        self.assertEqual(resolve(rows[::-1]),dict(a='superseded',b='superseded',c='effective',d='effective'))

    def test_holds(self):
        for kind,reason in [('add','missing_baseline'),('unknown','unknown_revision')]:
            self.assertEqual(resolve([('a','01',None,kind)]),{'a':reason})
        for kind,day,reason in [('replace','01','ambiguous_order'),('original','02','competing_originals')]:
            self.assertEqual(set(resolve([('a','01',None,'original'),('b',day,None,kind)]).values()),{reason})

    def test_same_day(self):
        self.assertEqual(resolve([('a','01',10,'replace'),('b','01',2,'original')]),dict(a='effective',b='superseded'))
