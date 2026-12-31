from collections import Counter,defaultdict
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import unittest

from scripts.prepare_ownership_firm_routeguards_scope81 import digest,seal,preflight,TAG


class Guard(unittest.TestCase):
    def test_exact_multiset(self):
        a = ['cusip:037833100','Issuer','cik:0000000001','Name','1.00','2.00',
             'example',1,'2026-11-02','example','2026-09-30']
        b = list(a)
        b[7] = 2
        keys = [digest(a),digest(b)]
        self.assertEqual(seal(keys),seal(keys[::-1]))
        self.assertNotEqual(seal(keys),seal([keys[0]]*2))
        self.assertNotEqual(seal(keys),seal(keys[:1]))
        for i,new in [(2,'series:123'),(7,True),(4,1),(10,'2026-06-30')]:
            changed = list(a)
            changed[i] = new
            with self.assertRaises(ValueError):
                digest(changed)

    @unittest.skipUnless(os.getenv('GUARD81'),'private evidence')
    def test_negative_and_direct(self):
        path = Path(os.environ['GUARD81'])
        info = json.loads((path/'receipt.json').read_bytes())
        for name,pin in info['files'].items():
            self.assertEqual(sha256((path/name).read_bytes()).hexdigest(),pin)
        with (path/'negative.jsonl').open() as f:
            absent = {(x[0],x[1]) for x in map(json.loads,f)}
        self.assertEqual(len(absent),20210)
        seen,counts = set(),defaultdict(Counter)
        direct = Counter()
        with (path/'holds.jsonl').open() as f:
            for a,j,r,s,pin,reasons,rp,sp,direction in map(json.loads,f):
                self.assertNotIn((a,j),seen)
                self.assertFalse((a,j) in absent)
                seen.add((a,j))
                for k in (r,s):
                    counts[k].update(reasons)
                    direct[k] += 1
        self.assertEqual(len(seen),131094)
        for axis in info['axes']:
            routes = json.loads((path/(axis+'.json')).read_bytes())
            for k,v in routes.items():
                self.assertEqual(counts[k],v['reasons'])
                self.assertEqual(direct[k],v['direct'])
                self.assertEqual(v['status'],'hold' if direct[k] or v['reporter_exposure'] else 'unassessed')
                self.assertTrue(v['before_paging'])

    @unittest.skipUnless(os.getenv('GUARD81') and os.getenv('TRANSPORT68'),'private candidate')
    def test_actual_routes(self):
        root = Path(os.environ['TRANSPORT68'])
        path = Path(os.environ['GUARD81'])
        pin = '70277d7e094f3317495a279b83ce4b53ea458b972b5ed485c80b704d13fbb5eb'
        info = json.loads((path/'receipt.json').read_bytes())
        securities = json.loads((path/'security_id.json').read_bytes())
        invisible, = [k for k,v in securities.items() if (v['scope68_first_hit'] or 0)>=137]
        indirect = next(k for k,v in securities.items() if v['reporter_exposure'] and not v['direct'])
        keys = ['cusip:'+x for x in info['anchors']]+[invisible,indirect,
                'cik:0001694126','cik:0001692234','cik:0001281761','cik:0001940660','cik:0001642274']
        records = {k:[] for k in keys}
        meta = json.loads((root/'receipt.json').read_bytes())
        for part in meta['parts']:
            for chunk in part['chunks']:
                with gzip.open(root/chunk['file']) as stream:
                    for raw in stream:
                        row = json.loads(raw.decode())
                        for k in (row[0],row[2]):
                            if k in records:
                                records[k].append(row[:11])
        for k,rows in records.items():
            axis = 'security_id' if k.startswith('cusip:') else 'reporter_id'
            control = preflight(path,pin,TAG,axis,k,reversed(rows))
            self.assertEqual(control['status'],'hold')
            self.assertEqual(control['rows'],len(rows))
        rows = records[invisible]
        altered = [list(x) for x in rows]
        altered[-1][5] = '0'
        for bad in [rows[:137],rows[:-1]+rows[:1],altered]:
            with self.assertRaises(ValueError):
                preflight(path,pin,TAG,'security_id',invisible,bad)
        with self.assertRaises(ValueError):
            preflight(path,pin,'stale','security_id',invisible,rows)
