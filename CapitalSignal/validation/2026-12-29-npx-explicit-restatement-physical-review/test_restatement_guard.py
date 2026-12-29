import copy,gzip,json,pathlib,unittest
from manager_scope import read_documents,local
from restatement_guard import assess,valid_isin,id_check
P=pathlib.Path(__file__).resolve().parent
J=('0001193125-26-346142','0001193125-26-375078','explicit_sponsor_isin_addition')
D=('0001193125-26-362799','0001193125-26-364635','signatory_only')
G=('0002000324-26-003515','0002000324-26-004340','unsupported_series_scope_conflicted_source')
scopes={x['accession']:x for x in json.loads((P/'review.json').read_text())['scopes']}
def context(pair):
 a,b,mode=pair;ca,ba=read_documents(gzip.decompress((P/'originals'/f'{a}.txt.gz').read_bytes()));cb,bb=read_documents(gzip.decompress((P/'originals'/f'{b}.txt.gz').read_bytes()))
 s,t=copy.deepcopy(scopes[a]),copy.deepcopy(scopes[b]);return [[a,b],[s,t],s,t,ca,cb,ba,bb,mode]
def elem(n,k):return next(x for x in n.iter() if local(x)==k)
def check(args,want=None):
 r=assess(*args);assert r['canonical_admissions']==r['annual_admissions']==0
 if want:assert r['decision']=='hold_for_restatement_scope' and want in r['reasons'],r
 return r
class TestSourceRestatementGuard(unittest.TestCase):
 def test_actual_explicit_sponsor_isin_pass(self):self.assertEqual(check(context(J))['decision'],'exact_explicit_restatement_scope_supported_review_only')
 def test_actual_signatory_pass(self):self.assertEqual(check(context(D))['decision'],'exact_explicit_restatement_scope_supported_review_only')
 def test_actual_held_pair(self):check(context(G),'source_or_sql_gate_not_clean')
 def test_roster_omission(self):x=context(J);x[0]=[J[0]];check(x,'incomplete_or_competing_roster')
 def test_competing_roster(self):x=context(D);x[1].append(dict(x[2],accession='third'));check(x,'incomplete_or_competing_roster')
 def test_mismatched_period(self):x=context(D);x[3]['period']='2025-06-30';check(x,'cycle_or_existing_admission_conflict')
 def test_held_original(self):x=context(J);x[2]['held']=True;check(x,'source_or_sql_gate_not_clean')
 def test_physical_sql_missing(self):x=context(D);x[3]['physical_sql_exact']=False;check(x,'source_or_sql_gate_not_clean')
 def test_numeric_conflict(self):x=context(J);x[3]['numeric_conflicts']=1;check(x,'source_or_sql_gate_not_clean')
 def test_manager_omission(self):x=context(D);x[3]['manager_mismatch_rows']=1;check(x,'source_or_sql_gate_not_clean')
 def test_wrong_cover_number(self):x=context(J);elem(x[5],'fileNumber').text='811-99999';check(x,'unexpected_cover_change')
 def test_competing_note(self):x=context(J);e=elem(x[5],'explanatoryNotes');e.text=e.text.replace(J[0],'0000000000-26-000001');check(x,'explicit_source_lineage_or_explanation_mismatch')
 def test_original_explanation_truncated(self):x=context(J);e=elem(x[5],'explanatoryNotes');e.text=e.text[:600];check(x,'explicit_source_lineage_or_explanation_mismatch')
 def test_ballot_ordinal_removed(self):x=context(J);x[7].pop();check(x,'ballot_roster_count_changed')
 def test_ballot_quantity_changed(self):x=context(J);elem(x[7][0],'sharesVoted').text='1';check(x,'unexpected_non_added_ballot_change')
 def test_new_sponsor_invalid(self):x=context(J);elem(x[7][0],'voteSource').text='UNKNOWN';check(x,'invalid_or_non_additive_identifier_sponsor')
 def test_new_isin_invalid(self):x=context(J);elem(x[7][0],'isin').text='US0000000001';check(x,'invalid_or_non_additive_identifier_sponsor')
 def test_different_valid_US_ISIN(self):x=context(J);elem(x[7][0],'isin').text='US67066G1040';check(x,'identifier_pair_conflict')
 def test_duplicate_added_field(self):x=context(J);x[7][0].append(copy.deepcopy(elem(x[7][0],'isin')));check(x,'invalid_or_non_additive_identifier_sponsor')
 def test_series_change(self):x=context(J);elem(x[7][0],'voteSeries').text='S000000001';check(x,'ballot_series_scope_conflict')
 def test_signatory_quantity_changed(self):x=context(D);elem(x[7][0],'sharesVoted').text='1';check(x,'non_signatory_payload_change')
 def test_signatory_date_changed(self):x=context(D);elem(x[5],'txAsOfDate').text='08/26/2026';check(x,'signatory_date_changed')
 def test_printed_signature_mismatch(self):x=context(D);elem(x[5],'txPrintedSignature').text='Other';check(x,'signatory_change_not_exact')
 def test_guard_not_identity(self):r=check(context(J));self.assertEqual(r['identity_release_gate'],'not_independently_accepted')
if __name__=='__main__':unittest.main()
