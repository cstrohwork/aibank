from collections import Counter
import json
import os
from pathlib import Path
import unittest

from scripts.prepare_ownership_firm_holdmap_scope78 import bind, exact, finish, HRT, GWK


class HoldMap(unittest.TestCase):
    def test_coincident_reasons(self):
        d = {}
        for reason in ['instrument_review','filing_value']:
            bind(d,(HRT,1686),'cusip:500767272','abc',reason)
        self.assertEqual(len(d),1)
        self.assertEqual(d[HRT,1686][2],{'instrument_review','filing_value'})

    def test_collision(self):
        d = {}
        bind(d,('a',2),'s','h','x')
        for sec,pin,why in [('s','h','x'),('t','h','y'),('s','i','y')]:
            with self.assertRaises(ValueError):
                bind(d,('a',2),sec,pin,why)

    def test_nonlocal_dependency(self):
        r = dict(n=300,direct=0,reasons={'filing_value':1},hits={'filing_value':{2}})
        result = finish(r,dict(rows=300,direct=0,reporter_exposure=3,status='reporter_dependency'))
        self.assertTrue(result['before_paging'])
        self.assertEqual(result['pages_with_hits']['filing_value'],[2])
        self.assertEqual(result['reasons']['reporter_exposure'],3)

    def test_truncation(self):
        with self.assertRaises(ValueError):
            finish(dict(n=1,direct=0),dict(rows=2,direct=0))

    def test_literal_zero(self):
        row = ['cusip:674599162','X','cik:1','Y','1','0',GWK,856,'2026-11-10',
               'url','2026-09-30','original']
        h = dict(cusip='674599162',share_type='SH',put_call='',shares='1',value_usd=0)
        ref = dict(cik='1',filed_as_of='2026-11-10',source='url')
        exact(row,h,ref)
        for i,x in [(0,'cusip:1'),(4,'1000'),(5,'1'),(8,'2026-11-11'),(11,'replace')]:
            with self.assertRaises(ValueError):
                exact(row[:i]+[x]+row[i+1:],h,ref)

    @unittest.skipUnless(os.getenv('HOLDMAP78'),'private output required')
    def test_actual_coverage(self):
        root = Path(os.environ['HOLDMAP78'])
        keys, flagged, positions = set(), Counter(), set()
        routes = json.loads((root/'routes.json').read_bytes())
        with (root/'holds.jsonl').open() as f:
            for a,j,c,s,pin,reasons,loc,rev,why in map(json.loads,f):
                self.assertNotIn((a,j),keys)
                keys.add((a,j))
                self.assertEqual('valuation_flag' in reasons,why is not None)
                flagged[why] += 1
                for axis,k,(page,slot) in [('reporter_id',c,loc),('security_id',s,rev)]:
                    v = routes[axis][k]
                    self.assertLess(page*137+slot,v['rows'])
                    self.assertNotIn((k,page,slot),positions)
                    positions.add((k,page,slot))
                    for reason in reasons:
                        self.assertIn(page,v['pages_with_hits'][reason])
        self.assertEqual(flagged,{'low_1000':128932,'high_1000':2,None:1218})
        with (root/'originals.jsonl').open() as f:
            exact_keys = {(a,j) for a,j,*_ in map(json.loads,f)}
        with (root/'outside.jsonl').open() as f:
            absent = {(a,j) for a,j,*_ in map(json.loads,f)}
        self.assertFalse(absent & (keys | exact_keys))
        self.assertEqual(exact_keys | absent,{(a,j) for a,n in [(HRT,4698),(GWK,1388)]
                                             for j in range(1,n+1)})
        self.assertTrue({k for k in exact_keys if k[0]==HRT} <= keys)
