"""Bind held-review cumulative provenance to the exact independently replayed ledger.

Old receipts are immutable. A prior stale top-level field is recorded as rejected
metadata, never treated as proof of the prior archive or as the new source.
"""
import re

FIELDS = {
    'archive_git': 'archive_git', 'archive_sha256': 'archive_sha256',
    'archive_bytes': 'archive_bytes', 'all_archive_records': 'archive_total',
    'main_commit': 'main_commit', 'shared_calendar_NPX': 'shared_calendar_count',
    'known_candidate_accessions': 'known', 'loaded': 'loaded', 'holds': 'held',
    'as_filed_proposals': 'as_filed', 'annual_gated_proposals': 'annual_gated',
}
ARCHIVE_FIELDS = ('archive_git', 'archive_sha256', 'archive_bytes', 'all_archive_records')
PRIOR_FIELDS = {
    'archive_git': 'prior_archive_git', 'archive_sha256': 'prior_archive_sha256',
    'archive_bytes': 'prior_archive_bytes', 'archive_total': 'prior_archive_total',
}
def require(condition, message):
    if not condition:
        raise ValueError(message)

def validate_ledger(ledger):
    for k, n in [('archive_git',40),('main_commit',40),('archive_sha256',64),
                 ('ledger_sha256',64),('root_sha256',64),('dir_sha256',64),('pack_sha256',64)]:
        require(isinstance(ledger.get(k),str) and re.fullmatch(r'[0-9a-f]{%d}' % n,ledger[k]), 'invalid '+k)
    for k in ('archive_bytes','archive_total','shared_calendar_count','isolated_count',
              'known','loaded','held','annual_gated','as_filed'):
        require(type(ledger.get(k)) is int and ledger[k]>=0, 'invalid count '+k)
    require(ledger['archive_bytes']>0 and ledger['archive_total']>=ledger['shared_calendar_count'], 'invalid archive sizes')
    require(ledger['known']==ledger['shared_calendar_count']+ledger['isolated_count']==ledger['loaded']+ledger['held'], 'ledger coverage conservation failed')
    require(ledger['annual_gated']<=ledger['as_filed'], 'invalid proposal coverage')

def top(ledger):
    return {k:ledger[v] for k,v in FIELDS.items()}

def validate_receipt(receipt, ledger):
    validate_ledger(ledger)
    require(receipt.get('ledger_readback')==ledger, 'nested ledger differs')
    for key, expected in top(ledger).items():
        require(receipt.get(key)==expected and type(receipt[key]) is type(expected), 'stale or invalid top-level '+key)

def bind_archive_provenance(cumulative, ledger, prior_receipt, prior_ledger, prior_receipt_sha256):
    validate_ledger(ledger)
    validate_ledger(prior_ledger)
    require(isinstance(prior_receipt_sha256,str) and re.fullmatch(r'[0-9a-f]{64}',prior_receipt_sha256), 'invalid prior receipt digest')
    require(prior_receipt.get('ledger_readback')==prior_ledger, 'prior nested readback not the supplied verified ledger')
    for key, witness in PRIOR_FIELDS.items():
        require(ledger.get(witness)==prior_ledger[key], 'prior archive witness differs: '+key)
    # This recovery is narrowly for a proven unchanged shared N-PX catalogue.
    for key in ('shared_calendar_additions','shared_calendar_removals','shared_calendar_changed_records'):
        require(type(ledger.get(key)) is int and ledger[key]==0, 'shared catalogue changed; reconcile instead of reusing ledger')
    for key in ('shared_calendar_count','isolated_count','known','loaded','held','annual_gated','as_filed','ledger_sha256','root_sha256','dir_sha256','pack_sha256'):
        require(ledger[key]==prior_ledger[key], 'ledger changes require separate reconciliation: '+key)
    mismatches = {k:{'recorded':prior_receipt.get(k),'verified':v}
                  for k,v in top(prior_ledger).items() if prior_receipt.get(k)!=v}
    require(set(mismatches)<=set(ARCHIVE_FIELDS), 'unexpected non-archive prior metadata discrepancy')
    corrected=dict(cumulative)
    corrected.update(top(ledger))
    corrected['ledger_readback']=dict(ledger)
    corrected['archive_provenance_recovery']={
        'prior_receipt_sha256': prior_receipt_sha256,
        'prior_recorded_top_level_archive': {k:prior_receipt.get(k) for k in ARCHIVE_FIELDS},
        'prior_independently_verified_archive': {k:top(prior_ledger)[k] for k in ARCHIVE_FIELDS},
        'rejected_prior_metadata_mismatches':mismatches,
        'current_top_level_matches_nested_readback':True,
        'scope':'Shared catalogue unchanged; no promoted or newly admitted rows.',
    }
    validate_receipt(corrected,ledger)
    return corrected
