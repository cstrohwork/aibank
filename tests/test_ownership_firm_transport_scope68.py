import sys
import tempfile
import unittest
from pathlib import Path
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import prepare_ownership_firm_transport_scope68 as t


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.row = ['cusip:49271V100','test','cik:0000000001','firm','5','18',
                    'fixture',7,'2026-10-15','fixture',t.seal.PERIOD,'add'] + [None]*4
        self.raw = t.seal.line(self.row)
        self.pending = t.index([self.row])
        self.reporters = {self.row[2]}

    def test_hold_exact_once(self):
        self.assertTrue(t.exclude(self.row,self.raw,self.pending,self.reporters))
        self.assertFalse(self.pending)
        with self.assertRaises(ValueError):
            t.exclude(self.row,self.raw,self.pending,self.reporters)

    def test_no_economic_or_date_drift(self):
        for i in [0,4,5,6,7,8,11,12,14,15]:
            changed = self.row.copy()
            changed[i] = 'changed'
            with self.assertRaises(ValueError):
                t.exclude(changed,t.seal.line(changed),self.pending.copy(),self.reporters)

    def test_duplicate_key(self):
        with self.assertRaises(ValueError):
            t.index([self.row,self.row])

    def test_other_reporter_retained(self):
        self.assertFalse(t.exclude(self.row,self.raw,self.pending,set()))
        self.assertEqual(len(self.pending),1)

    def test_ineligible_hold(self):
        for i in (10,11,12,13,14,15):
            changed = self.row.copy()
            changed[i] = 'changed'
            with self.assertRaises(ValueError):
                t.index([changed])

    def test_immutable_pin(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory)/'file'
            h = t.write(p,b'original')
            with self.assertRaises(FileExistsError):
                t.write(p,b'replacement')
            self.assertEqual(t.read(p,h),b'original')
            with self.assertRaises(ValueError):
                t.read(p,'wrong')

    def test_touched_reporter_requires_explicit_empty(self):
        axis, key = 'reporter_id', self.row[2]
        old = {axis:{key:[[1,None,'old']]}}
        new = {axis:{key:t.logical.Route(axis,key)}}
        changed = t.reconcile(old,new,{axis:Counter({key:1})})
        self.assertEqual(changed[axis],1)
        t.logical.compare({'pages':old},axis,key,[[[],False]])
        with self.assertRaises(ValueError):
            t.logical.compare({'pages':old},axis,key,[])

    def test_unaffected_route_must_match(self):
        axis, key = 'security_id', self.row[0]
        old = {axis:{key:[[0,None,'bad']]}}
        with self.assertRaises(ValueError):
            t.reconcile(old,{axis:{key:t.logical.Route(axis,key)}},{axis:Counter()})

    def test_route_delta_exact(self):
        axis, key = 'security_id', self.row[0]
        with self.assertRaises(ValueError):
            t.reconcile({axis:{key:[[2,None,'old']]}},{axis:{key:t.logical.Route(axis,key)}},
                        {axis:Counter({key:1})})

    def test_physical_terminal_and_missing_page(self):
        block = [self.row+['review_only']]
        plan = [dict(counts=[1,1,0], pages=t.frames(0,block))]
        t.physical.compare(plan,0,[[1,1,0],block,[]])
        with self.assertRaises(ValueError):
            t.physical.compare(plan,0,[[1,1,0],block])

    def test_boundary_reflow(self):
        axis, key = 'reporter_id', self.row[2]
        r = t.logical.Route(axis,key)
        for n in range(1,139):
            row = self.row.copy()
            row[7] = n
            if n != 2:
                item = t.logical.project(row)
                r.add(item,t.seal.line(item))
        old = {axis:{key:[[137,None,'old'],[1,None,'tail']]}}
        t.reconcile(old,{axis:{key:r}},{axis:Counter({key:1})})
        self.assertEqual([f[0] for f in old[axis][key]],[137])
        self.assertEqual(old[axis][key][0][1][-1],138)
