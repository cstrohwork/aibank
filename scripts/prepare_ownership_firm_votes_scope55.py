"""Offline exception evidence. Preserve the original hold until writer review."""
import argparse
import gzip
import json
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree as ET

import prepare_ownership_firm_restatement_scope54 as base

need, prior, pins, b = base.need, base.prior, base.pins, base.b
MAIN = '629ad64fe87d96f67a703205ab415610575d4c6e'
LEDGER = 'd27d98275eb22d5e57b5fdc80017a9488ed0cca2b51b729950eb225d0a8649ed'
REPORTER = 'cik:0002051613'
FORM = '028-24540'
ORIGINAL = '0002051613-26-000006'
REPLACEMENT = '0002051613-26-000007'


def breakdown(row):
    need(base.votes(row) == Decimal(row['quantity']), 'unbalanced_votes')
    return {k: int(v[0]) for k, v in row['voting_authority_reported'][0].items()}


def compare(x, y):
    # Reconcile only this specific Sole -> None correction. Do not
    # reinterpret changes to the economics, class, discretion or manager.
    for r in (x, y):
        need(r['security_id_candidate'] and r['family'] == 'firm' and
             r['reporter_id_candidate'] == REPORTER and not r['pair_holds'] and
             not r['other_managers'] and not r['put_call'] and not r['holds'] and
             r['investment_discretion'] == 'SOLE' and r['quantity_unit'] == 'SH' and
             Decimal(r['quantity']) > 0 and Decimal(r['value_usd']) > 0, 'instrument')
    fields = ('security_id_candidate', 'issuer', 'class', 'quantity', 'value_usd', 'currency')
    need(x['class'] and all(x[k] == y[k] for k in fields), 'identity_or_economics')
    old, new = breakdown(x), breakdown(y)
    transfer = old['Sole'] - new['Sole']
    need(new['Sole'] == 0 and old['Shared'] == new['Shared'] == 0 and
         new['None'] - old['None'] == transfer >= 0, 'vote_pattern')
    expected = 'hold_attributes' if transfer else 'unchanged'
    need(x['review_event'] == y['review_event'] == expected, 'unexpected_prior_event')
    return old, new, transfer


def native(root, accession):
    raw = gzip.decompress((root/'raw'/(accession+'.txt.gz')).read_bytes())
    table = ET.fromstring(raw.split(b'<XML>')[2].split(b'</XML>')[0].strip())
    result = []
    for node in table.findall('.//{*}infoTable'):
        fields = {}
        for child in node.iter():
            if not len(child):
                tag = child.tag.split('}')[-1]
                need(tag not in fields, 'duplicate_xml')
                fields[tag] = child.text
        votes = {k:int(fields.pop(k)) for k in ('Sole','Shared','None')}
        result.append((fields, votes))
    need(len(result) == 62, 'native_count')
    return result


def index(rows):
    result = {r['security_id_candidate']: r for r in rows}
    need(None not in result and len(result) == len(rows), 'ambiguous_security')
    return result


def build(root, out, ledger=None, parquet=None):
    need(not out.exists() and bool(ledger) == bool(parquet), 'immutable_or_partial')
    for path, digest in [(Path(base.__file__), '37d919d49c0525bc6bde749f6ad3c38229a6a711'),
                         (Path(prior.__file__), 'a324c8a916dcd3a4c593291ab1e11eeb058cd06c'),
                         (root/'index_us_ownership_snapshot.py','cf1abfa73b91c6939bda8c0599150e59fce37df6')]:
        need(b.git(path.read_bytes()) == digest, 'reference_pin')
    asset = json.loads(pins.pinned(root, 'manifest.json'))['assets']['ownership-firm.parquet']
    resolve = pins.reference(root, 'reconcile_us_snapshot.py', 'resolve')
    revision = pins.reference(root, 'ownership_store.py', 'revision_kind')
    with TemporaryDirectory() as tmp:
        audit = Path(tmp)/'audit'
        prior.build(root, audit)
        def read(name):
            with gzip.open(audit/(name+'.jsonl.gz')) as f:
                return [json.loads(line) for line in f]
        pairs, rows = read('pairs'), read('source')
        filings = {m['accession']: m for m in read('filings') if m['reporter_id'] == REPORTER}
    pair, = [t for t in pairs if t['reporter'] == REPORTER]
    need((pair['original'], pair['revision']) == (ORIGINAL, REPLACEMENT) and
         not pair['pair_holds'] and set(filings) == {ORIGINAL, REPLACEMENT}, 'chain')
    p, q = filings[ORIGINAL], filings[REPLACEMENT]
    # Parameterize the two immutable input pins locally, without changing
    # the parser or the prior checkpoint's eligibility rules.
    with patch.multiple(base, LEDGER=LEDGER, TARGET={REPORTER: FORM}):
        scan = base.population(root, pairs, ledger, parquet, asset) if ledger else None
        d, e = base.cover(root, p), base.cover(root, q)
    need((revision(d), revision(e)) == ('original', 'replace') and
         p['reporter_name'] == q['reporter_name'], 'filing')
    window = base.resolve_pair(p, q, resolve)
    left, right = [index([r for r in rows if r['accession'] == a]) for a in (ORIGINAL, REPLACEMENT)]
    need(set(left) == set(right) and len(right) == 62, 'scope')
    original_xml, revised_xml = native(root, ORIGINAL), native(root, REPLACEMENT)
    lineage, holds, current = [], [], []
    for sid in sorted(right):
        x, y = left[sid], right[sid]
        old, new, transfer = compare(x, y)
        fields, v = original_xml[x['ordinal']-1]
        updated, w = revised_xml[y['ordinal']-1]
        need(x['ordinal'] == y['ordinal'] and fields == updated and
             sid == 'cusip:'+fields['cusip'] and (v,w) == (old,new), 'native_delta')
        before, after = base.project(x, p, d), base.project(y, q, e)
        current.append(after)
        trace = dict(original=before, revision=after, security_class=y['class'],
                     original_votes=old, revised_votes=new, sole_to_none=transfer,
                     original_acceptance=p['accepted_at'], revision_acceptance=q['accepted_at'],
                     original_xml=x['raw_source_ordinal_xml_sha256'],
                     revision_xml=y['raw_source_ordinal_xml_sha256'],
                     first_public_disclosure_candidate=p['public_filing_date'],
                     latest_position_update_candidate=None, economic_event='unchanged',
                     vote_correction_filed=q['public_filing_date'] if transfer else None,
                     filing_header_effectiveness=q['public_filing_date'],
                     effective_date=None, trade_date=None, canonical_eligible=False)
        lineage.append(trace)
        if transfer:
            for leg in (before, after):
                holds.append(dict(accession=leg['accession'], source_row=leg['source_row'],
                                  security_id=sid, prior_hold='hold_attributes',
                                  finding='vote_only', status='writer_review_required'))
    by_reporter = sorted(current, key=lambda r: (r['reporter_id'], r['source_row']))
    by_security = sorted(current, key=lambda r: (r['security_id'], r['reporter_id']))
    need(len(holds) == 24 and sum(t['sole_to_none'] for t in lineage) == 1228 and
         pins.unique(by_reporter) == pins.unique(by_security) and
         sum(Decimal(r['value_usd']) for r in current) == 251522974, 'conservation')
    queries = []
    for day in (window['previous_day'], window['filing_day'], '2026-12-29'):
        found = [r for r in by_reporter if r['reporter_id'] == REPORTER and r['filing_date'] <= day]
        reverse = [r for sid in sorted(right) for r in by_security
                   if r['security_id'] == sid and r['filing_date'] <= day]
        need(pins.unique(found) == pins.unique(reverse) and
             len(found) == (0 if day == window['previous_day'] else 62), 'reciprocal')
        queries.append(dict(cutoff=day, source_keys=[pins.identify(r) for r in found]))
    rollback = [dict(accession=r['accession'], source_row=r['source_row'],
                     tuple_sha256=pins.sha(json.dumps(r, sort_keys=True).encode())) for r in current]
    tables = dict(filings=filings, lineage=lineage, prior_holds=holds, queries=queries,
                  dispositions=window, by_security=by_security, by_reporter=by_reporter,
                  rollback_keys=rollback, rejected=[])
    out.mkdir()
    hashes = {}
    for name, data in tables.items():
        path = out/(name+'.json')
        path.write_text(json.dumps(data, sort_keys=True, separators=(',', ':'))+'\n')
        hashes[path.name] = b.file_sha(path)
    receipt = dict(main=MAIN, ledger_sha256=LEDGER, market=asset, scan=scan, sha256=hashes,
                   domain='firm', form_number=FORM, screened_pairs=len(pairs), screened_rows=len(rows),
                   selected_source_rows=len(left)+len(right), prior_only=len(left), review_only=len(current),
                   vote_only_corrections=len(holds)//2, unchanged_all_fields=len(right)-len(holds)//2,
                   proposed_pilots={k:sum(r['security_id']=='cusip:'+v for r in current)
                                    for k,v in pins.PILOTS.items()},
                   rejected_source_rows=0, canonical_admissions=0, release_enabled=False)
    (out/'receipt.json').write_bytes(prior.raw.enc(receipt))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ('root', 'out', '--ledger', '--parquet'):
        cli.add_argument(key, type=Path)
    build(**vars(cli.parse_args()))
