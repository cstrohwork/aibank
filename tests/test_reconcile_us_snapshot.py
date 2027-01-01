import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import index_us_ownership_snapshot
from scripts.reconcile_us_snapshot import load_quarantine, resolve, stage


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


class Quarantine(unittest.TestCase):
    held = '0000000002-26-000001'
    allowed = '0000000001-26-000001'
    eagle = '0000850027-26-000030'

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / 'quarantine.json'
        self.generation = ('fund', 'test-tag', '2026-09-30', 'asset-pin')
        archive = b'pinned archive bytes'
        (self.root / (self.held + '.json.gz')).write_bytes(archive)
        self.entry = dict(
            accession=self.held, reason='unit_unresolved', published_rows=4,
            archive_sha256=hashlib.sha256(archive).hexdigest(),
        )
        self.ledger = dict(schema_version=1, domain='fund', tag='test-tag',
                           period='2026-09-30', source_sha256='asset-pin', filings=[self.entry])
        self.current = {
            self.held: ('series:S000000002', '2026-11-01', 'held-source', 4),
            self.allowed: ('series:S000000001', '2026-11-01', 'allowed-source', 4),
            self.eagle: ('series:S000000003', '2026-11-01', 'eagle-source', 4),
        }
        self.metadata = {a: (*row[:3], 'original') for a, row in self.current.items()}

    def write_ledger(self, ledger):
        raw = json.dumps(ledger).encode()
        self.path.write_bytes(raw)
        return hashlib.sha256(raw).hexdigest()

    def load(self, pin):
        return load_quarantine(self.path, pin, self.root, self.generation, self.current, self.metadata)

    def test_quarantine_rejects_changed_pins_and_scope(self):
        self.write_ledger(self.ledger)
        with self.assertRaisesRegex(ValueError, 'ledger digest'):
            self.load('incorrect')
        for key, value in (('domain', 'firm'), ('tag', 'old'), ('period', '2026-06-30'),
                           ('source_sha256', 'old')):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'generation mismatch'):
                self.load(self.write_ledger(dict(self.ledger, **{key: value})))
        for entry, error in (
            (dict(self.entry, published_rows=3), 'row count'),
            (dict(self.entry, accession='0000000003-26-000001'), 'row count'),
            (dict(self.entry, archive_sha256='old'), 'archive digest'),
            (dict(self.entry, reason='made_up'), 'invalid or duplicate'),
        ):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                self.load(self.write_ledger(dict(self.ledger, filings=[entry])))
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            self.load(self.write_ledger(dict(self.ledger, filings=[self.entry, self.entry])))

    def test_quarantine_removes_only_held_accession_from_candidate(self):
        pilots = index_us_ownership_snapshot.PILOTS
        rows = []
        for accession, (reporter, day, url, count) in self.current.items():
            ordinals = (4, 6, 15, 25) if accession == self.eagle else range(1, count + 1)
            rows.extend(('fund', 'cusip:' + cusip, ticker, reporter, 'Fund', '1', '1', accession,
                         ordinal, day, url, '2026-09-30')
                        for (ticker, cusip), ordinal in zip(pilots.items(), ordinals, strict=True))
        manifest = dict(tag='test-tag', report_period='2026-09-30',
                        published={'fund': dict(position_rows=12, security_count=4,
                                                reporter_count=3, filing_count=3)},
                        assets={'ownership-fund.parquet': dict(rows=12, sha256='asset-pin')})
        folder = self.root / 'fund'
        index_us_ownership_snapshot.build(folder, 'fund', manifest, [rows])
        raw = sqlite3.connect(folder / 'fund.sqlite')
        self.addCleanup(raw.close)
        proof = dict(tag='test-tag', published_rows=12)
        with patch.dict(sys.modules, {'index_us_ownership_snapshot': index_us_ownership_snapshot}):
            stage(raw, folder, self.root, 'fund', self.current, dict.fromkeys(self.current, 'effective'),
                  self.metadata, proof, quarantine=self.load(self.write_ledger(self.ledger)))
        child = sqlite3.connect(folder / 'review.sqlite')
        self.addCleanup(child.close)
        self.assertEqual(child.execute('SELECT accession, count(*) FROM positions GROUP BY accession').fetchall(),
                         [(self.allowed, 4)])
        self.assertEqual(child.execute('SELECT disposition FROM filing_revision WHERE accession=?',
                                       (self.held,)).fetchone(), ('unit_unresolved',))
        self.assertEqual(raw.execute('SELECT count(*) FROM positions').fetchone(), (12,))
        self.assertEqual(proof['review_rows'], 4)
