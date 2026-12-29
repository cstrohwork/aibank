"""Accession-pinned scope-review overlay; does not alter the strict or serving guard.

This deliberately only examines an already retained, exact complete JP Morgan
pair and a known set of 13 consecutive literal ASCII-space collapses.
No generalized normalization, no modification of persistent source or SQL,
and no annual/canonical admission. Independent release QA is still mandatory.
"""
import copy,re
from restatement_guard import assess, BALLOT

PRE='0001193125-26-346144'
SUC='0001193125-26-375673'
ORDS=(304,*range(899,911))
TAG='{'+BALLOT+'}voteDescription'
MODE='explicit_sponsor_isin_addition'

def narrow_review(expected,roster,original,successor,cover0,cover1,ballots0,ballots1):
    raw=assess(expected,roster,original,successor,cover0,cover1,ballots0,ballots1,MODE)
    out={'mode':'pinned_ASCII_space_collapse_scope_review_only','predecessor':original.get('accession'),
         'successor':successor.get('accession'),'strict_decision':raw['decision'],
         'strict_reasons':raw['reasons'],'review_decision':'hold_for_restatement_scope',
         'reasons':[],'exact_deltas':[],'annual_admissions':0,'canonical_admissions':0,
         'identity_release_gate':'not_independently_accepted','production':False}
    if (original.get('accession'),successor.get('accession'))!=(PRE,SUC):
        out['reasons'].append('unsupported_accession_pair');return out
    if raw['reasons']!=['unexpected_non_added_ballot_change']:
        out['reasons'].append('strict_non_description_gate_not_clean');return out
    if len(ballots0)!=1005 or len(ballots1)!=1005:
        out['reasons'].append('complete_pinned_roster_required');return out
    # Only a scratch deep copy is changed, solely for strict-guard comparison.
    projected=copy.deepcopy(ballots1)
    changed=[]
    for i,(a,b) in enumerate(zip(ballots0,projected),1):
        x=[v for v in a if v.tag==TAG];y=[v for v in b if v.tag==TAG]
        if len(x)!=1 or len(y)!=1 or len(x[0]) or len(y[0]):
            out['reasons'].append('description_path_or_cardinality_conflict');return out
        u,v=x[0].text or '',y[0].text or ''
        if u==v:continue
        # No trimming, no Unicode-space handling, no case, punctuation, or
        # token changes. Only removing redundant ASCII spaces is permitted.
        if not u or not v or i not in ORDS or re.sub(r' {2,}', ' ',u)!=v or u==v:
            out['reasons'].append('not_exact_pinned_space_collapse');return out
        changed.append(i);out['exact_deltas'].append({'ordinal':i,'original':u,'successor':v})
        y[0].text=u
    if tuple(changed)!=ORDS:
        out['reasons'].append('exact_pinned_delta_roster_missing');return out
    projected_result=assess(expected,roster,original,successor,cover0,cover1,ballots0,projected,MODE)
    out['projected_strict_result']=projected_result
    if projected_result['reasons'] or projected_result['source_rows']!=1005 or projected_result['counts'].get('non_added_payload_identical')!=1005:
        out['reasons'].append('additional_non_permitted_difference');return out
    out['review_decision']='whole_roster_space_collapse_supported_REVIEW_ONLY'
    return out
