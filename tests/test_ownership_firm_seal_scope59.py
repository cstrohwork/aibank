import unittest
from scripts import prepare_ownership_firm_seal_scope59 as seal


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.row = ('cusip:example', 'A, "B"', 'cik:0000000001', 'Name', '1.00', '2.00',
                    'a', 1, '2026-12-28', 'url', seal.PERIOD, 'original', *seal.NULLS)
        self.next = self.row[:7] + (3,) + self.row[8:]
        self.reference = list(seal.leaves([self.row, self.next]))

    def test_native_gaps(self):
        seal.compare([self.row, self.next], self.reference)

    def test_all_fields_bound(self):
        for i in range(16):
            with self.subTest(field=i), self.assertRaises(ValueError):
                alternate = list(self.row)
                alternate[i] = 2 if i == 7 else 'changed'
                seal.compare([tuple(alternate), self.next], self.reference)

    def test_missing_extra_replayed_or_reordered(self):
        for bad in ([], [self.row], [self.next, self.row], [self.row, self.row],
                    [self.row, self.next, self.next]):
            with self.assertRaises(ValueError):
                seal.compare(bad, self.reference)

    def test_clock_migration(self):
        clock = (self.row[8], None, '2026-12-28T09:43:33-05:00', 'f'*64)
        want = list(seal.leaves([self.row[:12]+clock, self.next]))
        with self.assertRaises(ValueError):
            seal.compare([self.row, self.next[:12]+clock], want)

    def test_no_fund_or_coerced_ordinal(self):
        for i, value in [(2,'series:S1'), (7,True), (7,'1'), (7,0), (10,'2026-06-30')]:
            row = list(self.row)
            row[i] = value
            with self.assertRaises(ValueError):
                list(seal.leaves([tuple(row)]))

    def test_no_split(self):
        rec = self.reference[0]
        self.assertEqual(list(seal.windows([rec,rec], 3)), [[rec],[rec]])
        with self.assertRaises(ValueError):
            list(seal.windows([rec], 1))

    def test_empty_reference(self):
        with self.assertRaises(ValueError):
            seal.compare([], [])

    def test_receipt_tampering(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as tmp:
            (Path(tmp)/'receipt.json').write_bytes(b'{}')
            with self.assertRaises(ValueError):
                seal.reference(Path(tmp), 'all')

    def test_hold_conflict(self):
        from unittest.mock import Mock
        db = Mock()
        db.execute.side_effect = [Mock(fetchall=lambda: [('firm', seal.PERIOD)]),
                                  [('a','original','effective')]]
        h = {('a',1):dict(disposition='manager_role',revision='original')}
        with self.assertRaisesRegex(ValueError, 'revision conflict'):
            list(seal.retained(db, h, []))
