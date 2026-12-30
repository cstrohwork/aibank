import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts import prepare_ownership_firm_bulk_scope63 as b


class TestTransport(unittest.TestCase):
    def test_quoting(self):
        rows = [["A';DROP TABLE positions;--", 'B/*', "O’Malley\n"],
                ["0.000000000000", "0000002230", None], ['', 'NULL', 0]]
        blocks = list(b.batches('filing_revision', rows))
        self.assertEqual(len(blocks), 1)
        self.assertTrue(sqlite3.complete_statement(blocks[0].decode()))
        self.assertEqual(list(b.parse('filing_revision', blocks[0])), rows)

    def test_byte_budget(self):
        rows = [['é'*8, 'x', None]] * 15
        blocks = list(b.batches('filing_revision', rows, 100))
        self.assertGreater(len(blocks), 1)
        self.assertTrue(all(len(block) <= 100 for block in blocks))
        self.assertEqual([r for x in blocks for r in b.parse('filing_revision', x)], rows)
        with self.assertRaises(ValueError):
            list(b.batches('filing_revision', rows, 44))

    def test_closed_types(self):
        for bad in (True, 2**63, -1, 1.25, 'x\0y'):
            with self.assertRaises(ValueError):
                b.literal(bad)

    def test_trailing_sql(self):
        block = next(b.batches('filing_revision', [['a', 'original', 'review_only']]))
        for altered in (block[:-1], block*2, block.replace(b'INSERT', b'REPLACE'),
                        block.replace(b"'a'", b'1+2')):
            with self.assertRaises(ValueError):
                list(b.parse('filing_revision', altered))

    def test_corrupt(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            meta = b.emit(root, 'position_disclosure', [])
            self.assertEqual(list(b.reopen(root, 'position_disclosure', meta)), [])
            meta['sha256_gz'] = '0'*64
            with self.assertRaises(ValueError):
                list(b.reopen(root, 'position_disclosure', meta))

    def test_rejoin(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            row = ['s', 'x', 'r', 'y', '1.0', '2.0', 'a', 1, 'd', 'url', 'p']
            clock = ['first', None, 'accepted', 'digest']
            files = {t: b.emit(root, t, rows) for t, rows in [
                ('filing_revision', [['a', 'replace', 'review_only']]),
                ('positions', [row]), ('position_disclosure', [['a', 1]+clock])]}
            pin = b.sha256(b.line(row+['replace']+clock)).hexdigest()
            part = dict(rows=1, clocked=1, sha256_plain=pin)
            self.assertEqual(b.recover(root, files, part), pin)
            with self.assertRaises(ValueError):
                b.recover(root, files, dict(part, sha256_plain='stale'))

    def test_mixed_pin(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'receipt.json').write_text('{"domain":"fund"}')
            with self.assertRaises(ValueError):
                b.main(root, root/'out')
            self.assertFalse((root/'out').exists())
