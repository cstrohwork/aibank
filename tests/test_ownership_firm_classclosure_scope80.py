import json
import os
import unittest
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET

from scripts.prepare_ownership_firm_classclosure_scope80 import manager_ref, role


class SourceControls(unittest.TestCase):
    def test_no_assignment(self):
        m = {'1':{'form13FFileNumber':None}, '3':{'form13FFileNumber':'028-18210'}}
        self.assertIsNone(manager_ref('NONE',m))
        self.assertIsNone(manager_ref('',m))
        self.assertEqual(manager_ref('028-18210',m),'3')
        for val in ['3','028-18211']:
            with self.assertRaises(ValueError):
                manager_ref(val,m)
        with self.assertRaises(ValueError):
            manager_ref('028-18210',dict(m,other=m['3']))

    def test_keep_literal_vote(self):
        node = ET.fromstring('<infoTable><cusip>ABC</cusip><nameOfIssuer>A</nameOfIssuer>'
            '<titleOfClass>COM</titleOfClass><value>15</value><shrsOrPrnAmt><sshPrnamt>200</sshPrnamt>'
            '<sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt><votingAuthority><Sole>15</Sole>'
            '<Shared>0</Shared><None>0</None></votingAuthority></infoTable>')
        h = dict(cusip='ABC',issuer='A',share_type='SH',put_call='',shares='200',value_usd=15)
        h['class'] = 'COM'
        self.assertEqual(role(node,h,{})['vote_difference'],'-185')
        for change in [dict(value_usd=15000),dict(shares='15'),{'class':'ADR'}]:
            with self.assertRaises(ValueError):
                role(node,{**h,**change},{})

    @unittest.skipUnless(os.getenv('CLASS80'),'private replay')
    def test_coverage(self):
        root = Path(os.environ['CLASS80'])
        report = json.loads((root/'receipt.json').read_bytes())
        for p, expected in report['files'].items():
            self.assertEqual(sha256((root/p).read_bytes()).hexdigest(),expected)
        def records(name):
            return list(map(json.loads,(root/name).read_bytes().splitlines()))
        rows = records('keys.jsonl')
        self.assertEqual(len(rows),1600)
        excluded = records('outside.jsonl')
        self.assertEqual(len(excluded),2)
        for a,d in report['filings'].items():
            mine = [x for x in rows if x['accession']==a]
            self.assertEqual(sorted([x['ordinal'] for x in mine]+[j for acc,j,*_ in excluded if acc==a]),
                             list(range(1,d['rows']+1)))
            for x in mine:
                reasons = x['review']
                self.assertTrue(set(x['prior'])<=set(reasons))
                self.assertEqual('cover_literal_mismatch' in reasons,d['cover_literal']!=d['table_literal'])
                self.assertEqual('vote_quantity_mismatch' in reasons,
                                 sum(map(int,x['role']['votes']))!=int(x['shares']))
            if d['cover_hold']:
                self.assertEqual(len(mine),464)
                self.assertTrue(all(int(x['role']['votes'][0])==x['value'] for x in mine))
                self.assertEqual(d['table_literal']*1000,d['cover_literal'])
        self.assertEqual(records('reverse.jsonl'),sorted([x['security'],x['reporter'],x['accession'],
                         x['ordinal'],x['sha256'],x['pages']] for x in rows))
        held = [x for x in rows if x['review']]
        self.assertEqual((len(held),sum(not x['prior'] for x in held)),(554,37))
        classes = [x for x in held if 'class_review' in x['review']]
        self.assertEqual((len(classes),sum('instrument_review' in x['prior'] for x in classes)),(19,9))
        routes = json.loads((root/'routes.json').read_bytes())
        self.assertEqual(len(routes),494)
        for axis,field in enumerate(['security','reporter']):
            for key in {x[field] for x in held}:
                route = routes[key]
                self.assertTrue(route['before_paging'])
                self.assertEqual(route['hits'],sorted([[x['accession'],x['ordinal'],x['pages'][axis],
                    x['review']] for x in held if x[field]==key],key=lambda h:h[2]))
                for _,_,(page,slot),_ in route['hits']:
                    self.assertLess(137*page+slot,route['rows'])
