"""Firm-only offline instrument review. No admission, repricing or inferred clocks.

Usage: script SCOPE68/transport SCOPE71 SCOPE72/out SCOPE75 SCOPE76/review
              LEAD_SOURCE_RECEIPT NEW_DIR
"""
from collections import Counter
from decimal import Decimal
from hashlib import sha1, sha256
from pathlib import Path
import gzip
import json
import re
import sys

if __package__:
    from .build_identity_master import cusip_valid
else:
    from build_identity_master import cusip_valid

PINS = dict(
    transport='fc7b70f48ad0342b1be63dec0684ebf1ca4fac889b98e704b929695d912ba2b5',
    units='6e269d6daf5dfb98d8ccb2dd6d0a5ec3d4a0e518464bd4b4e512e2eacabcab57',
    flags='69b9830f252c867b31bd25c3bf384390a3ff15e9c86c8d5a3b88958d8514a84c',
    classes='7b6ba89807be0fa85dd25913badf646a1386fe645c992f89c5df2c52a8c43629',
    market='057c97d047df76640e163a929bfcfc3910500e4fba31c10f71eb492e5fdf035d',
    residual='48bd96b3ea167cb5709b58850cf9c914dbc0db6a1260d07ecdec60d8437ee190',
    lead='6ebb09f37ba567c3f0b1ed25b84a9660e1ff5bb515f5ac40dd072717714cc347')
DATE = '2026-09-30'
WIDTH = 137
AXES = ('security_id', 'reporter_id')


def need(ok, why):
    if not ok:
        raise ValueError(why)


def line(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                       separators=(',', ':')) + '\n').encode()


def read(path, pin):
    b = path.read_bytes()
    need(sha256(b).hexdigest() == pin, path.name)
    return b


def screen(h):
    return (not h['put_call'] and h['share_type'] == 'SH' and
            bool(re.search(r'\b(PUTS?|CALLS?|OPTIONS?)\b', h['class'].upper())))


def queue(units, classes):
    ledger, filings = {}, {}
    for root, folder, pins in (
            (units, 'normalized', json.loads(read(units/'pins.json', PINS['units']))['blobs']),
            (classes, 'norm', json.loads(read(classes/'pins.json', PINS['classes'])))):
        for a, pin in sorted(pins.items()):
            b = (root/folder/(a+'.json.gz')).read_bytes()
            need(sha1(b'blob %d\0' % len(b)+b).hexdigest() == pin, 'normalized blob')
            d = json.loads(gzip.decompress(b))
            need(a not in filings and a == d['accession'] and d['report_date'] == DATE
                 and d['manager_cik'] == d['cik'], 'filing')
            filings[a] = dict(blob=pin, form=d['form'], lines=len(d['holdings']),
                              cik=d['cik'], filed=d['filing_date'], source=d['source'],
                              sec_acceptance_header=None, screened_hits=0)
            for j, h in enumerate(d['holdings'], 1):
                if not screen(h):
                    continue
                need(d['form'] == '13F-HR', 'revision review required')
                filings[a]['screened_hits'] += 1
                ledger[a,j] = dict(reporter_id='cik:'+d['cik'], cusip=h['cusip'],
                    issuer=h['issuer'], class_literal=h['class'], shares=h['shares'],
                    value=h['value_usd'], unit=h['share_type'], put_call=h['put_call'],
                    evidence='normalized_only', xml_element_present=None, source_line_sha256=None)
    need(len(filings) == 66 and len(ledger) == 1174, 'screen denominator')
    return ledger, filings


def prior(residual, lead, ledger, filings):
    proof = json.loads(read(lead, PINS['lead']))
    meta = json.loads(read(residual/'receipt.json', PINS['residual']))
    need(proof['scope76_receipt'] == PINS['residual'], 'raw parent')
    raw = {(x['accession'], x['ordinal']): x for x in proof['raw_option_text_rows']}
    need(len(raw) == len(proof['raw_option_text_rows']) == 82, 'raw keys')
    for a, d in proof['source_filings'].items():
        need(a not in filings and d['portfolio_date'] == DATE and d['form'] == '13F-HR'
             and d['sec_acceptance_header'] and d['cover_rows'] == d['matched_ordinals'], 'raw')
        filings[a] = dict(d, filed=d['filed_as_of'])
    name = 'option_review.jsonl'
    for s in read(residual/name, meta['files'][name]).splitlines():
        a, j, c, issuer, cls, unit, opt, qty, val, state, tags, digest = json.loads(s)
        x = raw.pop((a,j))
        need((a,j) not in ledger and x['explicit_put_call_element_present'] is False
             and x['explicit_put_call_literal'] is None and not opt and
             [x['security_id'], x['reporter_id'], x['issuer_literal'], x['class_literal'],
              x['shares_code'], x['shares_literal'], x['value_literal'], x['source_line_sha256'],
              x['existing_valuation_flag']] ==
             ['cusip:'+c, 'cik:'+filings[a]['cik'], issuer, cls, unit, qty, val, digest,
              state == 'flag'], 'raw tuple')
        ledger[a,j] = dict(reporter_id=x['reporter_id'], cusip=c, issuer=issuer,
            class_literal=cls, shares=qty, value=val, unit=unit, put_call=opt,
            evidence='raw_confirmed', xml_element_present=False, source_line_sha256=digest,
            raw_witness=x)
    need(not raw, 'unmatched raw')


def stream(root, info):
    for i, part in enumerate(info['parts']):
        digest, n = sha256(), 0
        for chunk in part['chunks']:
            data = gzip.decompress(read(root/chunk['file'], chunk['sha256_gz']))
            need(sha256(data).hexdigest() == chunk['sha256_plain'] and
                 chunk['offset'] == n, 'chunk')
            digest.update(data)
            for row in data.splitlines(keepends=True):
                yield i, row
                n += 1
            need(n == chunk['offset'] + chunk['rows'], 'count')
        need(n == part['rows'] and digest.hexdigest() == part['sha256_plain'], 'range')


class Route:
    def __init__(self, axis, key, control):
        self.axis, self.key, self.control = axis, key, control
        self.pages, self.n, self.edge = [], 0, None
        self.ranges = [0, 0, 0]

    def add(self, part, row, direct):
        page, slot = divmod(self.n, WIDTH)
        if not slot:
            self.pages.append([])
            self.h = sha256(line(['scope65/v1', ['firm', DATE, self.axis, self.key],
                                  WIDTH, self.n, self.edge]))
        self.h.update(line(row[:11] + [None] + row[12:15]))
        self.ranges[part] += 1
        self.n += 1
        if direct:
            self.pages[page].append([slot, row[6], row[7]])
        size, edge, digest = self.control['frames'][page]
        if slot + 1 == size:
            self.edge = [row[2 if self.axis == 'security_id' else 0], row[6], row[7]]
            need(self.edge == edge and self.h.hexdigest() == digest, 'frame drift')
        return [page, slot]

    def finish(self):
        need(self.ranges == self.control['ranges'] and self.n == self.control['rows']
             == sum(p[0] for p in self.control['frames']) and any(self.pages), 'route coverage')
        return dict(rows=self.n, frames=self.control['frames'], hits=self.pages,
                    before_paging='hold_common_equity_use')


def match(x, filing, row, digest, flag):
    need(cusip_valid(x['cusip']) and row[0] == 'cusip:'+x['cusip']
         and row[2] == x['reporter_id'] and row[8:12] ==
         [filing['filed'], filing['source'], DATE, 'original']
         and Decimal(row[4]) == Decimal(str(x['shares']))
         and Decimal(row[5]) == Decimal(str(x['value']))
         and x['source_line_sha256'] in (None, digest), 'candidate drift')
    if flag is not None:
        need(flag == [row[2], row[0], digest], 'valuation key')
    if 'raw_witness' in x:
        need((flag is not None) == x['raw_witness']['existing_valuation_flag'], 'overlap')
    need('positions' not in x, 'duplicate candidate')
    x.update(source_line_sha256=digest, security_id=row[0], valuation_flag=flag is not None,
             revision=row[11], disposition='instrument_review', positions={})


def build(root, units, flags, classes, residual, lead, dest):
    info = json.loads(read(root/'receipt.json', PINS['transport']))
    market = json.loads(read(classes/'manifest.json', PINS['market']))
    asset = market['assets']['ownership-firm.parquet']
    meta = json.loads(read(flags/'receipt.json', PINS['flags']))
    need(info['domain'] == 'firm' and info['period'] == market['report_period'] == DATE
         and info['source'] == asset['sha256'] and info['market_rows'] == asset['rows']
         and meta['scope68'] == PINS['transport'], 'generation')
    ledger, filings = queue(units, classes)
    lines = sum(x['lines'] for x in filings.values())
    prior(residual, lead, ledger, filings)
    controls = json.loads(read(flags/'routes.json', meta['files']['routes.json']))
    valuation = {(a,j):[c,s,h] for a,j,c,s,i,why,h in map(json.loads,
                 read(flags/'keys.jsonl', meta['files']['keys.jsonl']).splitlines())}
    routes = {axis:{} for axis in AXES}
    for key, x in ledger.items():
        if not cusip_valid(x['cusip']):
            need(key not in valuation and x['evidence'] == 'normalized_only', 'invalid key')
            x['disposition'] = 'invalid_cusip_outside_candidate'
            continue
        for axis, k in zip(AXES, ('cusip:'+x['cusip'], x['reporter_id'])):
            if k not in routes[axis]:
                routes[axis][k] = Route(axis, k, controls[axis][k])
    total = 0
    for part, b in stream(root, info):
        total += 1
        r = json.loads(b.decode())
        key = (r[6], r[7])
        x = ledger.get(key)
        if x is not None:
            match(x, filings[r[6]], r, sha256(b).hexdigest(), valuation.get(key))
        for axis, k in (('security_id',r[0]), ('reporter_id',r[2])):
            route = routes[axis].get(k)
            if route:
                pos = route.add(part, r, x is not None)
                if x is not None:
                    x['positions'][axis] = pos
    need(total == sum(meta['rows'].values()) == info['market_rows']-meta['held'], 'total')
    outputs, stats = {}, {}
    for axis, group in routes.items():
        result = {k:v.finish() for k,v in group.items()}
        pages = [p for v in result.values() for p in v['hits']]
        stats[axis] = dict(routes=len(group), rows=sum(v.n for v in group.values()),
                           pages=len(pages), pages_without_key=pages.count([]),
                           first_page_misses=sum(not v['hits'][0] for v in result.values()),
                           keys=sum(map(len, pages)))
        need(stats[axis]['keys'] == 98, 'reciprocity')
        outputs[axis+'.json'] = line(result)
    counts, anchors, by_accession = Counter(), Counter(), {}
    for (a,j), x in sorted(ledger.items()):
        counts[x['disposition']] += 1
        acc = by_accession.setdefault(a, Counter())
        acc[x['disposition']] += 1
        if x['disposition'] == 'instrument_review':
            need(set(x['positions']) == set(AXES), 'missing axis')
            acc['also_valuation' if x['valuation_flag'] else 'instrument_only'] += 1
            if x['class_literal'].upper() == 'KWEB COVERD CALL':
                x['class_review'] = 'possible_product_descriptor'
            anchors[x['cusip']] += 1
    outputs['ledger.jsonl'] = b''.join(line(dict(x, accession=a, ordinal=j))
                                       for (a,j), x in sorted(ledger.items()))
    outputs['filings.json'] = line(filings)
    receipt = dict(domain='firm', portfolio=DATE, pins=PINS, source=info['source'],
                   generation=market['tag'], market_rows=info['market_rows'], candidate=total,
                   prior_holds=meta['held'], normalized_lines=lines, normalized_filings=66,
                   raw_review_keys=82, dispositions=counts, by_accession=by_accession,
                   routes=stats, anchors={c:anchors[c] for c in
                   ('037833100','49271V100','67066G104','78409V104')},
                   width=WIDTH, admitted=0, removed=0, production_approved=False,
                   files={k:sha256(v).hexdigest() for k,v in outputs.items()})
    dest.mkdir(mode=0o700)
    for k,v in outputs.items():
        (dest/k).write_bytes(v)
    (dest/'receipt.json').write_bytes(line(receipt))
    print(sha256(line(receipt)).hexdigest())


if __name__ == '__main__':
    build(*map(Path, sys.argv[1:]))
