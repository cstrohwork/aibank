import tempfile,unittest
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import stage_mnb_amundi_catalogue as a
def fixture(r):
 return ' '.join([r.fund,a.MANAGER,'2026. augusztus 27.','2025.12.31','2026.06.30','Érték (HUF)','magyar forint',*(f'„{series}” sorozat'+(' (nem aktív sorozat)' if series in r.inactive_series else '')+(' ISIN ' if r.bare_isin_label else ' ISIN kódja: ')+isin for series,isin in (('A',r.unit_isin),)+r.additional_unit_classes),*(f'{x:,}'.replace(',',' ') for x in r.nav+r.totals)])+'\nIV.     Az értékpapírállomány összetétele\nISIN 2025.12.31 2026.06.30\nIssuer One - US67066G1040   US67066G1040   100   0    P\nFund unit   HU0000706635   0   250   P\nV.  Elemzés\n'
class Test(unittest.TestCase):
 def setUp(self):
  self.r=replace(a.PREVIOUS_REPORTS[3],row_count=2,totals=(100,250),nav=(110,260),type_change_period=None)
 def test_layout_heading_and_duplicate_isin_in_label(self):
  f=a.parse_text(self.r,fixture(self.r));self.assertEqual([x['reported_isin'] for x in f['reported_rows']],['US67066G1040','HU0000706635'])
 def test_fail_closed_wrong_total_or_duplicate(self):
  t=fixture(self.r)
  with self.assertRaises(ValueError):a.parse_text(self.r,t.replace('100   0','101   0'))
  with self.assertRaises(ValueError):a.parse_text(self.r,t.replace('HU0000706635','US67066G1040'))
  with self.assertRaises(ValueError):a.parse_text(self.r,t.replace('2025.12.31','2025.12.30'))
 def test_no_row_inferred_from_unit_metadata(self):
  f=dict(**a.parse_text(self.r,fixture(self.r)),record_id=self.r.record_id,attachment_id=self.r.attachment,source_record_key=self.r.key,source_url=a.ROOT+'/kozzetetelek?viewid='+self.r.record_id,attachment_url=self.r.url,document_origin='Eredeti',publication_display_local='2026.08.27. 17:54:06',publication_display_timezone=None,raw_metadata_sha256='a'*64,raw_metadata_bytes=1,raw_pdf_sha256='b'*64,raw_pdf_bytes=1,retrieved_at='2026-12-23T23:00:00+00:00',source_vintage_available_from='2026-12-23T23:00:00+00:00',source_payload_kind='transformed_redacted_factual_extract')
  with tempfile.TemporaryDirectory() as td:
   root=Path(td);q=a.stage(f,root);self.assertEqual(q,a.stage(f,root));self.assertEqual(q['counts']['positions'],2);self.assertEqual(q['counts']['quarantined'],4);self.assertEqual(q['counts']['securities'],2)
   import json
   rows=[json.loads(x) for x in (root/q['bundle']/'positions.jsonl').read_text().splitlines()]
   self.assertTrue(all(x['shares'] is None and x['native_currency'] is None and x['market_value'] is None and x['ultimate_parent_id'] is None for x in rows))
   self.assertEqual(len({x['holder_observation_id'] for x in rows}),1)
 def test_exact_known_missing_label_preserves_identifier_only(self):
  r=replace(a.PREVIOUS_REPORTS[0],row_count=2,totals=(100,250),nav=(110,260),strategy_date=None)
  f=fixture(r).replace('Fund unit   HU0000706635','                               LU1681041205')
  rows=a.parse_text(r,f)['reported_rows'];self.assertIsNone(rows[1]['reported_security_name']);self.assertEqual(rows[1]['reported_isin'],'LU1681041205')
  with self.assertRaises(ValueError):a.parse_text(r,f.replace('LU1681041205','HU0000706635'))
 def test_multiple_classes_are_metadata_not_multiple_portfolios(self):
  r=replace(a.PREVIOUS_REPORTS[2],row_count=2,totals=(100,250),nav=(110,260))
  f=a.parse_text(r,fixture(r))
  self.assertEqual([(c['reported_series'],c['reported_isin']) for c in f['reported_unit_share_classes']],[('A','HU0000715248'),('I','HU0000711296')])
  self.assertEqual(len(f['reported_rows']),2)
  with self.assertRaises(ValueError):a.parse_text(r,fixture(r).replace('„I”','„C”'))
 def test_type_change_period_is_not_a_date(self):
  r=replace(a.PREVIOUS_REPORTS[3],row_count=2,totals=(100,250),nav=(110,260))
  t=fixture(r)+' 2026. I. félév során alapok alapja helyett vegyes értékpapíralap'
  f=a.parse_text(r,t);self.assertEqual(f['reported_fund_type_change_period'],'2026H1')
  self.assertIsNone(f['reported_fund_name_strategy_change_effective_date'])
  with self.assertRaises(ValueError):a.parse_text(r,fixture(r))
 def test_no_reacquire_predecessor(self):
  for i in ('934804','934805','934806','934807','934808','934809','934810'):
   with self.assertRaises(ValueError):a.get(a.ROOT+'/downloadkozzetetel?did='+'K433089/2026'+'&id='+i)

 def test_inactive_class_explicit_not_another_portfolio(self):
  r=replace(a.PREVIOUS_REPORTS[4],row_count=2,totals=(100,250),nav=(110,260))
  t=fixture(r);f=a.parse_text(r,t)
  self.assertEqual([(c['reported_isin'],c['active']) for c in f['reported_unit_share_classes']],[('HU0000726211',True),('HU0000726229',False)])
  self.assertEqual(len(f['reported_rows']),2)
  with self.assertRaises(ValueError):a.parse_text(r,t.replace(' (nem aktív sorozat)',''))
 def test_bare_isin_label_explicit_and_fail_closed(self):
  r=replace(a.PREVIOUS_REPORTS[5],row_count=2,totals=(100,250),nav=(110,260))
  t=fixture(r)
  self.assertEqual(a.parse_text(r,t)['reported_unit_share_classes'][0]['reported_isin'],'HU0000721931')
  with self.assertRaises(ValueError):a.parse_text(r,t.replace('„A” sorozat ISIN','„I” sorozat ISIN'))
 def test_pinned_disjoint_catalogue(self):
  self.assertEqual({r.attachment for r in a.REPORTS},{'934827','934828'})
  self.assertEqual(sum(r.row_count for r in a.REPORTS),168)
  self.assertFalse({r.attachment for r in a.REPORTS}&{r.attachment for r in a.PREVIOUS_REPORTS})
 def test_second_catalogue_class_and_currency(self):
  for r in a.PREVIOUS_REPORTS[-6:-4]:
   q=replace(r,row_count=2,totals=(100,250),nav=(110,260))
   f=a.parse_text(q,fixture(q))
   self.assertEqual([(c['reported_series'],c['active']) for c in f['reported_unit_share_classes']],[('A',True),('C',False),('I',True)])
   self.assertEqual(f['valuation_currency'],'HUF')
   self.assertEqual(len(f['reported_rows']),2)
   self.assertIn('K433095/2026',r.url)
   with self.assertRaises(ValueError):a.parse_text(q,fixture(q).replace(' (nem aktív sorozat)',''))
 def test_new_reports_active_classes_and_explicit_type_date(self):
  r=replace(a.PREVIOUS_REPORTS[-4],row_count=2,totals=(100,250),nav=(110,260))
  t=fixture(r)+' 2026.01.19-i hatállyal változott az Alap típusa, a korábbi alapok alapja helyett értékpapíralap lett.'
  f=a.parse_text(r,t)
  self.assertEqual([(x['reported_series'],x['active']) for x in f['reported_unit_share_classes']],[('A',True),('C',False),('D',True),('I',False)])
  self.assertEqual(f['reported_fund_type_change_effective_date'],'2026-01-19')
  self.assertIsNone(f['reported_fund_name_strategy_change_effective_date'])
  with self.assertRaises(ValueError):a.parse_text(r,t.replace('2026.01.19','2026.01.20'))
  q=replace(a.PREVIOUS_REPORTS[-3],row_count=2,totals=(100,250),nav=(110,260))
  self.assertEqual([(x['reported_series'],x['active']) for x in a.parse_text(q,fixture(q).replace('(nem aktív sorozat)','(Nem aktív sorozat)'))['reported_unit_share_classes']],[('A',True),('C',False),('I',True)])
 def test_adjacent_identifier_exact_allowlist_and_fund_class_candidate(self):
  r=replace(a.PREVIOUS_REPORTS[-3],row_count=2,totals=(100,250),nav=(110,260))
  t=fixture(r).replace('Issuer One - US67066G1040   US67066G1040','Source labelDE000A0H08J9').replace('HU0000706635','HU0000706668')
  f=a.parse_text(r,t)
  self.assertEqual(f['reported_rows'][0]['reported_isin'],'DE000A0H08J9')
  self.assertEqual(f['reported_rows'][1]['reported_cross_fund_unit_class_candidate']['source_record_key'],'K433095/2026:934823')
  with self.assertRaises(ValueError):a.parse_text(r,t.replace('Source labelDE000A0H08J9','Source labelUS67066G1040'))
  self.assertEqual(len(f['reported_rows']),2)
 def test_no_reacquire_previous_block2(self):
  for r in a.PREVIOUS_REPORTS[-6:]:
   with self.assertRaises(ValueError):a.get(r.url)
 def test_bond_reports_separate_issuance_counts_and_series_status(self):
  for r in a.PREVIOUS_REPORTS[-2:]:
   q=replace(r,row_count=2,totals=(100,250),nav=(110,260))
   base=fixture(q)
   t=base+' '.join(isin+' '+' '.join(f'{v:,}'.replace(',',' ') for v in vals) for isin,vals in a.UNIT_COUNTS[q.attachment].items())
   f=a.parse_text(q,t)
   self.assertEqual(len(f['reported_rows']),2)
   self.assertEqual(len(f['reported_fund_unit_issuance_counts']),3)
   self.assertEqual(len(f['reported_unit_share_classes']),4)
   if q.attachment=='934824':
    c=next(x for x in f['reported_unit_share_classes'] if x['reported_isin']=='HU0000706635')
    self.assertTrue(c['active'])
    self.assertEqual(f['reported_fund_unit_issuance_counts'][-1]['reported_units_outstanding_by_date']['2026-06-30'],0)
   with self.assertRaises(ValueError):a.parse_text(q,base)
 def test_final_reports_explicit_issuance_and_variant_labels(self):
  for r in a.REPORTS:
   q=replace(r,row_count=2,totals=(100,250),nav=(110,260))
   base=fixture(q)
   if q.attachment=='934827':base=base.replace('ISIN kódja:', 'Névértéke: 1 (egy),-Ft ISIN azonosító:')
   if q.attachment=='934828':base=base.replace('” sorozat','”sorozat')
   t=base+' '+ ' '.join(isin+' '+' '.join(f'{v:,}'.replace(',',' ') for v in vals) for isin,vals in a.UNIT_COUNTS[q.attachment].items())
   f=a.parse_text(q,t)
   self.assertEqual(len(f['reported_rows']),2)
   self.assertEqual(len(f['reported_fund_unit_issuance_counts']),len(a.UNIT_COUNTS[q.attachment]))
   self.assertEqual([x['reported_series'] for x in f['reported_unit_share_classes'] if not x['active']],['I'])
   with self.assertRaises(ValueError):a.parse_text(q,base)
   if q.attachment=='934827':
    with self.assertRaises(ValueError):a.parse_text(q,t.replace('ISIN azonosító','ISIN kódja'))
 def test_final_adjacent_exact_allowlist(self):
  r=replace(a.REPORTS[0],row_count=2,totals=(100,250),nav=(110,260))
  t=fixture(r).replace('ISIN kódja:', 'Névértéke: 1 (egy),-Ft ISIN azonosító:').replace('Issuer One - US67066G1040   US67066G1040','source labelDE000A2QP4D2')
  t+=' '+ ' '.join(isin+' '+' '.join(f'{v:,}'.replace(',',' ') for v in vals) for isin,vals in a.UNIT_COUNTS[r.attachment].items())
  self.assertEqual(a.parse_text(r,t)['reported_rows'][0]['reported_isin'],'DE000A2QP4D2')
  with self.assertRaises(ValueError):a.parse_text(r,t.replace('source labelDE000A2QP4D2','source labelUS67066G1040'))
 def test_wrapped_exact_value_and_identifier_pairs_fail_closed(self):
  r=a.REPORTS[0]
  for line in ('  LU0568582299  0    173 342 502    P','  LU0568582299'):
   lines=[line] if 'P' in line else [line,'  printed label continuation     0    173 342 502    P']
   f=a.wrapped_row(r,lines,0)
   self.assertEqual(f['reported_values'],[0,173342502])
   self.assertIsNone(f['reported_security_name'])
  with self.assertRaises(ValueError):a.wrapped_row(r,['LU0568582299','label    0    173 342 503    P'],0)
  with self.assertRaises(ValueError):a.wrapped_row(r,['LU0568582299','other ID US67066G1040   0    173 342 502'],0)
  with self.assertRaises(ValueError):a.wrapped_row(r,['0    173 342 502','LU0568582299','0    173 342 502'],1)
 def test_portal_exact_date_and_catalogue_count(self):
  names=[r.filename for r in a.REPORTS]+[f'Amundi_Fund{i}_Feleves_jelentes_20260630'+('_' if i==0 else '')+'.pdf' for i in range(6)]
  raw=(' '.join([a.RECORD,a.REG,'Amundi','2026.I.féléves','hu-HU','Eredeti','Publikálás dátuma : 2026.08.27. 17:59:25',*names,*[r.attachment for r in a.REPORTS]])).encode()
  self.assertEqual(a.parse_meta(raw),'2026.08.27. 17:59:25')
  with self.assertRaises(ValueError):a.parse_meta(raw.replace(b'17:59:25',b'17:59:26'))
  with self.assertRaises(ValueError):a.parse_meta(raw.replace(names[-1].encode(),b''))
if __name__=='__main__':unittest.main()
