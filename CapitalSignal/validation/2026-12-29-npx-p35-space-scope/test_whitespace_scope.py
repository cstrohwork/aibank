import copy,gzip,json,pathlib,unittest
from manager_scope import read_documents,local
from whitespace_scope import narrow_review,PRE,SUC,ORDS
P=pathlib.Path(__file__).resolve().parent.parent/'run34'
SCOPES={x['accession']:x for x in json.loads((P/'review.json').read_text())['scopes']}
def context(a=PRE,b=SUC):
 ca,ba=read_documents(gzip.decompress((P/'originals'/f'{a}.txt.gz').read_bytes()));cb,bb=read_documents(gzip.decompress((P/'originals'/f'{b}.txt.gz').read_bytes()))
 x,y=copy.deepcopy(SCOPES[a]),copy.deepcopy(SCOPES[b]);return [[a,b],[x,y],x,y,ca,cb,ba,bb]
def el(n,k):return next(x for x in n.iter() if local(x)==k)
def check(args,reason=None):
 r=narrow_review(*args);assert r['annual_admissions']==r['canonical_admissions']==0 and r['production'] is False
 if reason:assert r['review_decision']=='hold_for_restatement_scope' and reason in r['reasons'],r
 return r
class TestNarrowReview(unittest.TestCase):
 def test_exact_full_pair(self):
  x=context();original=el(x[7][303],'voteDescription').text;r=check(x);self.assertEqual(r['review_decision'],'whole_roster_space_collapse_supported_REVIEW_ONLY');self.assertEqual([v['ordinal'] for v in r['exact_deltas']],list(ORDS));self.assertEqual(el(x[7][303],'voteDescription').text,original);self.assertEqual(r['strict_decision'],'hold_for_restatement_scope')
 def test_substantive_other_pair(self):check(context('0001193125-26-360952','0001193125-26-375076'),'unsupported_accession_pair')
 def test_unicode_nbsp(self):x=context();e=el(x[7][303],'voteDescription');e.text=e.text.replace('McNabb III','McNabb\u00a0III');check(x,'not_exact_pinned_space_collapse')
 def test_tab(self):x=context();e=el(x[7][303],'voteDescription');e.text=e.text.replace('McNabb III','McNabb\tIII');check(x,'not_exact_pinned_space_collapse')
 def test_case(self):x=context();e=el(x[7][303],'voteDescription');e.text=e.text.replace('McNabb','MCNABB');check(x,'not_exact_pinned_space_collapse')
 def test_punctuation(self):x=context();e=el(x[7][303],'voteDescription');e.text=e.text.replace('F.','F');check(x,'not_exact_pinned_space_collapse')
 def test_missed_expected_ordinal(self):x=context();el(x[7][303],'voteDescription').text=el(x[6][303],'voteDescription').text;check(x,'exact_pinned_delta_roster_missing')
 def test_extra_ordinal(self):x=context();el(x[7][0],'voteDescription').text='Another description';check(x,'not_exact_pinned_space_collapse')
 def test_missing_field(self):x=context();x[7][303].remove(el(x[7][303],'voteDescription'));check(x,'description_path_or_cardinality_conflict')
 def test_renamed_namespace(self):x=context();el(x[7][303],'voteDescription').tag='{wrong}voteDescription';check(x,'description_path_or_cardinality_conflict')
 def test_duplicate_field(self):x=context();x[7][303].append(copy.deepcopy(el(x[7][303],'voteDescription')));check(x,'description_path_or_cardinality_conflict')
 def test_ballot_quantity(self):x=context();el(x[7][303],'sharesVoted').text='1';check(x,'additional_non_permitted_difference')
 def test_split_direction(self):x=context();e=el(x[7][303],'howVoted');e.text='AGAINST' if e.text!='AGAINST' else 'FOR';check(x,'additional_non_permitted_difference')
 def test_management_alignment(self):x=context();e=el(x[7][303],'managementRecommendation');e.text='AGAINST' if e.text!='AGAINST' else 'FOR';check(x,'additional_non_permitted_difference')
 def test_wrong_series(self):x=context();el(x[7][303],'voteSeries').text='S000000001';check(x,'strict_non_description_gate_not_clean')
 def test_wrong_predecessor(self):x=context();e=el(x[5],'explanatoryNotes');e.text=e.text.replace(PRE,'0000000000-26-000001');check(x,'strict_non_description_gate_not_clean')
 def test_missing_expected_roster(self):x=context();x[0]=[PRE];check(x,'strict_non_description_gate_not_clean')
 def test_held_source(self):x=context();x[2]['held']=True;check(x,'strict_non_description_gate_not_clean')
 def test_prior_annual_rows(self):x=context();x[3]['annual_admissions']=1;check(x,'strict_non_description_gate_not_clean')
 def test_missing_physical_gate(self):x=context();x[3]['physical_sql_exact']=False;check(x,'strict_non_description_gate_not_clean')
 def test_missing_ballot(self):x=context();x[7].pop(303);check(x,'strict_non_description_gate_not_clean')
 def test_invalid_sponsor(self):x=context();el(x[7][303],'voteSource').text='UNKNOWN';check(x,'strict_non_description_gate_not_clean')
if __name__=='__main__':unittest.main(verbosity=2)
