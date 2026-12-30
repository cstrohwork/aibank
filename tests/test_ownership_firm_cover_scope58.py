"""Offline scope58 regressions. Native fixtures stay in private handoff."""
from collections import Counter
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import prepare_ownership_firm_cover_scope58 as m


class Rules(unittest.TestCase):
    def test_bad_check_digit(self):
        self.assertIsNone(m.identifier('49271V101'))
        self.assertEqual(m.identifier('49271V100'), 'cusip:49271V100')

    def test_identity_before_value(self):
        row = dict(issuer='A', shares='2', value_usd=5, votes=[2,0,0])
        row['class'] = 'A'
        self.assertEqual(m.event(row,dict(row,**{'class':'B','value_usd':9})), 'attribute_conflict')
        self.assertEqual(m.event(row,dict(row,value_usd=9)), 'amended')
        self.assertEqual(m.event(row,dict(row,votes=[0,0,2])), 'votes_changed')
        self.assertEqual(m.event(row,row), 'unchanged')

    def test_presence(self):
        self.assertEqual(m.event(None,{'shares':'2'}), 'new_in_table')
        self.assertEqual(m.event({'shares':'2'},None), 'removed_from_table')


@unittest.skipUnless((ROOT/'input/previous.json').exists(), 'private fixture required')
class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)/'input'
        shutil.copytree(ROOT/'input',cls.root)
        cls.out = Path(tmp.name)/'result'
        m.build(cls.root, cls.out)

    def rows(self, key):
        return list(map(json.loads,(self.out/(key+'.jsonl')).read_bytes().splitlines()))

    def test_coverage(self):
        r = json.loads((self.out/'receipt.json').read_text())
        self.assertEqual((r['native'],r['review'],sum(r['exclusions'].values()),r['admissions']),
                         (993,336,657,0))
        self.assertEqual(r['pilots'],dict(KDP=0,NVDA=3,AAPL=3,SPGI=0))
        self.assertEqual(r['hashes']['by_reporter'],
                         '2fb20451acd0b10463b15de057684e2a475daa48f3942340cc31a099badffb72')

    def test_roles(self):
        items = [r for r in self.rows('lineage') if r['exception'] is None]
        self.assertEqual(Counter(r['event'] for r in items), {'unchanged':276,'amended':60})
        for r in items:
            self.assertFalse(r['restatement']['put_call'])
            self.assertIsNotNone(r['restatement']['security_id'])
            self.assertIsNone(r['trade_date'])
            self.assertIsNone(r['position_effective'])
            self.assertEqual(r['latest_position_update_candidate'] is not None,r['event']=='amended')

    def test_order(self):
        f = self.rows('filings')
        for a,b in zip(f[::2],f[1::2],strict=True):
            self.assertEqual(a['public'],b['public'])
            self.assertEqual((a['order_only'],b['order_only']),('superseded','effective'))
            self.assertEqual(a['without_acceptance'],'ambiguous_order')
            self.assertLess(a['accepted'],b['accepted'])
            self.assertEqual((b['cover_rows'],b['cover_usd']),(b['table_rows'],b['table_usd']))
            self.assertNotEqual((a['cover_rows'],a['cover_usd']),(a['table_rows'],a['table_usd']))

    def test_exclusions(self):
        rows = self.rows('lineage')
        self.assertEqual(sum(r['event']=='removed_from_table' for r in rows),195)
        self.assertEqual(sum(r['exception']=='new_in_table' for r in rows),6)
        self.assertFalse(any(r['first_public_candidate'] for r in rows if r['exception']))

    def test_rollback(self):
        self.assertCountEqual(self.rows('rollback'), [
            [r['accession'],r['source_row'],m.sha(json.dumps(r,sort_keys=True).encode())]
            for r in self.rows('by_security')])

    def test_immutable(self):
        with self.assertRaisesRegex(ValueError,'immutable'):
            m.build(self.root,self.out)

    def test_tamper(self):
        path = next(self.root.glob('*.txt.gz'))
        data = path.read_bytes()
        self.addCleanup(path.write_bytes,data)
        path.write_bytes(data[:-1])
        with self.assertRaisesRegex(ValueError,'member pin'):
            m.build(self.root,self.out.parent/'bad')
