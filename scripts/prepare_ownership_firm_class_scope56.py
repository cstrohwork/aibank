"""Class-aware evidence for one retained 13F restatement. Never clear source holds."""
import argparse
from collections import Counter
from decimal import Decimal
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree as ET

import prepare_ownership_firm_restatement_scope54 as base

need, prior, pins, b = base.need, base.prior, base.pins, base.b
MAIN = '8f96fa2bf771252d623bc7384345a23be181b8bd'
LEDGER = 'd27d98275eb22d5e57b5fdc80017a9488ed0cca2b51b729950eb225d0a8649ed'
REPORTER = 'cik:0001908219'
FORM = '028-23194'
ORIGINAL = '0001908219-26-000009'
REPLACEMENT = '0001908219-26-000011'
MULTI = ['multiple_same_source_instrument_lines']


def bucket(title, side):
    if title == 'OPTIONS':
        need(side in ('', 'Call', 'Put'), 'side')
        return 'quarantine'
    need(title in ('Common Stock', 'ADR', 'ETP') and side == '', 'class')
    return 'non_option'


def native(root, accession):
    raw = gzip.decompress((root/'raw'/(accession+'.txt.gz')).read_bytes())
    table = ET.fromstring(raw.split(b'<XML>')[2].split(b'</XML>')[0].strip())
    result = []
    for node in table.findall('.//{*}infoTable'):
        fields = {}
        for child in node.iter():
            if not len(child):
                tag = child.tag.split('}')[-1]
                need(tag not in fields and child.text, 'duplicate_or_empty_leaf')
                fields[tag] = child.text
        result.append(fields)
    return result


def separate(lines, xml, acc):
    need(len(xml) == len(lines), 'native_count')
    plain, options = {}, {}
    for i, (r, fields) in enumerate(zip(sorted(lines, key=lambda t:t['ordinal']), xml), 1):
        sid = r['security_id_candidate']
        side = fields.get('putCall', '')
        title = fields['titleOfClass']
        need(r['ordinal'] == i and r['accession'] == acc and r['family'] == 'firm'
             and r['reporter_id_candidate'] == REPORTER and not r['pair_holds']
             and sid == 'cusip:'+fields['cusip'] and title == r['class']
             and side == r['put_call_reported'] and side.upper() == r['put_call']
             and r['currency'] == 'USD' and r['quantity_unit'] == fields['sshPrnamtType'] == 'SH'
             and r['investment_discretion'] == fields['investmentDiscretion'] == 'SOLE'
             and not r['other_managers'] and fields['nameOfIssuer'] == r['issuer']
             and Decimal(r['quantity']) == int(fields['sshPrnamt']) == base.votes(r) > 0
             and Decimal(r['value_usd']) == int(fields['value']) > 0, 'native_tuple')
        dest = options if bucket(title, side) == 'quarantine' else plain
        need(sid not in dest, 'duplicate_within_class')
        dest[sid] = (r, fields)
    return plain, options


def compare(left, right, collided):
    x, fields = left
    y, updated = right
    need(fields == updated and x['ordinal'] == y['ordinal'], 'changed_native')
    expected = 'hold_identity' if collided else 'unchanged'
    need(x['review_event'] == y['review_event'] == expected and
         x['holds'] == (MULTI if collided else []) and not y['holds'], 'unexpected_hold')
    if collided:
        need(fields['titleOfClass'] == 'Common Stock', 'collision_scope')


def match_options(before, after):
    need(len(before) == 14 and len(after) == 13 and
         set(before)-set(after) == {'cusip:571903202'} and not set(after)-set(before)
         and all('putCall' not in fields for r, fields in before.values())
         and Counter(f.get('putCall') for r,f in after.values()) == {'Call':10,'Put':3},
         'option_partition')
    # Same underlying CUSIP is not evidence of the same options contract.
    return [dict(underlying=sid, original_ordinal=before[sid][0]['ordinal'],
                 replacement_ordinal=after[sid][0]['ordinal'] if sid in after else None,
                 observation='side_missing_in_original' if sid in after else 'option_class_absent_in_restatement',
                 contract_match=None, trade_date=None, canonical_eligible=False)
            for sid in sorted(before)]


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
    (left, old), (right, new) = [
        separate([r for r in rows if r['accession']==a], native(root,a), a)
        for a in (ORIGINAL, REPLACEMENT)]
    exceptions = match_options(old, new)
    collisions = set(left) & set(old)
    need(len(left) == 107 and set(left) == set(right) and len(collisions) == 8
         and set(right) & set(new) == collisions - {'cusip:571903202'}, 'non_option_partition')
    lineage, current, rejected, dispositions = [], [], [], []
    for sid in sorted(left):
        compare(left[sid], right[sid], sid in collisions)
        x, fields = left[sid]
        y, _ = right[sid]
        after = base.project(y, q, e)
        current.append(after)
        for r in (x,y):
            dispositions.append(dict(accession=r['accession'], source_row=r['ordinal'],
                                     prior_event=r['review_event'], prior_holds=r['holds'],
                                     disposition='prior_only' if r is x else 'review_only',
                                     canonical_eligible=False))
        lineage.append(dict(revision=after, original=x, security_class=y['class'],
                            matched_xml_fields=fields, shared_with_option=sid in collisions,
                            revision_xml=y['raw_source_ordinal_xml_sha256'],
                            original_acceptance=p['accepted_at'], revision_acceptance=q['accepted_at'],
                            first_public_disclosure_candidate=p['public_filing_date'],
                            latest_position_update_candidate=None, economic_event='unchanged',
                            filing_header_effectiveness=q['public_filing_date'],
                            effective_date=None, trade_date=None, canonical_eligible=False))
    for group in (old,new):
        for r, fields in group.values():
            rejected.append(dict(source=r, xml=fields, reason='option_class_excluded',
                                 canonical_eligible=False))
            dispositions.append(dict(accession=r['accession'], source_row=r['ordinal'],
                                     prior_event=r['review_event'], prior_holds=r['holds'],
                                     disposition='option_hold', canonical_eligible=False))
    need(set(pins.unique(dispositions)) == {(a,i) for a,n in [(ORIGINAL,121),(REPLACEMENT,120)]
                                           for i in range(1,n+1)}, 'source_coverage')
    need(sum(Decimal(r['value_usd']) for r in current)==8018112179, 'non_option_total')
    for m,group in ((p,old),(q,new)):
        need(8018112179 + sum(int(fields['value']) for r,fields in group.values()) ==
             m['reported_full_table_value_total'], 'table_value')
    by_reporter = sorted(current, key=lambda r: (r['reporter_id'], r['source_row']))
    by_security = sorted(current, key=lambda r: (r['security_id'], r['reporter_id']))
    queries = []
    for day in (window['previous_day'], window['filing_day'], '2026-12-29'):
        found = [r for r in by_reporter if r['reporter_id'] == REPORTER and r['filing_date'] <= day]
        reverse = [r for sid in sorted(right) for r in by_security
                   if r['security_id'] == sid and r['filing_date'] <= day]
        need(pins.unique(found) == pins.unique(reverse) and
             len(found) == (0 if day == window['previous_day'] else 107), 'reciprocal')
        queries.append(dict(cutoff=day, source_keys=[pins.identify(r) for r in found]))
    rollback = [dict(accession=r['accession'], source_row=r['source_row'],
                     tuple_sha256=pins.sha(json.dumps(r, sort_keys=True).encode())) for r in current]
    tables = dict(filings=filings, lineage=lineage, queries=queries, option_groups=exceptions,
                  dispositions=dispositions, windows=window, by_security=by_security,
                  by_reporter=by_reporter, rollback_keys=rollback, rejected=rejected)
    out.mkdir()
    hashes = {}
    for name, data in tables.items():
        path = out/(name+'.json')
        path.write_text(json.dumps(data, sort_keys=True, separators=(',', ':'))+'\n')
        hashes[path.name] = b.file_sha(path)
    receipt = dict(main=MAIN, ledger_sha256=LEDGER, market=asset, scan=scan, sha256=hashes,
                   domain='firm', form_number=FORM, screened_pairs=len(pairs), screened_rows=len(rows),
                   selected_source_rows=len(dispositions), prior_only=len(left), review_only=len(current),
                   class_collisions=len(collisions), non_option_usd=8018112179,
                   proposed_pilots={k:sum(r['security_id']=='cusip:'+v for r in current)
                                    for k,v in pins.PILOTS.items()},
                   rejected_source_rows=len(rejected), canonical_admissions=0, release_enabled=False)
    (out/'receipt.json').write_bytes(prior.raw.enc(receipt))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ('root', 'out', '--ledger', '--parquet'):
        cli.add_argument(key, type=Path)
    build(**vars(cli.parse_args()))
