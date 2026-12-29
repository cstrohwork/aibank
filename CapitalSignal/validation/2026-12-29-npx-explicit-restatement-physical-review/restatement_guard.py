"""Strict opt-in restatement-scope evidence. Never changes annual serving/admission.

Only the two explicitly adjudicated modes below may pass *scope review*. Caller
must pin exact originals, complete roster, immutable source/SQL, and independent
security/investor identity/metrics/release QA. A successful result is not that QA.
"""
from collections import Counter
import re
from datetime import datetime
from manager_scope import local, review_cover, review_ballot
COVER='http://www.sec.gov/edgar/npx'
BALLOT='http://www.sec.gov/edgar/document/npxproxy/informationtable'
def path(ns,*p):return tuple('{'+ns+'}'+v for v in p)
C=('edgarSubmission','formData','coverPage');S=('edgarSubmission','formData','signaturePage');H=('edgarSubmission','headerData')
AMEND_ALLOWED={path(COVER,*C,'amendmentInfo'),path(COVER,*C,'explanatoryInformation'),path(COVER,*H,'submissionType'),path(COVER,*S,'txAsOfDate')}
SIGNATURE_ALLOWED={path(COVER,*S,'txSignature'),path(COVER,*S,'txPrintedSignature')}
BALLOT_ALLOWED={path(BALLOT,'proxyTable','isin'),path(BALLOT,'proxyTable','voteSource')}
def tree(n,omit=frozenset(),parents=()):
 p=parents+(n.tag,)
 if p in omit:return None
 return [n.tag,sorted(n.attrib.items()),(n.text or '').strip(),[v for ch in n if (v:=tree(ch,omit,p)) is not None]]
def val(n,k):return [(x.text or '').strip() for x in n.iter() if local(x)==k and not len(x) and (x.text or '').strip()]
def direct(n,k):return [(x.text or '').strip() for x in n if x.tag=='{'+BALLOT+'}'+k and not len(x)]
def valid_isin(s):
 if not re.fullmatch(r'[A-Z]{2}[A-Z0-9]{9}[0-9]',s):return False
 digits=''.join(str(ord(c)-55) if c.isalpha() else c for c in s)
 total=0
 for i,d in enumerate(digits[::-1]):
  v=int(d)*(2 if i%2 else 1);total+=v//10+v%10
 return total%10==0

def valid_cusip(s):
 alpha='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#'
 if not re.fullmatch(r'[0-9A-Z*@#]{8}[0-9]',s) or s=='000000000':return False
 return sum((v:=alpha.index(c)*(1+i%2))//10+v%10 for i,c in enumerate(s[:-1]))%10==(-int(s[-1]))%10

def id_check(c,i):
 if not i.startswith(('US','CA')):return 'outside_US_CA_comparison'
 if not valid_isin(i) or not valid_cusip(i[2:11]):return 'invalid_embedded_identifier'
 if not valid_cusip(c):return 'missing_or_invalid_reported_cusip'
 return 'checksum_consistent_pair' if c==i[2:11] else 'discordant_pair'

def assess(expected,roster,original,amendment,cover0,cover1,ballots0,ballots1,mode):
 reasons=[];stats=Counter();ident=Counter()
 if mode not in ('explicit_sponsor_isin_addition','signatory_only'):reasons.append('unsupported_scope_mode')
 ids=[r['accession'] for r in roster];a,b=original,amendment
 if len(ids)!=2 or len(set(ids))!=2 or len(expected)!=2 or set(ids)!=set(expected) or set(ids)!={a['accession'],b['accession']}:reasons.append('incomplete_or_competing_roster')
 if a['form']!='N-PX' or b['form']!='N-PX/A' or a['date']>=b['date'] or val(cover0,'isAmendment') or val(cover1,'isAmendment')!=['Y'] or val(cover1,'amendmentNo')!=['1'] or val(cover1,'amendmentType')!=['RESTATEMENT']:reasons.append('unsupported_original_restatement_lineage')
 if any(s.get('held') or not s.get('physical_sql_exact') or s.get('numeric_conflicts') or s.get('manager_mismatch_rows') for s in (a,b)):reasons.append('source_or_sql_gate_not_clean')
 if any(s.get('period')!='2026-06-30' or s.get('canonical_admissions')!=0 or s.get('annual_admissions')!=0 for s in (a,b)):reasons.append('cycle_or_existing_admission_conflict')
 if any(a.get(k)!=b.get(k) or not a.get(k) for k in ('cik','file_number','report_type','registrant_type','period','filer_name')):reasons.append('cover_identity_conflict')
 if any(val(c,'liveTestFlag')!=['LIVE'] or val(c,'yearOrQuarter')!=['YEAR'] or val(c,'reportCalendarYear')!=['2026'] or val(c,'confidentialTreatment') not in ([],['N']) for c in (cover0,cover1)):reasons.append('cover_scope_unsupported')
 if any(review_cover(c)['count']!=0 or review_cover(c)['definitions'] or review_cover(c)['problems'] for c in (cover0,cover1)):reasons.append('included_manager_scope')
 # Cover equality with only path-exact administrative changes excluded; never strip arbitrary nested fields.
 allowed=AMEND_ALLOWED|(SIGNATURE_ALLOWED if mode=='signatory_only' else set())
 if mode=='signatory_only' and val(cover0,'txAsOfDate')!=val(cover1,'txAsOfDate'):reasons.append('signatory_date_changed')
 if tree(cover0,allowed)!=tree(cover1,allowed):reasons.append('unexpected_cover_change')
 if len(ballots0)!=len(ballots1) or not ballots0:reasons.append('ballot_roster_count_changed')
 if any(review_ballot(x,review_cover(c))['references'] or review_ballot(x,review_cover(c))['problems'] for c,bs in ((cover0,ballots0),(cover1,ballots1)) for x in bs):reasons.append('ballot_manager_scope')
 if mode=='signatory_only':
  if (a['report_type'],a['registrant_type'])!=('INSTITUTIONAL MANAGER VOTING REPORT','IM') or any(val(c,'idOfSeries') or val(c,'seriesId') for c in (cover0,cover1)):reasons.append('signatory_mode_requires_manager_only')
  if val(cover0,'explanatoryChoice')!=['N'] or val(cover0,'explanatoryNotes') or val(cover1,'explanatoryChoice')!=['Y'] or val(cover1,'explanatoryNotes')!=['The filing was amended to correct the name of the Dodge & Cox signatory; no other changes were made.']:reasons.append('signatory_explanation_not_exact')
  x0,x1=val(cover0,'txSignature'),val(cover1,'txSignature')
  if len(x0)!=1 or len(x1)!=1 or x0==x1 or x0!=val(cover0,'txPrintedSignature') or x1!=val(cover1,'txPrintedSignature'):reasons.append('signatory_change_not_exact')
  for x,y in zip(ballots0,ballots1):
   stats['full_payload_identical']+=int(tree(x)==tree(y))
   if tree(x)!=tree(y) or direct(x,'voteSeries') or direct(y,'voteSeries'):reasons.append('non_signatory_payload_change')
 elif mode=='explicit_sponsor_isin_addition':
  if (a['report_type'],a['registrant_type'])!=('FUND VOTING REPORT','RMIC'):reasons.append('sponsor_mode_requires_fund_series')
  declared=val(cover0,'idOfSeries')
  if len(declared)!=1 or not re.fullmatch(r'S[0-9]{9}',declared[0]) or any(val(c,'idOfSeries')!=declared or val(c,'seriesId')!=declared for c in (cover0,cover1)) or a.get('sgml_series')!=declared or b.get('sgml_series')!=declared:reasons.append('series_identity_conflict')
  note0,note1=val(cover0,'explanatoryNotes'),val(cover1,'explanatoryNotes')
  # Source explicitly identifies the predecessor accession, its filing date, the exact added fields,
  # and preserves the earlier substantive loan-voting explanation as the suffix.
  prefix=f"This amended annual report of proxy voting record (on Form N-PX/A) is being filed to restate the Registrants Form N-PX filing for the reporting period ended June 30, 2026, originally filed with the U.S. Securities and Exchange Commission on {datetime.fromisoformat(a['date']).strftime('%m/%d/%Y')}  (EDGAR Accession No.  {a['accession']} solely to disclose (i) whether matters were proposed by the issuer or by a security holder, and (ii) the International Securities Identification Number (ISIN) for the securities in the proxy voting record of the covered funds"
  if val(cover0,'explanatoryChoice')!=['Y'] or val(cover1,'explanatoryChoice')!=['Y'] or len(note0)!=1 or len(note1)!=1 or not note1[0].startswith(prefix) or note1[0][len(prefix):].strip()!=note0[0]:reasons.append('explicit_source_lineage_or_explanation_mismatch')
  for x,y in zip(ballots0,ballots1):
   if tree(x,BALLOT_ALLOWED)!=tree(y,BALLOT_ALLOWED):reasons.append('unexpected_non_added_ballot_change')
   else:stats['non_added_payload_identical']+=1
   # A child with wrong namespace/location cannot be accepted by the path-exact tree comparison.
   if direct(x,'isin') or direct(x,'voteSource') or len(direct(y,'isin'))!=1 or len(direct(y,'voteSource'))!=1 or direct(y,'voteSource')[0] not in ('ISSUER','SECURITY HOLDER') or not valid_isin(direct(y,'isin')[0]):reasons.append('invalid_or_non_additive_identifier_sponsor')
   else:
    stats['isin_added']+=1;stats['sponsor_added']+=1;stats[direct(y,'voteSource')[0]]+=1
    c=direct(y,'cusip');status=id_check(c[0] if len(c)==1 else '',direct(y,'isin')[0]);ident[status]+=1
    if status not in ('outside_US_CA_comparison','checksum_consistent_pair'):reasons.append('identifier_pair_conflict')
   if direct(x,'voteSeries')!=declared or direct(y,'voteSeries')!=declared:reasons.append('ballot_series_scope_conflict')
 return {'decision':'exact_explicit_restatement_scope_supported_review_only' if not reasons else 'hold_for_restatement_scope','mode':mode,'predecessor':a['accession'],'successor':b['accession'],'reasons':sorted(set(reasons)),'source_rows':len(ballots1),'counts':dict(stats),'identifier_checks':dict(ident),'identity_release_gate':'not_independently_accepted','canonical_admissions':0,'annual_admissions':0}
