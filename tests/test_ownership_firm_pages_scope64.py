import unittest
from collections import Counter
from unittest.mock import patch
from scripts import prepare_ownership_firm_pages_scope64 as m


def row(n):
    return ('cusip:TEST', 'A, "B"', 'cik:0000000001', 'F', '1.00', '9.00',
            'test', n, '2026-11-02', 'source', '2026-09-30', 'original', None, None, None, None)


class Pages(unittest.TestCase):
    def setUp(self):
        self.rows = [row(i) for i in (1, 2)]
        self.leaf, = m.seal.leaves(self.rows)
        self.export = [[2, 1, 0], *[[list(r)+['review_only']] for r in self.rows], []]
        self.frames = [m.frame(0, i, None if not i else m.cursor(self.rows[i-1]), page)
                       for i, page in enumerate(self.export[1:])]
        self.plan = [dict(counts=[2, 1, 0], pages=self.frames)]

    def test_round_trip(self):
        with patch.object(m, 'LIMIT', 1):
            data = m.audited(self.rows, {'test': self.leaf}, {}, Counter())
            m.compare(self.plan, 0, [[2,1,0], *m.pages(data)])

    def test_mutation(self):
        for i, wrong in enumerate(['bad']*17):
            with self.subTest(column=i), self.assertRaises(ValueError):
                old = self.export[1][0]
                modified = old[:i]+[wrong]+old[i+1:]
                m.compare(self.plan, 0, [self.export[0], [modified], *self.export[2:]])

    def test_range_replay(self):
        with self.assertRaises(ValueError):
            m.compare(self.plan*2, 1, self.export)

    def test_orphan_counts(self):
        for c in ([2, 2, 0], [2, 1, 1], [3, 1, 0]):
            with self.assertRaises(ValueError):
                m.compare(self.plan, 0, [c, *self.export[1:]])

    def test_missing_or_extra_page(self):
        for stream in (self.export[:-1], self.export+[[]], self.export[:1]+self.export[2:]):
            with self.assertRaises(ValueError):
                m.compare(self.plan, 0, stream)

    def test_repeated_page(self):
        self.export[2] = self.export[1]
        with self.assertRaises(ValueError):
            m.compare(self.plan, 0, self.export)

    def test_held_or_unsorted(self):
        for rows, holds in [(self.rows, {('test', 1)}), (self.rows[::-1], set())]:
            with self.assertRaisesRegex(ValueError, 'hold or order'):
                list(m.audited(rows, {'test': self.leaf}, holds, Counter()))

    def test_changed_source(self):
        with self.assertRaisesRegex(ValueError, 'accession seal'):
            list(m.audited([row(1), row(3)], {'test': self.leaf}, {}, Counter()))

    def test_cursor_collision(self):
        self.frames[1]['after'][3] = 9
        with self.assertRaises(ValueError):
            m.compare(self.plan, 0, self.export)

    def test_short_and_empty(self):
        self.assertEqual(list(m.pages([])), [[]])
        self.assertEqual(list(m.pages(self.rows)), [self.rows, []])
