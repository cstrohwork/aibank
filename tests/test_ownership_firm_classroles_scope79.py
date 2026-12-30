import json
import os
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

from scripts.prepare_ownership_firm_classroles_scope79 import REPORTER, references, role


class ClassRoles(unittest.TestCase):
    def test_references(self):
        self.assertEqual(references('22,47',{'22','47'}),['22','47'])
        for text in ('','22,,47','22,22','22,54'):
            with self.assertRaises(ValueError):
                references(text,{'22','47'})

    def test_difference_preserved(self):
        x = ET.fromstring('<infoTable><cusip>123</cusip><titleOfClass>ADR</titleOfClass>'
            '<nameOfIssuer>X</nameOfIssuer><value>1</value><shrsOrPrnAmt>'
            '<sshPrnamt>30</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt>'
            '<investmentDiscretion>DFND</investmentDiscretion><otherManager>40</otherManager>'
            '<votingAuthority><Sole>10</Sole><Shared>9</Shared><None>10</None></votingAuthority></infoTable>')
        h = {'cusip':'123','class':'ADR','issuer':'X','value_usd':1,'shares':'30',
             'share_type':'SH','put_call':''}
        self.assertEqual(role(x,h,{'40'})['vote_difference'],'-1')
        with self.assertRaises(ValueError):
            role(x,{**h,'class':'Common Stock'},{'40'})
        with self.assertRaises(ValueError):
            role(x,h,{'41'})

    @unittest.skipUnless(os.getenv('RUSSELL79'),'private kit')
    def test_keys(self):
        path = Path(os.environ['RUSSELL79'])
        with (path/'keys.jsonl').open() as f:
            entries = list(map(json.loads,f))
        rows = {x['ordinal']:x for x in entries}
        self.assertEqual(len(entries),len(rows))
        with (path/'reverse.jsonl').open() as f:
            reverse = list(map(json.loads,f))
        self.assertEqual(sorted(reverse),sorted([x['security_id'],j,x['sha256'],x['pages']]
                                               for j,x in rows.items()))
        with (path/'outside.jsonl').open() as f:
            excluded = [x[0] for x in map(json.loads,f)]
        self.assertEqual(sorted(list(rows)+excluded),list(range(1,24139)))
        targets = {j for j,x in rows.items() if x['class_review']}
        votes = {j for j,x in rows.items() if sum(map(int,x['attribution']['votes']))!=int(x['shares'])}
        self.assertEqual((len(targets),len(votes),len(targets&votes)),(634,277,6))
        self.assertFalse(any(rows[j]['prior_reasons'] for j in targets))
        routes = json.loads((path/'review_routes.json').read_bytes())
        self.assertEqual(len(routes),357)
        for k,v in routes.items():
            self.assertTrue(v['before_paging'])
            self.assertEqual(len(v['hits']),len({tuple(hit[1]) for hit in v['hits']}))
            self.assertEqual({h[0] for h in v['hits']},
                             {j for j in targets|votes if k in (REPORTER,rows[j]['security_id'])})
            for j,(page,slot),reasons in v['hits']:
                self.assertLess(137*page+slot,v['rows'])
                self.assertEqual(j in votes,'voting_quantity_review' in reasons)
                self.assertEqual(j in targets,'class_review' in reasons)
