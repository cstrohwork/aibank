import unittest
from scripts.prepare_ownership_firm_revision_units_scope73 import classify, history, lineage, match


def holding(c='123456789', **kw):
    return dict(dict(cusip=c, issuer='A', shares='4', value_usd=20,
                     share_type='SH', put_call='', **{'class':'COM'}), **kw)


def doc(i, rev, *lines):
    return dict(accession=str(i), revision=rev, filing_date=f'2026-11-0{i}',
                holdings=lines, cik='1', manager_name='M', source='S')


class TestRevision(unittest.TestCase):
    def setUp(self):
        self.h = holding()
        self.d = doc(1, 'original', self.h)
        self.r = ['cusip:123456789','A','cik:1','M','4','20','1',1,
                  '2026-11-01','S','2026-09-30','original'] + [None]*4

    def test_add_preserves(self):
        _, events, keys = history([self.d, doc(2,'add',holding('987654321'))])
        self.assertEqual(keys, {('1',1),('2',1)})
        self.assertEqual(events[-1]['event'], 'new_key')

    def test_add_overlap(self):
        with self.assertRaises(ValueError):
            history([self.d, doc(2,'add',holding(shares='5'))])

    def test_removal(self):
        _, events, keys = history([self.d, doc(2,'replace',holding('987654321'))])
        self.assertEqual(keys, {('2',1)})
        self.assertEqual(events[1]['event'], 'removed_key')

    def test_conflict_survives_unchanged(self):
        b = holding(issuer='B')
        _, events, _ = history([self.d,doc(2,'replace',b),doc(3,'replace',b)])
        self.assertEqual(events[-1]['event'], 'unchanged')
        self.assertEqual(lineage(events)['3',1], [('2','identity_change_hold')])

    def test_multiline(self):
        _, events, _ = history([doc(1,'original',self.h,self.h), doc(2,'replace',self.h)])
        self.assertEqual(events[-1]['event'], 'multiple_lines_hold')
        self.assertEqual(len(lineage(events)['2',1]), 2)

    def test_no_ordinal_pairing(self):
        b = holding('987654321')
        _, events, _ = history([doc(1,'original',self.h,b),doc(2,'replace',b,self.h)])
        self.assertEqual(events[2]['after'], [('2',2)])
        self.assertEqual(events[2]['event'], 'unchanged')

    def test_labels(self):
        for h, label in [(holding(value_usd=21),'amount_changed'),
                         (holding(shares='5'),'quantity_changed'),
                         (holding(**{'class':'A'}),'identity_change_hold'),
                         (holding(put_call='Put'),'identity_change_hold')]:
            self.assertEqual(classify([self.h],[h],'replace'), label)

    def test_bad_order(self):
        for chain in [[doc(1,'replace',self.h)], [self.d,doc(1,'replace',self.h)],
                      [self.d,doc(2,'original',self.h)]]:
            with self.assertRaises(ValueError):
                history(chain)

    def test_tuple(self):
        match(self.d, self.h, self.r)
        for i in (0,2,3,4,5,6,8,9,10,11,12,13,14,15):
            r = self.r.copy()
            r[i] = '99'
            with self.assertRaises(ValueError):
                match(self.d, self.h, r)

    def test_option(self):
        with self.assertRaises(ValueError):
            match(self.d, holding(put_call='Call'), self.r)
