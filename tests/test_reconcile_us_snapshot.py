import gzip
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import index_us_ownership_snapshot, reconcile_us_snapshot
from scripts.reconcile_us_snapshot import exclusion_plan, load_quarantine, resolve, stage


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
    eagle = reconcile_us_snapshot.EAGLE_ACCESSION

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'quarantine.json'
        self.period = '2026-09-30'
        self.review_pin = hashlib.sha256(b'Fixture reviewer receipt').hexdigest()
        self.source_pin = 'a' * 64
        self.archive_pins = {}
        for accession in (self.held, self.allowed, self.eagle):
            name = accession + '.json.gz'
            body = json.dumps({'accession': accession, 'report_date': self.period, 'holdings': [1, 2, 3, 4]})
            raw = gzip.compress(body.encode(), mtime=0)
            (self.root / name).write_bytes(raw)
            self.archive_pins[name] = hashlib.sha256(raw).hexdigest()

    def entry(self, accession):
        return dict(accession=accession, reason='unit_unresolved', published_rows=4,
                    archive_sha256=self.archive_pins[accession + '.json.gz'])

    def fixture(self, lane, *, additive=False):
        pilots = index_us_ownership_snapshot.PILOTS
        accessions = (self.held, self.allowed, self.eagle)
        generation = (lane, 'test-tag', self.period, self.source_pin)
        current = {}
        rows = []
        for index, accession in enumerate(accessions, 1):
            identity = 1 if additive and accession == self.eagle else index
            reporter = f'cik:{identity:010d}' if lane == 'firm' else f'series:S{identity:09d}'
            day, url = '2026-11-01', f'https://example.test/{accession}'
            current[accession] = (reporter, day, url, 4)
            ordinals = reconcile_us_snapshot.EAGLE_ORDINALS if accession == self.eagle else range(1, 5)
            rows.extend((lane, 'cusip:' + cusip, ticker, reporter, 'Reporter', '1', '1', accession,
                         ordinal, day, url, self.period)
                        for (ticker, cusip), ordinal in zip(pilots.items(), ordinals, strict=True))
        manifest = dict(tag='test-tag', report_period=self.period,
                        published={lane: dict(position_rows=12, security_count=4, reporter_count=2 if additive else 3, filing_count=3)},
                        assets={f'ownership-{lane}.parquet': dict(rows=12, sha256=self.source_pin)})
        folder = self.root / lane
        index_us_ownership_snapshot.build(folder, lane, manifest, [rows])
        source = folder / (lane + '.sqlite')
        db = sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True)
        self.addCleanup(db.close)
        metadata = {a: (*row[:3], 'original') for a, row in current.items()}
        if additive:
            metadata[self.eagle] = (*metadata[self.eagle][:3], 'add')
        return db, generation, current, metadata, hashlib.sha256(source.read_bytes()).hexdigest()

    def ledger(self, generation, candidate_pin, *accessions):
        return dict(schema_version=1, **dict(zip(('domain', 'tag', 'period', 'source_sha256'), generation)),
                    candidate_sha256=candidate_pin, review_evidence_sha256=self.review_pin,
                    filings=[self.entry(a) for a in accessions])

    def load(self, fixture, ledger, pin=None):
        _, generation, current, metadata, candidate_pin = fixture
        raw = json.dumps(ledger).encode()
        self.path.write_bytes(raw)
        pin = hashlib.sha256(raw).hexdigest() if pin is None else pin
        holds = load_quarantine(self.path, pin, self.root, generation, current, metadata,
                                candidate_pin=candidate_pin, review_pin=self.review_pin,
                                archive_pins=self.archive_pins)
        return holds, pin

    def test_quarantine_rejects_changed_pins_and_scope(self):
        fixture = self.fixture('fund')
        ledger = self.ledger(fixture[1], fixture[4], self.held)
        with self.assertRaisesRegex(ValueError, 'ledger digest'):
            self.load(fixture, ledger, 'incorrect')
        for key, value in (('domain', 'firm'), ('tag', 'old'), ('period', '2026-06-30'),
                           ('source_sha256', 'old'), ('candidate_sha256', 'old-ledger'),
                           ('review_evidence_sha256', 'unreviewed')):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'mismatch'):
                self.load(fixture, dict(ledger, **{key: value}))
        for entries, error in (
            ([dict(self.entry(self.held), published_rows=3)], 'row count'),
            ([dict(self.entry(self.held), accession='0000000003-26-000001')], 'row count'),
            ([dict(self.entry(self.held), archive_sha256='old')], 'archive digest'),
            ([self.entry(self.held), self.entry(self.held)], 'duplicate'),
        ):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                self.load(fixture, dict(ledger, filings=entries))
        raw = gzip.compress(b'new archive bytes', mtime=0)
        (self.root / (self.held + '.json.gz')).write_bytes(raw)
        entry = dict(self.entry(self.held), archive_sha256=hashlib.sha256(raw).hexdigest())
        with self.assertRaisesRegex(ValueError, 'archive digest'):
            self.load(fixture, dict(ledger, filings=[entry]))

    def run_stage(self, fixture, states, name, ledger, *, chains=()):
        source, generation, current, metadata, candidate_pin = fixture
        folder = self.root / name
        folder.mkdir()
        holds, pin = self.load(fixture, ledger)
        proof = dict(tag='test-tag', published_rows=12,
                     quarantine=dict(ledger_sha256=pin, review_evidence_sha256=self.review_pin))
        with patch.dict(sys.modules, {'index_us_ownership_snapshot': index_us_ownership_snapshot}):
            stage(source, folder, self.root, generation[0], current, states, metadata, proof,
                  candidate_pin=candidate_pin, archive_pins=self.archive_pins, chains=chains, quarantine=holds)
        child = sqlite3.connect(folder / 'review.sqlite')
        self.addCleanup(child.close)
        self.assertEqual(child.execute('SELECT review_id FROM generation').fetchone(), (proof['review_id'],))
        self.assertEqual(child.execute('SELECT accession,count(*) FROM positions GROUP BY accession').fetchall(),
                         [(self.allowed, 4)])
        self.assertEqual(source.execute('SELECT count(*) FROM positions').fetchone(), (12,))
        self.assertEqual(proof['review_rows'], 4)
        return child, proof

    def test_fund_union_preserves_eagle_overlap_and_ledger_identity(self):
        fixture = self.fixture('fund')
        states = dict.fromkeys(fixture[2], 'effective')
        states[self.held] = 'registrant_conflict'
        ledger = self.ledger(fixture[1], fixture[4], self.held, self.eagle)
        child, proof = self.run_stage(fixture, states, 'fund-review', ledger)
        self.assertEqual(proof['exclusion_counts'], dict(
            prior_whole_only_rows=0, ledger_whole_only_rows=4, prior_ledger_overlap_rows=4, dependency_only_rows=0,
            eagle_whole_overlap_rows=4, eagle_only_rows=0, total_disjoint_rows=8,
        ))
        self.assertEqual(child.execute('SELECT reason FROM filing_exclusion_reason WHERE accession=? ORDER BY reason',
                                       (self.held,)).fetchall(), [('registrant_conflict',), ('unit_unresolved',)])
        alternate = self.ledger(fixture[1], fixture[4], self.held)
        _, next_proof = self.run_stage(fixture, states, 'fund-alternate', alternate)
        self.assertEqual(next_proof['exclusion_counts']['eagle_only_rows'], 4)
        self.assertEqual(next_proof['exclusion_counts']['total_disjoint_rows'], 8)
        self.assertNotEqual(next_proof['review_id'], proof['review_id'])

    def test_firm_union_preserves_role_revision_and_metadata_reasons(self):
        fixture = self.fixture('firm')
        states = dict.fromkeys(fixture[2], 'effective')
        states[self.held] = 'ambiguous_order'
        meta = fixture[3][self.held]
        fixture[3][self.held] = (meta[0], '2026-11-02', *meta[2:])
        ledger = self.ledger(fixture[1], fixture[4], self.held, self.eagle)
        with patch.object(reconcile_us_snapshot, 'firm_role_holds', return_value=({self.held}, 'firm-role-pin')):
            child, proof = self.run_stage(fixture, states, 'firm-review', ledger)
        self.assertEqual(proof['exclusion_counts'], dict(
            prior_whole_only_rows=0, ledger_whole_only_rows=4, prior_ledger_overlap_rows=4, dependency_only_rows=0,
            eagle_whole_overlap_rows=0, eagle_only_rows=0, total_disjoint_rows=8,
        ))
        self.assertEqual(child.execute('SELECT reason FROM filing_exclusion_reason WHERE accession=? ORDER BY reason',
                                       (self.held,)).fetchall(),
                         [('ambiguous_order',), ('manager_role',), ('metadata_conflict',), ('unit_unresolved',)])


    def test_firm_stage_holds_addition_when_its_original_is_quarantined(self):
        fixture = self.fixture('firm', additive=True)
        chain = [(self.held, '2026-11-01', None, 'original'), (self.eagle, '2026-11-02', None, 'add')]
        states = {**resolve(chain), self.allowed: 'effective'}
        ledger = self.ledger(fixture[1], fixture[4], self.held)
        with patch.object(reconcile_us_snapshot, 'firm_role_holds', return_value=(set(), 'firm-role-pin')):
            child, proof = self.run_stage(fixture, states, 'firm-addition', ledger, chains=[chain])
        self.assertEqual(proof['exclusion_counts']['dependency_only_rows'], 4)
        self.assertEqual(proof['exclusion_counts']['total_disjoint_rows'], 8)
        self.assertEqual(child.execute('SELECT reason FROM filing_exclusion_reason WHERE accession=?',
                                       (self.eagle,)).fetchall(), [('incomplete_additive_baseline',)])

    def test_held_addition_breaks_later_dependencies_but_replacement_resets(self):
        def plan(kinds):
            chain = [(str(i), f'2026-11-{i + 1:02d}', None, kind) for i, kind in enumerate(kinds)]
            current = {a: ('cik:1', day, 'source', 1) for a, day, *_ in chain}
            metadata = {a: (*current[a][:3], kind) for a, _day, _stamp, kind in chain}
            return exclusion_plan(current, resolve(chain), metadata, set(),
                                  {'1': 'unit_unresolved'}, 0, [chain])

        reasons, counts = plan(['original', 'add', 'add', 'add'])
        self.assertEqual(reasons['2'], {'incomplete_additive_baseline'})
        self.assertEqual(reasons['3'], {'incomplete_additive_baseline'})
        self.assertEqual(counts['dependency_only_rows'], 2)
        self.assertNotIn('0', reasons)
        reasons, counts = plan(['original', 'add', 'add', 'replace', 'add'])
        self.assertNotIn('3', reasons)
        self.assertNotIn('4', reasons)
        self.assertEqual(counts['dependency_only_rows'], 0)
