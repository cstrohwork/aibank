"""Source-only restatement lineage witness, never a canonical admission."""
import collections, re

def review_pair(expected_accessions, roster, original, amendment, before, after):
    reasons=[]
    ids=[r['accession'] for r in roster]
    if len(ids)!=len(set(ids)) or len(expected_accessions)!=len(set(expected_accessions)) or set(ids)!=set(expected_accessions) or not all(x in ids for x in (original['accession'],amendment['accession'])):reasons.append('incomplete_or_duplicate_roster')
    if len([r for r in roster if r['form']=='N-PX/A'])!=1 or original['form']!='N-PX' or amendment['form']!='N-PX/A' or amendment['amendment']!=['Y','1','RESTATEMENT'] or original['amendment']!=[] or original['date']>=amendment['date']:reasons.append('amendment_lineage_uncertain')
    def identity(r):return tuple(r[k] for k in ('cik','file_number','person','lei','period','report_type','registrant_type'))
    if identity(original)!=identity(amendment) or not all(identity(original)) or original['period']!='2026-06-30' or original['report_type']!='FUND VOTING REPORT' or original['registrant_type']!='RMIC':reasons.append('cover_identity_or_period_conflict')
    if any(r['manager_definitions'] or r['manager_count'] not in (None,'0') or r['explanatory']!=['N'] for r in (original,amendment)):reasons.append('manager_or_explanatory_scope')
    def valid_series(r):
        s=r['declared_series'];return len(s)==1 and re.fullmatch(r'S[0-9]{9}',s[0]) and r['header_series']==s and r['sgml_series']==s and r['series_count']==1
    s=original['declared_series'];target=s[0] if len(s)==1 else None
    if not valid_series(original) or not valid_series(amendment) or s!=amendment['declared_series']:reasons.append('declaration_mismatch')
    others=[r for r in roster if r['accession'] not in (original['accession'],amendment['accession'])]
    if target is not None and (any(target in r['declared_series'] or target in r['ballot_series'] for r in others) or len([r for r in roster if target in r['declared_series']])!=2):reasons.append('competing_series_report')
    wrong=set(original['ballot_series'])
    if len(wrong)!=1 or target in wrong or amendment['ballot_series']!=[target] or any(r['series']!=list(wrong) for r in before) or any(r['series']!=[target] for r in after):reasons.append('series_label_not_uniformly_corrected')
    if not before or len(before)!=len(after) or any(x['without_series']!=y['without_series'] for x,y in zip(before,after)):reasons.append('non_series_ballot_payload_changed')
    if any(x['conflict'] or x['manager_tokens'] for x in before+after) or any(r['held'] or r['source_sql_mismatch'] for r in (original,amendment)):reasons.append('source_row_gate_not_clean')
    return {'decision':'source_confirmed_series_label_correction_review_only' if not reasons else 'hold_for_amendment_scope_review','reasons':sorted(set(reasons)),'rows':len(after),'new_canonical_admissions':0,'new_annual_admissions':0}
