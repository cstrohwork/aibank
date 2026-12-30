"""Private offline regression. Optional CLI: SCOPE68 OUT RECEIPT_PIN."""
import json
from pathlib import Path
import sys
import unittest

from scripts import prepare_ownership_firm_valuation_scope72 as gate


class TestGate(unittest.TestCase):
    def setUp(self):
        self.axis = 'security_id'
        self.key = 'cusip:fixture'
        self.fields = ['security_id', 'source_row', 'value_usd']
        self.pages = []
        frames = []
        last = None
        for offset, count in ((0, 137), (137, 1)):
            h = gate.page_hash(self.axis, self.key, offset, last)
            rows = []
            for n in range(offset + 1, offset + count + 1):
                row = [self.key, n, '1.000000000000']
                h.update(gate.line(row))
                rows.append(dict(zip(self.fields, row)))
            last = ['cik:fixture', 'a', n]
            frames.append([count, last, h.hexdigest()])
            self.pages.append([rows, not offset, None, None])
        route = gate.Route(self.axis, self.key, frames)
        for n in range(1, 139):
            row = [self.key, '', 'cik:fixture', '', '', '', 'a', n]
            route.add(int(n == 138), row, gate.line([self.key, n, '1.000000000000']),
                      n == 138, n == 138)
        self.scope = route.finish()

    def check(self):
        gate.verify(self.axis, self.key, self.fields, self.scope, self.pages)

    def test_cross_range(self):
        self.assertEqual(self.scope['per_page'], [[0, 0], [1, 1]])
        self.assertEqual(self.scope['ranges'], [137, 1, 0])
        self.check()

    def test_early_total(self):
        self.pages[0][2] = 0
        self.assertRaises(ValueError, self.check)

    def test_last_rank(self):
        self.pages[1][3] = False
        self.assertRaises(ValueError, self.check)

    def test_rescaled(self):
        self.pages[0][0][0]['value_usd'] = '1000'
        self.assertRaises(ValueError, self.check)

    def test_extra_field(self):
        self.pages[1][0][0]['derived'] = 3
        self.assertRaises(ValueError, self.check)

    def test_wrong_order(self):
        self.pages[0][0].reverse()
        self.assertRaises(ValueError, self.check)

    def test_wrong_more(self):
        self.pages[0][1] = 1
        self.assertRaises(ValueError, self.check)

    def test_truncated(self):
        self.pages.pop()
        self.assertRaises(ValueError, self.check)

    def test_duplicate_page(self):
        self.pages.append(self.pages[-1])
        self.assertRaises(ValueError, self.check)

    def test_wrong_key(self):
        self.key += 'x'
        self.assertRaises(ValueError, self.check)

    def test_unassessed(self):
        self.scope['status'] = 'unassessed'
        self.assertRaises(ValueError, self.check)

    def test_duplicate_json_field(self):
        self.assertRaises(ValueError, json.loads, '{"x":1,"x":null}', object_pairs_hook=gate.unique)

    def test_dependency(self):
        self.scope['status'] = 'reporter_dependency'
        self.pages[0][3] = 1
        self.assertRaises(ValueError, self.check)

    def test_empty(self):
        r = gate.Route(self.axis, self.key, [[0, None, '']])
        self.assertEqual(r.finish()['status'], 'empty')
        self.pages = []
        self.assertRaises(ValueError, self.check)


def replay(t, out, pin):
    # Include all flagged reporters, first-page misses and a dependency-only security.
    meta = json.loads(gate.read(out/'receipt.json', pin))
    routes = json.loads(gate.read(out/'routes.json', meta['files']['routes.json']))
    keys = gate.read(out/'keys.jsonl', meta['files']['keys.jsonl'])
    anchors = {'cusip:'+c for c in gate.ANCHORS}
    securities = routes['security_id']
    anchors.update(k for k, r in securities.items() if r['direct'] and not r['per_page'][0][0])
    anchors.add(max((k for k, r in securities.items() if r['status'] == 'reporter_dependency'),
                    key=lambda k: securities[k]['rows']))
    ids = {r[2] for r in map(json.loads, keys.splitlines())}
    print('Security probes', sorted(anchors))
    groups = {k: [] for k in anchors | ids}
    info = json.loads(gate.read(t/'receipt.json', gate.BASE))
    for _, raw in gate.source(t, info):
        r = json.loads(raw.decode())
        for k in (r[0], r[2]):
            if k in groups:
                groups[k].append(dict(zip(meta['fields'], r[:11]+[None]+r[12:15], strict=True)))
    for axis, selection in zip(gate.AXES, (anchors, ids)):
        counts = gate.Counter()
        for k in sorted(selection):
            rows = groups[k]
            pages = [[rows[i:i+137], i+137 < len(rows), None, None]
                     for i in range(0, len(rows), 137)]
            route = routes[axis][k]
            gate.verify(axis, k, meta['fields'], route, pages)
            counts.update(routes=1, pages=len(pages), rows=len(rows))
            for slot in (2, 3):
                pages[0][slot] = 0
                try:
                    gate.verify(axis, k, meta['fields'], route, pages)
                except ValueError as exc:
                    gate.need(str(exc) == 'derived USD leaked', 'unexpected rejection')
                    counts['rejected'] += 1
                else:
                    raise AssertionError('leak')
                pages[0][slot] = None
        print(axis, dict(counts))


if __name__ == '__main__':
    replay(Path(sys.argv[1])/'transport', Path(sys.argv[2]), sys.argv[3])
