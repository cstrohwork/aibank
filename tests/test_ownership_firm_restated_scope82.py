"""Run with RESTATED82 pointing at a fresh private output directory."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import os
import unittest

from scripts import prepare_ownership_firm_restated_scope82 as m


class Guards(unittest.TestCase):
    def test_check_digit(self):
        self.assertTrue(m.valid_cusip('037833100'))
        self.assertFalse(m.valid_cusip('037833101'))
        self.assertFalse(m.valid_cusip(''))

    def test_lineage(self):
        row = dict(issuer='X',title='COM',unit='SH',discretion='SOLE',manager='',
                   kind='share',votes=['5','0','0'],shares='5',value=10)
        for left,right,status in [([], [row], 'new'),([row],[], 'removed'),
                                  ([row],[row],'unchanged'),([row],[dict(row,value=11)],'amended'),
                                  ([row],[row,row],'unresolved'),
                                  ([row],[dict(row,title='A')],'unresolved')]:
            self.assertEqual(m.compare(left,right,set())[0],status)
        self.assertEqual(m.compare([row],[row],{'original_cover'}),('unresolved',['original_cover']))


@unittest.skipUnless(os.getenv('RESTATED82'),'private output')
class Source(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(os.environ['RESTATED82'])
        cls.root = root
        cls.reports = json.loads((root/'reports.json').read_bytes())
        cls.routes = json.loads((root/'routes.json').read_bytes())
        cls.lines = {(x['accession'],x['ordinal']):x for x in cls.read('ledger')}
        cls.keys = cls.read('keys')

    @classmethod
    def read(cls,name):
        return list(map(json.loads,(cls.root/(name+'.jsonl')).read_bytes().splitlines()))

    def test_replay(self):
        data = (self.root/'receipt.json').read_bytes()
        self.assertEqual(sha256(data).hexdigest(),'f8d09a5f7fcf3ad9cd7f0e481a38ec87a85996b5eb6a312192a9660625e74eab')
        for name,pin in json.loads(data)['files'].items():
            self.assertEqual(sha256((self.root/name).read_bytes()).hexdigest(),pin)
        self.assertEqual(len(self.lines),2001)

    def test_distinct_portfolios_same_day(self):
        early,late = [self.reports['0001914606-26-'+n] for n in ('000009','000010')]
        self.assertEqual(early['filed_as_of'],late['filed_as_of'])
        self.assertEqual((early['portfolio_date'],late['portfolio_date']),('2026-06-30','2026-09-30'))
        self.assertEqual(late['table_rows_less_cover'],-1)
        self.assertEqual(sum('amendment_cover' in k['reasons'] for k in self.keys),60)
        self.assertFalse(any(early['accession'] in e['members'] for e in self.read('events')))

    def test_after_hours(self):
        old,new = [self.reports['0001802533-26-'+n] for n in ('000005','000006')]
        self.assertEqual((old['sec_acceptance_header'],old['known_on']),('20261030180959','2026-11-02'))
        self.assertEqual((new['sec_acceptance_header'],new['known_on']),('20261103193743','2026-11-04'))
        self.assertEqual(old['table_value_less_cover'],-602662252)

    def test_clocks(self):
        events = self.read('events')
        self.assertEqual(Counter(e['status'] for e in events),dict(amended=359,new=80,removed=33,unresolved=733))
        for e in events:
            self.assertIsNone(e['trade_date'])
            self.assertIsNone(e['position_effective_date'])
            if e['reasons']:
                self.assertIsNone(e['first_public_filed_on'])
                self.assertIsNone(e['latest_public_update_on'])
            else:
                current = self.reports[e['observed']]['filed_as_of']
                original = self.reports[e['original']]['filed_as_of']
                self.assertEqual(e['first_public_filed_on'],current if e['status']=='new' else original)
                self.assertEqual(e['latest_public_update_on'],None if e['status']=='new' else current)

    def test_reciprocal_and_binding(self):
        self.assertEqual(len(self.keys),1059)
        seen = set()
        for x in self.keys:
            r = x['record']
            row = self.lines[r[6],r[7]]
            report = self.reports[r[6]]
            m.bind(r,row,report)
            with self.assertRaises(ValueError):
                m.bind(r[:8]+['2026-09-30']+r[9:],row,report)
            for k,(page,offset) in zip((r[0],r[2]),x['pages'],strict=True):
                gate = self.routes[k]
                self.assertNotIn((k,page,offset),seen)
                seen.add((k,page,offset))
                self.assertLess(137*page+offset,gate['prior']['rows'])
                if x['reasons'] or gate['prior']['status']=='hold':
                    self.assertEqual(gate['status'],'hold')
        self.assertEqual(sum(x['new_holds'] for x in self.routes.values()),2*620)
