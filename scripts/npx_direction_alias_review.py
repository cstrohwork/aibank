#!/usr/bin/env python3
"""Source-specific diagnostic for clearly spelled one-year aliases in N-PX.

No canonical parser integration, vote/eligibility inference, or admission.
The candidate is restricted to an explicitly stated pay-frequency proposal
and a single split exactly matching positive reported shares.
"""
from decimal import Decimal, InvalidOperation

def candidate_one_year(description, reported_voted, splits):
    desc=' '.join((description or '').upper().split())
    if 'FREQUENCY' not in desc or not ('SAY ON PAY' in desc or 'COMPENSATION' in desc):
        return None
    if len(splits)!=1:
        return None
    split=splits[0]
    label=' '.join((split.get('howVoted') or '').upper().split())
    if label not in {'1-YEAR','1 YR','1YR'}:
        return None
    try:
        total=Decimal(reported_voted); amount=Decimal(split.get('sharesVoted'))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not total.is_finite() or not amount.is_finite() or total<=0 or total!=amount:
        return None
    return 'ONE_YEAR'
