import json
import unittest
from datetime import date
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / 'CapitalSignal/data/international/source-inventory-freeze-candidate-20261223.json'

class TestInventoryCandidate(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(FILE.read_text())
        self.entries = self.doc['sources']
        self.by = {e['source_id']: e for e in self.entries}

    def test_no_false_release_or_coverage(self):
        self.assertEqual(self.doc['approval_state'], 'candidate_pending_supervisor_and_75_review_not_frozen')
        self.assertTrue(self.doc['source_only'])
        self.assertFalse(self.doc['canonical_release_verified'])
        self.assertIsNone(self.doc['global_market_ownership_denominator'])
        self.assertEqual(len(self.by), len(self.entries))
        for s in self.entries:
            self.assertIsNone(s['marketwide_ownership_denominator'])
            self.assertFalse(s['canonical_release_verified'])
            self.assertTrue(s['source_url'].startswith('https://'))
            self.assertTrue(s['evidence_urls'])
            self.assertTrue(all(x.startswith('https://') for x in s['evidence_urls']))
            self.assertTrue(s['license_conditions'])
            self.assertTrue(s['coverage_metrics'])
            if s['stage_state'] != 'bounded_source_stage':
                self.assertFalse(s['vintages'])
                self.assertTrue(all(m['processed'] == 0 for m in s['coverage_metrics']))
            else:
                self.assertIn(s['license_state'], ('permitted_attributed','conditional'))
                self.assertTrue(s['source_budget'])

    def test_same_grain_denominators_and_vintage_isolation(self):
        for s in self.entries:
            keys = [(m['unit'],m['scope'],m['as_of']) for m in s['coverage_metrics']]
            self.assertEqual(len(keys), len(set(keys)))
            for m in s['coverage_metrics']:
                date.fromisoformat(m['as_of'])
                self.assertTrue(m['detail'])
                for val in (m['denominator'], m['processed']):
                    self.assertTrue(val is None or type(val) is int and val >= 0)
                if m['denominator'] is not None and m['processed'] is not None:
                    self.assertLessEqual(m['processed'],m['denominator'])
            dates = [v['portfolio_as_of_date'] for v in s['vintages']]
            self.assertEqual(len(dates),len(set(dates)))
            for v in s['vintages']:
                date.fromisoformat(v['portfolio_as_of_date'])
                self.assertGreater(v['source_position_observations'],0)
                self.assertEqual(v['canonical_eligible_rows'],0)
                self.assertTrue(v['evidence_url'].startswith('https://'))
        fi=self.by['se_fi_ucits']
        self.assertEqual({v['portfolio_as_of_date']:v['source_position_observations'] for v in fi['vintages']},
                         {'2024-03-31':112489,'2024-06-30':111748,'2024-09-30':111408,'2024-12-31':110871,'2025-03-31':110999,'2025-06-30':111833,'2025-09-30':109382,'2025-12-31':112193,'2026-03-31':116720,'2026-06-30':122262,'2026-09-30':122224})
        self.assertEqual(fi['coverage_metrics'][1]['denominator'],4)
        self.assertEqual(fi['coverage_metrics'][1]['processed'],len([v for v in fi['vintages'] if v['portfolio_as_of_date'] >= '2025-12-31']))
        self.assertEqual(self.by['gb_eapf_quarterly']['coverage_metrics'][0]['processed'],3)
        self.assertEqual(self.by['gb_eapf_quarterly']['coverage_metrics'][1]['denominator'],3)
        self.assertEqual({v['portfolio_as_of_date']:v['source_position_observations'] for v in self.by['gb_eapf_quarterly']['vintages']},{'2025-12-31':4923,'2026-03-31':4204,'2026-06-30':4871})
        for source in ('se_fi_ucits','gb_eapf_quarterly','nz_super_direct'):
            for v in self.by[source]['vintages']:
                self.assertTrue(v['artifact_url'].startswith('https://github.com/'))
        ev=self.by['gb_eapf_quarterly']['vintages'][-1]
        self.assertIn('pre-correction',ev['retention_note'])
        self.assertEqual(ev['supersedes_interpretation_artifact_id'],17633621031)
        self.assertEqual(ev['source_requests'],0)
        self.assertEqual(ev['quarantine_entries'],4871)
        self.assertEqual(ev['prior_restricted_raw_artifact']['position_observations'],4381)
        self.assertIsNone(ev['original_public_filing_date'])
        self.assertIsNone(ev['native_currency'])
        self.assertTrue(ev['raw_vintage_unchanged'])

    def test_fsma_disjoint_frozen_link_progress(self):
        s=self.by['be_fsma_threshold']
        self.assertEqual(s['coverage_metrics'][0]['denominator'],107)
        self.assertEqual(s['coverage_metrics'][0]['processed'],107)
        self.assertEqual(s['coverage_metrics'][1]['denominator'],151)
        self.assertEqual(s['coverage_metrics'][1]['processed'],133)
        self.assertEqual(s['coverage_metrics'][2]['denominator'],724)
        self.assertEqual(s['coverage_metrics'][2]['processed'],645)
        receipts=s['batch_receipts']
        ids=[i for r in receipts for i in r['issuer_registry_ids']]
        self.assertEqual(len(ids),len(set(ids)))
        self.assertEqual(len(ids),107)
        self.assertEqual(sum(x['verified_issuer_documents'] for x in receipts),107)
        self.assertEqual(sum(x['staged_components'] for x in receipts),778)
        self.assertEqual({r['snapshot_overview_date'] for r in receipts},{'2026-12-22','2026-12-23'})
        self.assertEqual(s['temporal_correction']['artifact_id'],17696173626)
        self.assertEqual(s['temporal_correction']['positions_unchanged'],250)
        self.assertIsNone(s['temporal_correction']['portfolio_as_of_date'])
        self.assertTrue(s['temporal_correction']['raw_vintage_unchanged'])
        self.assertEqual(sum(x['canonical_eligible'] for x in s['batch_receipts']),0)
        self.assertEqual(receipts[-3]['prior_failed_preacquisition_receipt']['source_requests'],0)
        self.assertEqual(receipts[-3]['artifact_id'],17723601429)
        self.assertEqual(receipts[-2]['artifact_id'],17728371504)
        self.assertEqual(receipts[-2]['supersedes_interpretation_artifact_id'],17728001252)
        self.assertEqual(receipts[-2]['documents_with_notification_blocks'],11)
        self.assertEqual(receipts[-2]['empty_printed_overview_documents'],1)
        self.assertEqual(receipts[-2]['quarantine_entries'],35)
        self.assertEqual(receipts[-2]['recovery_source_requests'],0)
        self.assertTrue(receipts[-2]['raw_vintage_unchanged'])
        self.assertEqual(receipts[-2]['prior_failed_offline_recovery']['source_requests'],0)
        self.assertEqual(sum(r['quantified_components'] for r in receipts),875)
        self.assertEqual(sum(r['held_quantified'] for r in receipts),97)
        self.assertEqual(sum(r['unquantified_groups'] for r in receipts),179)

        self.assertEqual(receipts[-1]['artifact_id'],17731736604)
        self.assertEqual(receipts[-1]['issuer_registry_ids'],['0894555972','0963372425'])
        self.assertEqual(receipts[-1]['index_source_requests'],0)
        self.assertEqual(receipts[-1]['source_requests'],2)
        self.assertEqual(s['full_chain_audit']['corrected_summary_artifact_id'],17705994750)
        old=next(r for r in receipts if r['artifact_id']==17705994750)
        self.assertEqual((old['quantified_components'],old['held_quantified'],old['unquantified_groups']),(101,12,17))
        self.assertEqual(s['full_chain_audit']['component_ratio_checks'],875)

    def test_dila_anchored_recovery_not_incremental(self):
        s=self.by['fr_dila_oam']
        self.assertEqual(s['coverage_metrics'][0]['denominator'],1117)
        self.assertEqual(s['coverage_metrics'][0]['processed'],445)
        a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,r,q,w,z,y,x,v,aa,ab,ac,ad,ae,af,ag,ah,ai,aj,ak,al,am,an,ao,ap,*later=s['batch_receipts']
        self.assertEqual(len({rid for batch in s['batch_receipts'] for rid in batch['record_ids']}),445)
        self.assertIn(c['excluded_anchor_id'],b['record_ids'])
        self.assertNotIn(c['excluded_anchor_id'],c['record_ids'])
        self.assertEqual(c['prior_chain_count'],16)
        self.assertEqual(d['prior_chain_count'],27)
        self.assertIn(d['excluded_anchor_id'],c['record_ids'])
        self.assertNotIn(d['excluded_anchor_id'],d['record_ids'])
        self.assertEqual(d['staged_documents'],11)
        self.assertEqual(d['failed_documents'],0)
        self.assertIn(d['recovered_record_id'],d['record_ids'])
        self.assertEqual(d['recovery_source_requests'],0)
        self.assertEqual(d['supersedes_interpretation_artifact_id'],17705004693)
        self.assertIn(b['excluded_anchor_id'],a['record_ids'])
        self.assertNotIn(b['excluded_anchor_id'],b['record_ids'])
        self.assertEqual(sum(r['nonadditive_threshold_rows'] for r in s['batch_receipts']),367)
        self.assertEqual(sum(r['quarantined_documents'] for r in s['batch_receipts']),125)
        self.assertEqual(b['supersedes_interpretation_artifact_id'],17696521419)
        self.assertEqual(b['recovery_source_requests'],0)
        self.assertEqual(e['prior_chain_count'],38)
        self.assertIn(e['excluded_anchor_id'],d['record_ids'])
        self.assertNotIn(e['excluded_anchor_id'],e['record_ids'])
        self.assertEqual(e['artifact_id'],17711037163)
        self.assertEqual(e['supersedes_interpretation_artifact_id'],17709659401)
        self.assertEqual(e['recovery_source_requests'],0)
        self.assertTrue(e['raw_vintage_unchanged'])
        self.assertEqual(f['prior_chain_count'],49)
        self.assertIn(f['excluded_anchor_id'],e['record_ids'])
        self.assertNotIn(f['excluded_anchor_id'],f['record_ids'])
        self.assertEqual(f['artifact_id'],17716351360)
        self.assertEqual(f['supersedes_interpretation_artifact_id'],17715975465)
        self.assertEqual(f['recovery_source_requests'],0)
        self.assertTrue(f['raw_vintage_unchanged'])
        self.assertEqual(f['partial_quarantine_documents'],1)
        self.assertEqual(f['wholly_quarantined_documents'],2)
        self.assertEqual(g['prior_chain_count'],60)
        self.assertIn(g['excluded_anchor_id'],f['record_ids'])
        self.assertNotIn(g['excluded_anchor_id'],g['record_ids'])
        self.assertEqual(g['artifact_id'],17719568203)
        self.assertEqual(g['supersedes_interpretation_artifact_id'],17719772097)
        self.assertEqual(g['recovery_source_requests'],0)
        self.assertTrue(g['raw_vintage_unchanged'])
        self.assertEqual(g['wholly_quarantined_documents'],2)
        self.assertEqual(h['prior_chain_count'],71)
        self.assertIn(h['excluded_anchor_id'],g['record_ids'])
        self.assertNotIn(h['excluded_anchor_id'],h['record_ids'])
        self.assertEqual(h['artifact_id'],17724250477)
        self.assertEqual(h['supersedes_interpretation_artifact_id'],17723661191)
        self.assertEqual(h['recovery_source_requests'],0)
        self.assertTrue(h['raw_vintage_unchanged'])
        self.assertEqual(h['wholly_quarantined_documents'],5)
        self.assertEqual(h['partial_quarantine_documents'],1)
        self.assertEqual(h['quarantine_entries'],7)
        self.assertEqual(i['prior_chain_count'],82)
        self.assertIn(i['excluded_anchor_id'],h['record_ids'])
        self.assertNotIn(i['excluded_anchor_id'],i['record_ids'])
        self.assertEqual(i['artifact_id'],17727184596)
        self.assertEqual(i['staged_documents'],11)
        self.assertEqual(i['nonadditive_threshold_rows'],6)
        self.assertEqual(i['wholly_quarantined_documents'],5)
        self.assertEqual(i['partial_quarantine_documents'],1)
        self.assertEqual(i['quarantine_entries'],7)
        self.assertFalse(i['recovery_required'])
        self.assertEqual(sum(r['canonical_eligible'] for r in (a,b,c,d,e,f,g,h,i,j,k)),0)

        self.assertEqual(j['prior_chain_count'],93)
        self.assertIn(j['excluded_anchor_id'],i['record_ids'])
        self.assertNotIn(j['excluded_anchor_id'],j['record_ids'])
        self.assertEqual(j['artifact_id'],17732160285)
        self.assertEqual(j['supersedes_interpretation_artifact_id'],17732020016)
        self.assertEqual(j['recovery_source_requests'],0)
        self.assertTrue(j['raw_vintage_unchanged'])
        self.assertEqual(j['nonadditive_threshold_rows'],9)
        self.assertEqual(j['wholly_quarantined_documents'],2)

        self.assertEqual(k['prior_chain_count'],104)
        self.assertIn(k['excluded_anchor_id'],j['record_ids'])
        self.assertNotIn(k['excluded_anchor_id'],k['record_ids'])
        self.assertEqual(k['artifact_id'],17735622455)
        self.assertEqual(k['supersedes_interpretation_artifact_id'],17734318321)
        self.assertEqual(k['recovery_source_requests'],0)
        self.assertTrue(k['raw_vintage_unchanged'])
        self.assertEqual(k['nonadditive_threshold_rows'],8)
        self.assertEqual(k['wholly_quarantined_documents'],3)
        self.assertEqual(k['recovered_record_ids'],['655571_20261120','655555_20261120'])
        self.assertEqual(k['recovery_unchanged_manifests'],9)

        self.assertEqual(l['prior_chain_count'],115)
        self.assertIn(l['excluded_anchor_id'],k['record_ids'])
        self.assertNotIn(l['excluded_anchor_id'],l['record_ids'])
        self.assertEqual(l['artifact_id'],17737074181)
        self.assertEqual(l['supersedes_interpretation_artifact_id'],17739115732)
        self.assertEqual(l['recovery_source_requests'],0)
        self.assertTrue(l['raw_vintage_unchanged'])
        self.assertEqual(l['nonadditive_threshold_rows'],10)
        self.assertEqual(l['contributing_documents'],9)
        self.assertEqual(l['wholly_quarantined_documents'],2)
        self.assertEqual(l['recovery_unchanged_manifests'],7)

        self.assertEqual(o['prior_chain_count'],148)
        self.assertIn(o['excluded_anchor_id'],n['record_ids'])
        self.assertNotIn(o['excluded_anchor_id'],o['record_ids'])
        self.assertEqual(o['artifact_id'],17750305197)
        self.assertEqual(o['supersedes_interpretation_artifact_id'],17749102546)
        self.assertEqual(o['recovery_source_requests'],0)
        self.assertEqual(o['prior_preflight_failure']['source_requests'],0)
        self.assertEqual(o['recovery_unchanged_manifests'],8)
        self.assertEqual(o['nonadditive_threshold_rows'],10)
        self.assertEqual(o['wholly_quarantined_documents'],1)
        self.assertEqual(n['prior_chain_count'],137)
        self.assertIn(n['excluded_anchor_id'],m['record_ids'])
        self.assertNotIn(n['excluded_anchor_id'],n['record_ids'])
        self.assertEqual(n['artifact_id'],17745243442)
        self.assertEqual(n['supersedes_interpretation_artifact_id'],17744629317)
        self.assertEqual(n['recovery_source_requests'],0)
        self.assertEqual(n['nonadditive_threshold_rows'],10)
        self.assertEqual(n['wholly_quarantined_documents'],2)
        self.assertEqual(sum(len(r['record_ids'])-r.get('wholly_quarantined_documents',r['quarantined_documents']) for r in s['batch_receipts']),340)
        self.assertEqual(sum(r.get('wholly_quarantined_documents',r['quarantined_documents']) for r in (a,b,c,d,e,f,g,h,i,j,k,l,m,n,o,p,r,q,w,z,y,x,v,aa,ab,ac,ad)),68)

        self.assertEqual(m['prior_chain_count'],126)
        self.assertIn(m['excluded_anchor_id'],l['record_ids'])
        self.assertNotIn(m['excluded_anchor_id'],m['record_ids'])
        self.assertEqual(m['artifact_id'],17742621492)
        self.assertEqual(m['supersedes_interpretation_artifact_id'],17741338004)
        self.assertEqual(m['recovery_source_requests'],0)
        self.assertTrue(m['raw_vintage_unchanged'])
        self.assertEqual(m['nonadditive_threshold_rows'],8)
        self.assertEqual(m['recovery_unchanged_manifests'],8)
        self.assertEqual(len(m['qualifier_only_record_ids']),3)

        self.assertEqual(p['prior_chain_count'],159)
        self.assertIn(p['excluded_anchor_id'],o['record_ids'])
        self.assertNotIn(p['excluded_anchor_id'],p['record_ids'])
        self.assertEqual(p['artifact_id'],17753638383)
        self.assertEqual(p['supersedes_interpretation_artifact_id'],17753411097)
        self.assertEqual(p['recovery_source_requests'],0)
        self.assertEqual(p['nonadditive_threshold_rows'],11)
        self.assertEqual(p['wholly_quarantined_documents'],2)
        self.assertEqual(p['recovery_unchanged_manifests'],10)
        self.assertEqual(p['canonical_eligible'],0)

        self.assertEqual(r['prior_chain_count'],170)
        self.assertIn(r['excluded_anchor_id'],p['record_ids'])
        self.assertNotIn(r['excluded_anchor_id'],r['record_ids'])
        self.assertEqual(r['artifact_id'],17756862662)
        self.assertEqual(r['supersedes_interpretation_artifact_id'],17756683259)
        self.assertEqual(r['recovery_source_requests'],0)
        self.assertEqual(r['nonadditive_threshold_rows'],10)
        self.assertEqual(r['wholly_quarantined_documents'],1)
        self.assertEqual(r['recovery_unchanged_manifests'],10)
        self.assertEqual(r['canonical_eligible'],0)

        self.assertEqual(q['artifact_id'],17762965008)
        self.assertEqual(q['supersedes_interpretation_artifact_id'],17762241647)
        self.assertEqual(q['prior_chain_count'],181)
        self.assertIn(q['excluded_anchor_id'],r['record_ids'])
        self.assertNotIn(q['excluded_anchor_id'],q['record_ids'])
        self.assertTrue(q['raw_vintage_unchanged'])
        self.assertEqual(q['recovery_source_requests'],0)
        self.assertEqual(q['recovery_unchanged_manifests'],9)
        self.assertEqual(q['nonadditive_threshold_rows'],10)
        self.assertEqual(q['wholly_quarantined_documents'],1)
        self.assertEqual(q['corrected_identity_record_ids'],['653216_20261103'])
        self.assertEqual(q['recovered_record_ids'],['653573_20261105'])
        self.assertEqual(q['canonical_eligible'],0)
        self.assertEqual(q['next_guard_sha256'],'2665e8f924d16a1ffe8f3750fa5ccabd550174a59c50ce3af2a8f68fbab21d48')

    def test_r30_schroder_full_disclosed_trust(self):
        u=self.by['gb_fca_nsm_investment_trust_annual_portfolio']
        self.assertEqual(u['coverage_metrics'][0]['processed'],17)
        self.assertEqual(u['coverage_metrics'][-1]['processed'],964)
        q=next(x for x in u['batch_receipts'] if x['artifact_id']==17762755498)
        self.assertEqual(q['artifact_id'],17762755498)
        self.assertEqual(q['position_observations'],55)
        self.assertEqual(q['quarantine_entries'],55)
        self.assertEqual(q['reported_value_gbp_thousands'],250620)
        self.assertEqual(q['reported_weights_pct'],'100.0')
        self.assertEqual(q['independent_tuple_count'],67)
        self.assertEqual(q['source_requests'],1)
        self.assertEqual(q['canonical_eligible'],0)
        self.assertEqual(next(v for v in u['vintages'] if v['portfolio_as_of_date']=='2026-03-31')['portfolio_as_of_date'],'2026-03-31')
        self.assertEqual(next(v for v in u['vintages'] if v['portfolio_as_of_date']=='2026-03-31')['source_document_publication_date'],'2026-06-29')
        self.assertIsNone(next(v for v in u['vintages'] if v['portfolio_as_of_date']=='2026-03-31')['native_currency'])
        self.assertIsNone(next(v for v in u['vintages'] if v['portfolio_as_of_date']=='2026-03-31')['original_public_filing_date'])
        self.assertEqual(sum(x['position_observations'] for x in u['batch_receipts']),964)

    def test_r29_japan_contractual_threshold_and_uk_cap(self):
        q=self.by['jp_edinet_manual']
        self.assertEqual(q['coverage_metrics'][0]['processed'],4)
        r=q['batch_receipts'][0]
        self.assertEqual(r['source_record_id'],'S100XZGY')
        self.assertEqual(r['reported_threshold_contractual_equivalents'],967700)
        self.assertEqual(r['reported_statutory_direct_stock_count'],0)
        self.assertEqual(r['reported_issued_share_denominator'],18805000)
        self.assertEqual(r['quarantine_entries'],2)
        self.assertEqual(r['canonical_eligible'],0)
        self.assertIsNone(r['shares'])
        self.assertIsNone(r['public_dissemination_date'])
        self.assertIsNone(r['portfolio_as_of_date'])
        self.assertEqual(r['reported_initial_submission_date'],'2026-04-21')
        u=self.by['gb_fca_nsm_investment_trust_annual_portfolio']
        self.assertEqual(u['coverage_metrics'][-1]['processed'],964)
        c=u['pending_halfyear_candidate']
        self.assertEqual(c['source_local_indexed_named_valuations'],50)
        self.assertEqual(c['source_requests'],2)
        self.assertEqual(c['successful_source_bytes'],0)
        self.assertEqual(c['source_position_observations'],0)
        self.assertIsNone(c['position_denominator'])

    def test_r29_cnmv_timeout_never_inferred_positions(self):
        q=self.by['es_cnmv_cis']
        f=q['pending_archive_acquisition_attempts'][0]
        self.assertEqual(f['source_month'],'202512')
        self.assertEqual(f['source_requests'],2)
        self.assertEqual(f['successful_source_bytes'],0)
        self.assertEqual(f['source_position_observations'],0)
        self.assertIsNone(f['source_position_denominator'])
        self.assertEqual(f['license_calls'],0)
        self.assertEqual(f['archive_calls'],0)
        self.assertEqual([x['artifact_id'] for x in f['attempts']],[17758100928,17758460002])
        self.assertEqual(q['coverage_metrics'][-1]['processed'],0)
        self.assertEqual(len(q['vintages']),1)

    def test_r29_private_mapping_gate(self):
        q=self.doc['shared_53_reuse_metadata_only']['r29_private_bounded_mapping_check']
        self.assertEqual(q['sample_rows'],11)
        self.assertEqual(q['sample_distinct_source_ids'],11)
        self.assertEqual(q['sample_numeric_adviser_cik'],11)
        self.assertFalse(q['source_date_or_parent_or_rights_fields_available'])
        self.assertEqual(q['canonical_mapping_admitted'],0)

    def test_r28_tw_nonadditive_scope_and_budget(self):
        q=self.by['tw_pspf_ranked_domestic_equity']
        self.assertIn('TW',self.doc['supplemental_markets'])
        self.assertEqual([m['denominator'] for m in q['coverage_metrics'][:3]],[10,10,10])
        self.assertIsNone(q['marketwide_ownership_denominator'])
        self.assertFalse(q['canonical_release_verified'])
        self.assertEqual(sum(r['source_requests'] for r in q['failed_attempts'][:3]),1)
        self.assertEqual(q['failed_attempts'][1]['artifact_id'],17754091820)
        self.assertEqual(q['failed_attempts'][2]['artifact_id'],17754505063)
        self.assertEqual(q['stage_state'],'bounded_source_stage')
        self.assertEqual(sum(x['source_requests'] for x in q['failed_attempts']),3)
        self.assertEqual([m['processed'] for m in q['coverage_metrics'][:3]],[10,10,10])
        r=q['batch_receipts'][0]
        self.assertEqual(r['artifact_id'],17754515354)
        self.assertEqual(r['position_observations'],30)
        self.assertEqual(r['quarantine_entries'],30)
        self.assertEqual(r['distinct_reported_names'],16)
        self.assertIsNone(r['original_public_filing_date'])
        self.assertEqual(r['source_document_publication_date'],'2026-08-03')
        self.assertEqual(r['recovery_source_requests'],0)
        self.assertEqual(r['canonical_eligible'],0)

    def test_r28_nz_source_rights(self):
        a=self.by['nz_acc_ranked_listed_equity_2025']
        b=self.by['nz_mbie_disclose_full_portfolio']
        for q in (a,b):
            self.assertEqual(q['stage_state'],'excluded_pending_permission')
            self.assertTrue(all(m['processed']==0 for m in q['coverage_metrics']))
        self.assertEqual(a['coverage_metrics'][0]['denominator'],20)
        self.assertIsNone(a['coverage_metrics'][1]['denominator'])
        self.assertEqual(b['coverage_metrics'][1]['denominator'],9)
        self.assertIsNone(b['coverage_metrics'][0]['denominator'])

    def test_mnb_conditional_source_and_wrong_issuer(self):
        s=self.by['hu_mnb_oam_major_holdings']
        self.assertEqual(s['license_state'],'conditional')
        self.assertEqual(s['coverage_metrics'][0]['denominator'],2)
        self.assertEqual(s['coverage_metrics'][0]['processed'],2)
        r=s['batch_receipts'][0]
        self.assertEqual(r['position_observations'],1)
        self.assertEqual(r['quarantine_entries'],2)
        self.assertEqual(r['canonical_eligible'],0)
        self.assertFalse(r['raw_payload_redistributed'])
        self.assertEqual(r['records'][0]['hold_reason'],'portal issuer vs PDF issuer mismatch')
        self.assertIsNone(r['records'][1]['portfolio_as_of_date'])
        self.assertIsNone(r['records'][1]['publication_display_timezone'])

    def test_mbh_issuer_monthly_not_beneficial(self):
        s=self.by['hu_mnb_mbh_monthly_issuer_snapshot']
        self.assertEqual(s['source_kind'],'issuer_monthly_reported_shareholder_structure')
        self.assertEqual(s['coverage_metrics'][0]['processed'],6)
        self.assertEqual(s['coverage_metrics'][1]['processed'],2)
        self.assertEqual(s['coverage_metrics'][1]['denominator'],4)
        self.assertEqual({v['portfolio_as_of_date'] for v in s['vintages']},{'2025-12-31','2026-09-30','2026-10-30','2026-11-30','2026-08-31'})
        self.assertTrue(all(v['source_position_observations']==7 and v['quarantine_entries']==8 and v['canonical_eligible_rows']==0 for v in s['vintages']))
        r=s['batch_receipts'][0]
        self.assertEqual(r['position_observations'],28)
        self.assertEqual(r['quarantine_entries'],32)
        self.assertEqual(r['aggregate_free_float_holds'],4)
        self.assertEqual(r['canonical_eligible'],0)
        self.assertFalse(r['raw_payload_redistributed'])
        self.assertEqual(r['source_requests'],8)

    def test_amundi_reported_values_not_firm_or_shares(self):
        s=self.by['hu_mnb_amundi_index_fund_securities']
        self.assertEqual(s['source_kind'],'fund_reported_security_valuation_table')
        self.assertEqual(s['coverage_metrics'][1]['denominator'],7)
        self.assertEqual(s['coverage_metrics'][1]['processed'],1)
        self.assertEqual(s['coverage_metrics'][2]['processed'],2)
        self.assertEqual({v['portfolio_as_of_date']:v['source_position_observations'] for v in s['vintages']},{'2025-12-31':16,'2026-06-30':18})
        self.assertTrue(all(v['source_value_cells']==19 and v['quarantine_entries']==19 and v['canonical_eligible_rows']==0 and v['valuation_currency']=='HUF' and v['native_currency'] is None for v in s['vintages']))
        r=s['batch_receipts'][0]
        self.assertEqual(r['position_observations'],34)
        self.assertEqual(r['quarantine_entries'],38)
        self.assertEqual(r['reported_security_ids'],19)
        self.assertEqual(r['canonical_eligible'],0)
        self.assertEqual(r['total_logical_requests_including_recovery'],4)
        self.assertTrue(r['raw_source_payload_unchanged'])
        self.assertFalse(r['raw_payload_redistributed'])

    def test_mixed_fund_catalogue_recovery_and_canada_gates(self):
        s=self.by['hu_mnb_amundi_h1_catalogue_mixed_fund_securities']
        self.assertEqual(s['coverage_metrics'][0]['processed'],6)
        self.assertEqual(s['coverage_metrics'][1]['denominator'],7)
        self.assertEqual(s['coverage_metrics'][1]['processed'],7)
        self.assertEqual(s['coverage_metrics'][2]['denominator'],24)
        self.assertEqual(s['coverage_metrics'][2]['processed'],12)
        self.assertEqual({v['portfolio_as_of_date']:v['source_position_observations'] for v in s['vintages']},{'2025-12-31':115,'2026-06-30':170})
        self.assertTrue(all(v['source_value_cells']==214 and v['quarantine_entries']==214 and v['canonical_eligible_rows']==0 and v['valuation_currency']=='HUF' and v['native_currency'] is None for v in s['vintages']))
        a,b,c,d=s['batch_receipts']
        self.assertEqual(a['records'][0]['attachment_id'],'934806')
        self.assertEqual(b['records'][0]['attachment_id'],'934804')
        self.assertEqual(a['failure']['raw_pdf_sha256'],b['records'][0]['raw_pdf_sha256'])
        self.assertEqual(a['raw_metadata_sha256'],b['raw_metadata_sha256'])
        self.assertEqual(sum(r['position_observations'] for r in (a,b)),79)
        self.assertEqual(sum(r['quarantine_entries'] for r in (a,b)),114)
        self.assertEqual(sum(r['explicit_zero_cells'] for r in (a,b)),35)
        self.assertEqual(sum(r['canonical_eligible'] for r in (a,b)),0)
        self.assertEqual(s['total_logical_requests_including_recovery'],11)
        self.assertTrue(b['raw_source_payload_unchanged'])
        self.assertEqual({r['attachment_id'] for batch in (a,b,c,d) for r in batch['records']},{'934804','934805','934806','934808','934809','934810'})
        self.assertEqual(sum(r['position_observations'] for r in (a,b,c,d)),285)
        self.assertEqual(sum(r['quarantine_entries'] for r in (a,b,c,d)),428)
        self.assertEqual(sum(r['explicit_zero_cells'] for r in (a,b,c,d)),143)
        self.assertEqual(sum(r['canonical_eligible'] for r in (a,b,c,d)),0)
        self.assertEqual(d['artifact_id'],17728325941)
        self.assertEqual(d['reported_security_rows'],22)
        self.assertEqual(d['position_observations'],28)
        self.assertEqual(d['quarantine_entries'],44)
        self.assertFalse(d['source_document_classes'][0]['unit_classes'][1]['active'])
        self.assertEqual(d['source_document_classes'][0]['distinct_portfolios'],1)
        self.assertEqual(c['reported_security_rows'],135)
        self.assertEqual(c['unique_reported_isins_in_pair'],130)
        self.assertEqual(c['source_document_classes'][0]['distinct_portfolios'],1)
        self.assertEqual(len(c['source_document_classes'][0]['unit_classes']),2)
        self.assertIsNone(c['source_document_classes'][1]['exact_effective_date'])
        self.assertTrue(all(len(v['fund_breakdown'])==6 for v in s['vintages']))
        self.assertEqual(self.by['ca_osfi_member_top10']['stage_state'],'excluded_nonpublic')
        self.assertEqual(self.by['ca_osfi_public_allocation']['stage_state'],'excluded_wrong_grain')
        for key in ('ca_osfi_member_top10','ca_osfi_public_allocation'):
            self.assertIsNone(self.by[key]['coverage_metrics'][0]['denominator'])
            self.assertEqual(self.by[key]['coverage_metrics'][0]['processed'],0)

    def test_nps_corrected_vintage_not_incremental(self):
        nps=self.by['kr_nps_equity']
        self.assertEqual(len(nps['vintages']),1)
        v=nps['vintages'][0]
        self.assertEqual(v['source_position_observations'],4676)
        self.assertEqual(v['quarantine_entries'],4676)
        self.assertTrue(v['raw_vintage_unchanged'])
        self.assertEqual(v['supersedes_interpretation_artifact_id'],17670732852)
        self.assertTrue(v['artifact_url'].endswith('/17693340099'))
        self.assertIsNone(v['original_public_filing_date'])
        self.assertIsNone(v['position_specific_amendment_date'])
        self.assertIsNone(v['native_currency'])
        self.assertEqual(v['valuation_currency'],'KRW')
        self.assertEqual(v['source_vintage_available_from_by_dataset']['3070507'],'2026-12-23T14:07:05.560330Z')

    def test_cnmv_monthly_wrong_grain_and_danish_nonpublic(self):
        es=self.by['es_cnmv_cis']
        self.assertEqual(len(es['vintages']),1)
        self.assertEqual(es['vintages'][0]['portfolio_as_of_date'],'2026-06-30')
        capture=es['excluded_source_captures'][0]
        self.assertIsNone(capture['position_denominator'])
        self.assertEqual(capture['source_rows_staged'],0)
        self.assertEqual(capture['source_compartment_keys'],1670)
        self.assertEqual(es['coverage_metrics'][2]['denominator'],2)
        self.assertEqual(es['coverage_metrics'][2]['processed'],1)
        self.assertIsNone(es['coverage_metrics'][3]['denominator'])
        self.assertEqual(self.by['dk_dfsa_oam_direct_shareholder']['stage_state'],'excluded_nonpublic')
        self.assertEqual(self.by['dk_dfsa_oam_issuer_public']['stage_state'],'excluded_pending_rights')
        self.assertNotIn('DK',self.doc['eu_members_not_individually_reviewed'])
        self.assertEqual(self.by['cz_cnb_oam_voting_rights']['stage_state'],'excluded_pending_rights')
        self.assertNotIn('CZ',self.doc['eu_members_not_individually_reviewed'])

    def test_uk_incremental_and_candidate_scope(self):
        uk=self.by['gb_fca_tr1']
        self.assertEqual(uk['coverage_metrics'][0]['processed'],214)
        self.assertEqual(uk['coverage_metrics'][2]['processed'],6)
        self.assertEqual(uk['coverage_metrics'][3]['processed'],6)
        self.assertEqual(uk['coverage_metrics'][4]['processed'],6)
        self.assertEqual(uk['batch_receipts'][4]['artifact_id'],17723292752)
        self.assertEqual(uk['batch_receipts'][0]['quarantined_rows'],6)
        self.assertEqual(uk['coverage_metrics'][5]['denominator'],6)
        self.assertEqual(uk['coverage_metrics'][5]['processed'],5)
        self.assertEqual(uk['coverage_metrics'][6]['denominator'],6)
        self.assertEqual(uk['coverage_metrics'][6]['processed'],5)
        self.assertEqual(uk['batch_receipts'][4]['offline_diagnostic']['source_requests'],0)
        self.assertFalse(uk['batch_receipts'][4]['offline_diagnostic']['live_recovery_verified'])
        self.assertEqual(uk['batch_receipts'][4]['failed_documents'],1)
        self.assertEqual(uk['batch_receipts'][4]['source_position_rows'],5)
        self.assertEqual(uk['batch_receipts'][4]['canonical_eligible'],0)
        self.assertFalse(uk['batch_receipts'][0]['raw_payload_redistributed'])
        self.assertEqual(uk['coverage_metrics'][7]['processed'],6)
        self.assertEqual(uk['batch_receipts'][5]['artifact_id'],17726324073)
        self.assertEqual(uk['batch_receipts'][5]['previous_attempted_ids_excluded'],37)
        self.assertEqual(uk['batch_receipts'][5]['source_position_rows'],6)
        self.assertEqual(uk['batch_receipts'][5]['quarantined_rows'],6)
        self.assertEqual(uk['batch_receipts'][5]['failed_documents'],0)
        self.assertFalse(uk['batch_receipts'][5]['live_recovery_verified'])
        self.assertEqual(self.by['mt_mse_legacy_oam']['coverage_metrics'][0]['denominator'],34)
        self.assertEqual(self.by['jp_mof_sovereign_policy_shares_2025']['coverage_metrics'][0]['denominator'],8)
        self.assertEqual(self.by['jp_mof_sovereign_policy_shares_2025']['stage_state'],'excluded_wrong_grain')
        self.assertEqual(self.by['si_oam']['coverage_metrics'][0]['denominator'],17)
        self.assertEqual(self.by['lt_oam']['coverage_metrics'][0]['denominator'],22)

        self.assertEqual(uk['coverage_metrics'][8]['processed'],6)
        self.assertEqual(uk['batch_receipts'][6]['artifact_id'],17732295294)
        self.assertEqual(uk['batch_receipts'][6]['previous_attempted_ids_excluded'],43)
        self.assertEqual(uk['batch_receipts'][6]['source_position_rows'],6)
        self.assertEqual(uk['batch_receipts'][6]['quarantined_rows'],6)
        self.assertEqual(uk['batch_receipts'][6]['unique_issuer_isins'],5)

        self.assertEqual(uk['coverage_metrics'][9]['processed'],6)
        self.assertEqual(uk['batch_receipts'][7]['artifact_id'],17734937186)
        self.assertEqual(uk['batch_receipts'][7]['previous_attempted_ids_excluded'],49)
        self.assertEqual(uk['batch_receipts'][7]['source_position_rows'],6)
        self.assertEqual(uk['batch_receipts'][7]['quarantined_rows'],6)
        self.assertEqual(uk['batch_receipts'][7]['unique_issuer_isins'],6)
        self.assertEqual(uk['batch_receipts'][7]['failed_documents'],0)

        self.assertEqual(uk['coverage_metrics'][10]['processed'],6)
        r=uk['batch_receipts'][8]
        self.assertEqual(r['artifact_id'],17738946258)
        self.assertEqual(r['previous_attempted_ids_excluded'],55)
        self.assertEqual(r['unique_issuer_isins'],4)
        self.assertEqual(r['quarantined_rows'],6)
        self.assertEqual(r['source_position_rows'],6)
        self.assertEqual(r['failed_documents'],0)
        self.assertTrue(set(r['record_ids']).isdisjoint(x for q in uk['batch_receipts'][:8] for x in q.get('record_ids',[])))

        q=uk['batch_receipts'][9]
        self.assertEqual(q['artifact_id'],17742486777)
        self.assertEqual(q['previous_attempted_ids_excluded'],61)
        self.assertEqual(q['unique_issuer_isins'],5)
        self.assertEqual(q['source_position_rows'],6)
        self.assertEqual(q['quarantined_rows'],6)
        self.assertTrue(set(q['record_ids']).isdisjoint(x for v in uk['batch_receipts'][:9] for x in v.get('record_ids',[])))

        z=uk['batch_receipts'][10]
        self.assertEqual(z['artifact_id'],17745284075)
        self.assertEqual(z['previous_attempted_ids_excluded'],67)
        self.assertEqual(z['source_position_rows'],6)
        self.assertEqual(z['quarantined_rows'],6)
        self.assertEqual(z['unique_issuer_isins'],3)
        self.assertEqual(z['workflow_conclusion'],'failure')
        self.assertEqual(z['offline_correction_source_requests'],0)
        self.assertTrue(z['corrected_static_gate_verified'])
        self.assertTrue(set(z['record_ids']).isdisjoint(x for v in uk['batch_receipts'][:10] for x in v.get('record_ids',[])))

        v=uk['batch_receipts'][11]
        self.assertEqual(v['artifact_id'],17749458938)
        self.assertEqual(v['previous_attempted_ids_excluded'],73)
        self.assertEqual(v['source_position_rows'],6)
        self.assertEqual(v['quarantined_rows'],6)
        self.assertEqual(v['unique_issuer_isins'],3)
        self.assertEqual(v['workflow_conclusion'],'success')
        self.assertEqual(v['reported_component_quantity_sums_verified'],0)
        self.assertEqual(v['reported_percentage_sums_verified'],6)
        self.assertTrue(set(v['record_ids']).isdisjoint(x for w in uk['batch_receipts'][:11] for x in w.get('record_ids',[])))

        n=uk['batch_receipts'][12]
        self.assertEqual(n['artifact_id'],17757461327)
        self.assertEqual(n['previous_attempted_ids_excluded'],79)
        self.assertEqual(n['source_position_rows'],6)
        self.assertEqual(n['quarantined_rows'],6)
        self.assertEqual(n['unique_issuer_isins'],5)
        self.assertEqual(n['source_requests'],6)
        self.assertEqual(n['reported_percentage_sums_verified'],6)
        self.assertEqual(n['canonical_eligible'],0)
        self.assertTrue(set(n['record_ids']).isdisjoint(x for r in uk['batch_receipts'][:12] for x in r.get('record_ids',[])))
        self.assertEqual(len(uk['resolved_disjoint_source_record_ids']),2)

        q=uk['batch_receipts'][13]
        self.assertEqual(q['artifact_id'],17761654172)
        self.assertEqual(q['previous_attempted_ids_excluded'],85)
        self.assertEqual(q['source_position_rows'],5)
        self.assertEqual(q['quarantined_rows'],5)
        self.assertEqual(q['failed_documents'],1)
        self.assertEqual(len(q['record_ids']),6)
        self.assertEqual(q['failures'][0]['record_id'],'99e55f12-2f85-46dc-b55c-9adc9614f8a5')
        self.assertEqual(q['failures'][0]['source_bytes'],72566)
        self.assertEqual(q['canonical_eligible'],0)
        self.assertTrue(set(q['record_ids']).isdisjoint(x for w in uk['batch_receipts'][:13] for x in w.get('record_ids',[])))

        r=uk['batch_receipts'][14]
        self.assertEqual(r['artifact_id'],17765058731)
        self.assertEqual(r['previous_attempted_ids_excluded'],91)
        self.assertEqual(r['source_position_rows'],6)
        self.assertEqual(r['quarantined_rows'],6)
        self.assertEqual(r['independent_source_fields_checked'],84)
        self.assertEqual(r['failed_documents'],0)
        self.assertEqual(r['canonical_eligible'],0)
        self.assertTrue(set(r['record_ids']).isdisjoint(x for b in uk['batch_receipts'][:14] for x in b.get('record_ids',[])))

    def test_apac_and_canada_source_metadata_not_position_coverage(self):
        for key,n in (('au_supersa_funds_sa_options',6),('ca_bc_pspp_top25',25),('ca_uottawa_long_term_equity',1),('ca_upp_top_single_name',1),('jp_pmac_private_school_pensions',2)):
            entry=self.by[key]
            self.assertIn(entry['stage_state'],('excluded_pending_rights','excluded_pending_permission'))
            self.assertEqual(entry['coverage_metrics'][0]['denominator'],n)
            self.assertEqual(entry['coverage_metrics'][0]['processed'],0)
            self.assertIsNone(entry['marketwide_ownership_denominator'])
            self.assertEqual(entry['vintages'],[])
        for key,stage in (('hk_mpfa_scheme_reports','excluded_pending_permission'),('sg_mas_opera_cis_prospectuses','excluded_wrong_grain')):
            entry=self.by[key]
            self.assertEqual(entry['stage_state'],stage)
            self.assertIsNone(entry['coverage_metrics'][0]['denominator'])
            self.assertEqual(entry['coverage_metrics'][0]['processed'],0)
        self.assertEqual(self.by['jp_gpif']['stage_state'],'excluded_pending_permission')
        self.assertEqual(self.by['jp_gpif']['coverage_metrics'][-1]['denominator'],1)
        self.assertEqual(self.by['jp_gpif']['coverage_metrics'][-1]['processed'],0)

    def test_new_apac_grain_and_rights_exclusions(self):
        for key,stage in (('hk_hkex_ccass_participant_holdings','excluded_pending_permission'),
                          ('hk_webb_ccass_derived_route','excluded_pending_permission'),
                          ('sg_acra_private_controllers','excluded_nonpublic'),
                          ('au_apra_fund_level_asset_sectors','excluded_wrong_grain')):
            s=self.by[key]
            self.assertEqual(s['stage_state'],stage)
            self.assertIsNone(s['coverage_metrics'][0]['denominator'])
            self.assertEqual(s['coverage_metrics'][0]['processed'],0)
            self.assertFalse(s['vintages'])
        self.assertIn('not additive',self.by['hk_webb_ccass_derived_route']['constraints'])
        self.assertIn('not reliable beneficial',self.by['hk_hkex_ccass_participant_holdings']['constraints'])

    def test_second_mnb_catalogue_disjoint(self):
        s=self.by['hu_mnb_amundi_h1_catalogue_block2_fund_securities']
        self.assertEqual(s['coverage_metrics'][0]['denominator'],8)
        self.assertEqual(s['coverage_metrics'][0]['processed'],8)
        self.assertEqual(s['coverage_metrics'][1]['processed'],16)
        self.assertEqual({v['portfolio_as_of_date']:v['source_position_observations'] for v in s['vintages']},{'2025-12-31':305,'2026-06-30':303})
        self.assertTrue(all(v['source_value_cells']==455 and v['native_currency'] is None and v['quarantine_entries']==455 and v['canonical_eligible_rows']==0 for v in s['vintages']))
        r=s['batch_receipts'][0]
        self.assertEqual(r['artifact_id'],17732205300)
        self.assertEqual(r['position_observations'],106)
        self.assertEqual(r['quarantine_entries'],134)
        self.assertEqual(r['explicit_zero_cells'],28)
        self.assertEqual({x['source_record_key'] for x in r['records']},{'K433095/2026:934823','K433095/2026:934830'})
        self.assertTrue(all(c['distinct_portfolios']==1 and [x['active'] for x in c['unit_classes']]==[True,False,True] for c in r['source_document_classes']))
        self.assertFalse(r['raw_payload_redistributed'])
        self.assertEqual(r['source_requests'],3)
        self.assertEqual(r['maximum_network_attempts'],6)

        z=s['batch_receipts'][1]
        self.assertEqual(z['artifact_id'],17735253405)
        self.assertEqual(z['position_observations'],154)
        self.assertEqual(z['quarantine_entries'],256)
        self.assertEqual(z['explicit_zero_cells'],102)
        self.assertTrue(set(x['source_record_key'] for x in r['records']).isdisjoint(x['source_record_key'] for x in z['records']))
        self.assertEqual({x['source_record_key'] for x in z['records']},{'K433095/2026:934825','K433095/2026:934829'})
        self.assertEqual(z['records'][0]['reported_fund_type_change_effective_date'],'2026-01-19')
        self.assertTrue(all(c['distinct_portfolios']==1 for c in z['source_document_classes']))
        self.assertEqual([x['active'] for x in z['source_document_classes'][0]['unit_classes']],[True,False,True,False])
        self.assertEqual(z['cross_fund_positive_candidates'],3)
        self.assertTrue(all(x['canonical_entity_id'] is None and x['prior_report_key']=='K433095/2026:934823' for x in z['cross_fund_unit_class_candidates']))
        self.assertEqual(z['issuer_smoke']['NVDA']['reported_valuation_huf'],{'2025-12-31':189814773,'2026-06-30':99261271})
        self.assertIsNone(z['issuer_smoke']['NVDA']['shares'])
        self.assertEqual(z['prior_artifact_replay_verified'],17732205300)
        self.assertEqual(sum(x['position_observations'] for x in s['batch_receipts']),608)
        self.assertEqual(sum(x['quarantine_entries'] for x in s['batch_receipts']),910)

        q=s['batch_receipts'][2]
        self.assertEqual(q['artifact_id'],17738607261)
        self.assertEqual(q['position_observations'],135)
        self.assertEqual(q['explicit_zero_cells'],49)
        self.assertEqual(q['quarantine_entries'],184)
        self.assertEqual(q['source_cells_independently_reconciled'],184)
        self.assertEqual(q['prior_artifact_zip_digest_verified'],17735253405)
        self.assertEqual({x['source_record_key'] for x in q['records']},{'K433095/2026:934824','K433095/2026:934826'})
        self.assertTrue(set(x['source_record_key'] for x in q['records']).isdisjoint(x['source_record_key'] for v in (r,z) for x in v['records']))
        self.assertTrue(all(x['distinct_portfolios']==1 and len(x['unit_classes'])==4 and len(x['reported_fund_unit_issuance_counts'])==3 for x in q['source_document_classes']))
        self.assertTrue(q['source_document_classes'][0]['unit_classes'][-1]['active'])
        self.assertEqual(q['source_document_classes'][0]['reported_fund_unit_issuance_counts'][-1]['reported_units_outstanding_by_date']['2026-06-30'],0)
        self.assertIsNone(q['cross_fund_unit_class_candidates'][0]['canonical_entity_id'])

        w=s['batch_receipts'][3]
        self.assertEqual(w['artifact_id'],17742552268)
        self.assertEqual(w['indexed_pdf_cells'],336)
        self.assertEqual(w['raw_diagnostic_matched_cells'],312)
        self.assertEqual(w['raw_layout_unresolved_cells'],24)
        self.assertFalse(w['raw_pdf_parser_recovered'])
        self.assertEqual(w['source_requests'],0)
        self.assertEqual(w['prior_source_requests'],6)
        self.assertEqual(w['position_observations'],213)
        self.assertEqual(w['quarantine_entries'],336)
        self.assertEqual(w['explicit_zero_cells'],123)
        self.assertEqual(s['coverage_metrics'][-2]['processed'],6)
        self.assertEqual(s['coverage_metrics'][-2]['denominator'],8)
        self.assertEqual(len(s['failure_receipts']),2)
        self.assertTrue(all(r['workflow_conclusion']=='failure' for r in s['failure_receipts']))
        self.assertEqual({x['source_record_key'] for x in w['records']},{'K433095/2026:934827','K433095/2026:934828'})

    def test_art_and_sgfindex_exclusions(self):
        s=self.by['au_art_qsuper_portfolio_holdings']
        self.assertEqual(s['stage_state'],'excluded_pending_permission')
        self.assertEqual(s['coverage_metrics'][0]['denominator'],1)
        self.assertEqual(s['coverage_metrics'][0]['processed'],0)
        self.assertIn('not additive',s['constraints'])
        s=self.by['sg_sgfindex_cdp_personal_holdings']
        self.assertEqual(s['stage_state'],'excluded_nonpublic')
        self.assertIsNone(s['coverage_metrics'][0]['denominator'])
        self.assertEqual(s['coverage_metrics'][0]['processed'],0)

    def test_canada_apac_additional_rights_and_grain(self):
        for key,stage,denom in (
            ('ca_western_university_pooled_holdings','excluded_pending_permission',3),
            ('ca_mount_allison_endowment_lookthrough','excluded_pending_rights',10),
            ('sg_lionglobal_etf_monthly','excluded_pending_permission',1),
            ('hk_hangseng_investment_etf_holdings','excluded_pending_permission',None)):
            s=self.by[key]
            self.assertEqual(s['stage_state'],stage)
            self.assertEqual(s['coverage_metrics'][0]['denominator'],denom)
            self.assertEqual(s['coverage_metrics'][0]['processed'],0)
            self.assertFalse(s['vintages'])
        self.assertIn('not additive',self.by['sg_lionglobal_etf_monthly']['constraints'])
        self.assertIn('as-if',self.by['ca_mount_allison_endowment_lookthrough']['constraints'])
        f=self.by['au_future_fund']
        self.assertEqual(f['coverage_metrics'][-1]['denominator'],7)
        self.assertEqual(f['coverage_metrics'][-1]['processed'],0)
        self.assertIsNone(f['coverage_metrics'][0]['denominator'])

    def test_orkney_top10_bounded_grain(self):
        s=self.by['gb_orkney_pension_top10_direct_equity']
        self.assertEqual(s['stage_state'],'bounded_source_stage')
        self.assertEqual(s['coverage_metrics'][0]['denominator'],10)
        self.assertEqual(s['coverage_metrics'][0]['processed'],10)
        self.assertEqual(s['coverage_metrics'][1]['denominator'],4)
        self.assertEqual(s['coverage_metrics'][1]['processed'],1)
        self.assertIsNone(s['marketwide_ownership_denominator'])
        v=s['vintages'][0]
        self.assertEqual(v['portfolio_as_of_date'],'2026-03-31')
        self.assertEqual(v['source_position_observations'],10)
        self.assertEqual(v['quarantine_entries'],10)
        self.assertEqual(v['canonical_eligible_rows'],0)
        self.assertIsNone(v['source_document_publication_date'])
        self.assertIsNone(v['native_currency'])
        r=s['batch_receipts'][0]
        self.assertEqual(r['artifact_id'],17736160668)
        self.assertEqual(r['source_value_total_gbp_millions'],'86.4')
        self.assertEqual(r['issuer_smoke']['NVDA']['reported_value_gbp_millions'],'14.9')
        self.assertIsNone(r['issuer_smoke']['NVDA']['reported_isin'])
        self.assertEqual(r['source_requests'],1)
        self.assertFalse(r['raw_payload_redistributed'])

    def test_r24_distinct_permission_and_access_gates(self):
        for key in ('jp_jst_university_fund_top_holdings','ca_memorial_pension_endowment_direct','ca_mcgill_investment_pool_listed_mandates','au_australian_ethical_super_option_holdings','au_unisuper_option_exposures','hk_edb_school_provident_funds_top10','sg_amova_sti_etf_fund_reports','gb_cambridgeshire_lgps_investment_holdings','jp_edinet_fund_securities_schedules_manual','gb_northamptonshire_lgps_investment_holdings','gb_devon_pension_fund_holdings'):
            q=self.by[key]
            self.assertNotEqual(q['stage_state'],'bounded_source_stage')
            self.assertIsNone(q['coverage_metrics'][0]['denominator'])
            self.assertEqual(q['coverage_metrics'][0]['processed'],0)
            self.assertFalse(q['vintages'])
        self.assertEqual(self.by['au_australian_ethical_super_option_holdings']['coverage_metrics'][1]['denominator'],691)
        self.assertEqual(self.by['gb_devon_pension_fund_holdings']['stage_state'],'excluded_nonpublic')
        self.assertIn('June29 2026',self.by['au_unisuper_option_exposures']['constraints'])
        self.assertIn('third-party rights',self.by['jp_edinet_fund_securities_schedules_manual']['license_conditions'])
        self.assertIn('same trust',self.by['sg_amova_sti_etf_fund_reports']['constraints'])

    def test_r25_new_exclusions_and_pending_adapters(self):
        for key in ('ca_queens_pooled_endowment_holdings','au_equip_super_option_holdings','sg_state_street_sti_etf_pcf','jp_nomura_next_funds_monthend_full_holdings','hk_globalx_daily_full_holdings','au_aware_super_option_holdings','ca_globalx_fund_quarterly_top_holdings','gb_norfolk_pf_annual_holdings'):
            q=self.by[key]
            self.assertTrue(q['stage_state'].startswith('excluded_'))
            self.assertIsNone(q['coverage_metrics'][0]['denominator'])
            self.assertEqual(q['coverage_metrics'][0]['processed'],0)
        for key in ('hu_mnb_raiffeisen_h1_catalogue_fund_securities','gb_fca_nsm_investment_trust_annual_portfolio'):
            q=self.by[key]
            self.assertEqual(q['stage_state'],'bounded_source_stage')
            self.assertEqual(q['license_state'],'conditional')
            self.assertTrue(q['vintages'])
        h=self.by['hu_mnb_raiffeisen_h1_catalogue_fund_securities']
        self.assertEqual(h['coverage_metrics'][0]['denominator'],17)
        self.assertEqual(h['coverage_metrics'][0]['processed'],17)
        self.assertEqual(h['coverage_metrics'][3]['denominator'],68)
        self.assertEqual(h['coverage_metrics'][-1]['denominator'],731)
        self.assertEqual(h['coverage_metrics'][3]['processed'],68)
        self.assertEqual(h['coverage_metrics'][-1]['processed'],731)
        self.assertEqual(h['batch_receipts'][0]['artifact_id'],17746545327)
        self.assertEqual(h['batch_receipts'][0]['duplicate_groups'],7)
        self.assertEqual(h['batch_receipts'][0]['duplicate_lines'],14)
        self.assertEqual({v['portfolio_as_of_date']:v['source_position_observations'] for v in h['vintages']},{'2026-01-05':312,'2026-07-01':389})
        self.assertTrue(all(v['source_report_period_end']=='2026-06-30' and v['reported_date_basis']=='mixed_explicit_source_table_date_bases' for v in h['vintages']))
        r=h['batch_receipts'][1]
        self.assertEqual(r['artifact_id'],17749337488)
        self.assertEqual(r['position_observations'],4)
        self.assertEqual(r['quarantine_entries'],4)
        self.assertEqual(r['source_requests'],3)
        self.assertEqual(r['workflow_conclusion'],'failure')
        self.assertTrue(r['corrected_static_gate_verified'])
        self.assertEqual(r['offline_correction_source_requests'],0)
        self.assertEqual({o['attachment_id'] for o in r['staged']},{'934472','934463'})
        self.assertTrue(set(o['attachment_id'] for o in r['staged']).isdisjoint(o['attachment_id'] for o in h['batch_receipts'][0]['staged']))
        g=next(o for o in r['staged'] if o['attachment_id']=='934463')
        self.assertEqual(g['date_counts']['2026-01-05']['valuation_currency'],'EUR')
        self.assertEqual(g['date_counts']['2026-01-05']['rounding_residual'],'0.12')
        self.assertEqual(g['date_counts']['2026-01-05']['computed_value_sum'],'43589722.88')
        self.assertTrue(all(v['valuation_currency'] is None and v['valuation_currencies']==['HUF','EUR'] for v in h['vintages']))
        t=h['batch_receipts'][2]
        self.assertEqual(t['artifact_id'],17753193731)
        self.assertEqual(t['position_observations'],174)
        self.assertEqual(t['quarantine_entries'],174)
        self.assertEqual(t['valid_isins'],174)
        self.assertEqual(t['duplicate_groups'],9)
        self.assertEqual(t['duplicate_lines'],18)
        self.assertEqual(t['cross_fund_unit_class_candidates'],2)
        self.assertEqual(sum(t['native_denomination_counts'].values()),174)
        self.assertEqual(t['source_requests'],3)
        self.assertEqual(t['canonical_eligible'],0)
        self.assertEqual({o['attachment_id'] for o in t['staged']},{'934466','934473'})
        self.assertTrue(set(o['attachment_id'] for o in t['staged']).isdisjoint(o['attachment_id'] for b in h['batch_receipts'][:2] for o in b['staged']))
        self.assertTrue(all(v['original_public_filing_date'] is None and v['latest_position_specific_amendment_date'] is None and v['trade_date'] is None for v in h['vintages']))
        u=self.by['gb_fca_nsm_investment_trust_annual_portfolio']
        self.assertIsNone(u['coverage_metrics'][0]['denominator'])
        self.assertEqual(u['coverage_metrics'][2]['processed'],73)
        self.assertEqual(u['coverage_metrics'][-1]['processed'],964)
        self.assertEqual(u['batch_receipts'][0]['artifact_id'],17746600371)
        self.assertEqual(u['batch_receipts'][0]['reported_value_gbp_thousands'],395158)
        self.assertEqual(u['vintages'][0]['portfolio_as_of_date'],'2026-09-30')
        self.assertIsNone(u['vintages'][0]['native_currency'])

        self.assertEqual(u['batch_receipts'][1]['artifact_id'],17749509569)
        self.assertEqual(u['batch_receipts'][1]['position_observations'],70)
        self.assertEqual(u['batch_receipts'][1]['explicit_nil_valuation_rows'],2)
        self.assertEqual(u['batch_receipts'][1]['rounding_residual_gbp_thousands'],1)
        self.assertEqual(u['batch_receipts'][1]['preflight_failure']['source_requests'],0)
        self.assertEqual(u['vintages'][1]['portfolio_as_of_date'],'2026-04-30')
        self.assertIsNone(u['vintages'][1]['source_document_publication_date'])
        self.assertEqual(u['vintages'][1]['related_rns_publication_date'],'2026-06-29')

        t=u['batch_receipts'][2]
        self.assertEqual(t['artifact_id'],17753663631)
        self.assertEqual(t['position_observations'],61)
        self.assertEqual(t['quarantine_entries'],61)
        self.assertEqual(t['source_requests'],1)
        self.assertEqual(t['additional_source_requests'],0)
        self.assertEqual(t['holder_scopes'],2)
        self.assertEqual([s['rows'] for s in t['reported_scopes']],[30,31])
        self.assertEqual([s['reported_value_gbp_thousands'] for s in t['reported_scopes']],[110981,84840])
        self.assertEqual(u['vintages'][2]['portfolio_as_of_date'],'2026-05-31')
        self.assertIsNone(u['vintages'][2]['source_document_publication_date'])

    def test_r27_distinct_source_rights_gates(self):
        for key,state in (
            ('no_tax_shareholder_register_annual','excluded_pending_permission'),
            ('no_euronext_oslo_daily_shareholder_portal','excluded_pending_permission'),
            ('au_hostplus_option_holdings','excluded_pending_rights'),
            ('ca_mackenzie_etf_complete_holdings','excluded_pending_permission'),
            ('hk_premia_etf_portfolio','excluded_pending_permission')):
            q=self.by[key]
            self.assertEqual(q['stage_state'],state)
            self.assertFalse(q['vintages'])
            self.assertIsNone(q['coverage_metrics'][0]['denominator'])
            self.assertTrue(all(m['processed']==0 for m in q['coverage_metrics']))
        self.assertEqual(self.by['au_hostplus_option_holdings']['coverage_metrics'][1]['denominator'],90)
        self.assertEqual(self.by['ca_mackenzie_etf_complete_holdings']['coverage_metrics'][1]['denominator'],60)
        self.assertEqual(self.by['hk_premia_etf_portfolio']['coverage_metrics'][1]['denominator'],50)

    def test_r26_canada_apac_source_gates(self):
        for key,state in (
            ('hk_trahk_daily_monthly_full_holdings','excluded_pending_permission'),
            ('ca_otpp_major_corporate_shares','excluded_pending_permission'),
            ('ca_ubcim_endowment_staff_pension_historical','excluded_pending_rights'),
            ('hk_efund_ftse_mpf_equity_etf','excluded_pending_rights'),
            ('au_rest_super_option_holdings','excluded_pending_permission'),
            ('jp_amova_pension_index_topix_full_report','excluded_pending_permission'),
            ('sg_phillip_sing_income_etf_semiannual','excluded_pending_permission')):
            q=self.by[key]
            self.assertEqual(q['stage_state'],state)
            self.assertFalse(q['vintages'])
            self.assertIsNone(q['coverage_metrics'][0]['denominator'])
            self.assertTrue(all(m['processed']==0 for m in q['coverage_metrics']))
        self.assertEqual(self.by['ca_otpp_major_corporate_shares']['coverage_metrics'][1]['denominator'],4)
        self.assertEqual(self.by['hk_efund_ftse_mpf_equity_etf']['coverage_metrics'][1]['denominator'],342)

    def test_r27_geps_bounded_ranked_disclosure(self):
        q=self.by['kr_geps_domestic_top10']
        self.assertEqual(q['stage_state'],'bounded_source_stage')
        self.assertEqual(q['license_state'],'permitted_attributed')
        self.assertEqual(q['coverage_metrics'][0]['denominator'],10)
        self.assertEqual(q['coverage_metrics'][0]['processed'],10)
        self.assertIsNone(q['marketwide_ownership_denominator'])
        r=q['batch_receipts'][0]
        self.assertEqual(r['artifact_id'],17749721688)
        self.assertEqual(r['position_observations'],10)
        self.assertEqual(r['quarantine_entries'],10)
        self.assertEqual(r['source_requests']+r['prior_timeout_requests'],5)
        self.assertEqual(r['prior_failure']['successful_source_bytes'],0)
        self.assertEqual(r['reported_value_krw'],753100000000)
        self.assertFalse(r['source_market_weight_is_ownership'])
        v=q['vintages'][0]
        self.assertEqual(v['portfolio_as_of_date'],'2025-12-31')
        self.assertEqual(v['portal_registered_date'],'2026-04-28')
        self.assertEqual(v['portal_last_modified_date'],'2026-09-02')
        self.assertIsNone(v['source_document_publication_date'])
        self.assertIsNone(v['original_public_filing_date'])
        self.assertIsNone(v['latest_position_specific_amendment_date'])
        self.assertIsNone(v['native_currency'])

    def test_priority_markets_and_registrar_gate(self):
        actual={s['jurisdiction'] for s in self.entries}
        self.assertTrue(set(self.doc['priority_markets'])-{'EU'} <= actual)
        self.assertTrue(set(self.doc['eu_reviewed_members']) <= actual)
        self.assertTrue(self.doc['unknown_other_eu_member_coverage'])
        self.assertEqual(len(self.doc['eu_reviewed_members']),27)
        self.assertEqual(len(self.doc['eu_members_not_individually_reviewed']),0)
        self.assertFalse(set(self.doc['eu_reviewed_members']) & set(self.doc['eu_members_not_individually_reviewed']))
        self.assertEqual(len(self.entries),175)
        self.assertEqual(self.by['gb_cheshire_pf_holdings']['stage_state'],'excluded_pending_rights')
        self.assertEqual(sum(s['stage_state']=='bounded_source_stage' for s in self.entries),26)
        for key in ('de_company_register_voting','it_consob_major_holdings','eu_esap_future','ie_amundi_icav_reports','ca_harvest_etf_reports','jp_mufg_investment_trust_reports','au_asx_substantial_notice','gb_lg_fund_reports','gb_nottspf_holdings'):
            self.assertNotEqual(self.by[key]['stage_state'],'bounded_source_stage')
            self.assertIsNone(self.by[key]['coverage_metrics'][0]['denominator'])
        self.assertEqual(self.by['eu_esap_future']['stage_state'],'excluded_not_available_by_target')
        registrar=self.by['gb_registrar_monthly']
        self.assertIsNone(registrar['coverage_metrics'][0]['denominator'])
        self.assertEqual(registrar['stage_state'],'excluded_pending_permission')
        for country in ('CA','AU','HK','SG'):
            self.assertTrue(all(s['stage_state']!='bounded_source_stage' for s in self.entries if s['jurisdiction']==country))
        self.assertEqual(self.doc['freeze_deadline'],'2027-01-05')
        self.assertEqual(self.doc['integration_target'],'2027-01-29')
        self.assertEqual(self.doc['owner_deadline'],'2027-01-31')

    def test_r30_hu_currency_conflict_and_disjoint_tables(self):
        h=self.by['hu_mnb_raiffeisen_h1_catalogue_fund_securities']
        r=h['batch_receipts'][3]
        self.assertEqual(r['artifact_id'],17761582069)
        self.assertEqual(r['position_observations'],58)
        self.assertEqual(r['quarantine_entries'],58)
        self.assertEqual(r['valid_isins'],58)
        self.assertEqual(r['valuation_currency_conflict_rows'],2)
        self.assertEqual(r['native_denomination_counts'],{'EUR':58})
        self.assertEqual(r['canonical_eligible'],0)
        self.assertEqual(r['source_requests'],3)
        self.assertEqual({s['attachment_id'] for s in r['staged']},{'934462','934465'})
        self.assertTrue(set(s['attachment_id'] for s in r['staged']).isdisjoint(s['attachment_id'] for b in h['batch_receipts'][:3] for s in b['staged']))
        self.assertTrue(all(x['valuation_currency'] is None for x in r['staged'][0]['date_counts'].values()))
        self.assertTrue(all(x['valuation_currency']=='EUR' and x['rounding_residual']=='-1' for x in r['staged'][1]['date_counts'].values()))
        self.assertEqual(sum(x['position_observations'] if 'position_observations' in x else sum(s['counts']['positions'] for s in x['staged']) for x in h['batch_receipts']),731)
        self.assertTrue(all(v['artifact_position_counts'][-6]['valuation_currency_unresolved_rows']==1 for v in h['vintages']))

    def test_r30_apac_metadata_only_and_japan_denial(self):
        for k,state,denom in (('au_vision_active_super_option_holdings','excluded_pending_permission',31),('au_wa_public_bank_account_investment_reports','excluded_wrong_grain',2),('ca_public_accounts_loans_investments_advances','excluded_wrong_grain',1)):
            q=self.by[k]
            self.assertEqual(q['stage_state'],state)
            self.assertEqual(q['coverage_metrics'][0]['denominator'],denom)
            self.assertTrue(all(m['processed']==0 for m in q['coverage_metrics']))
            self.assertEqual(q['metadata_review_receipt']['source_positions_staged'],0)
            self.assertFalse(q['vintages'])
        self.assertEqual(self.by['au_vision_active_super_option_holdings']['coverage_metrics'][1]['denominator'],4)
        j=self.by['jp_edinet_manual']
        f=j['source_access_failure_receipts'][0]
        self.assertEqual(f['source_record_id'],'S100WWOW')
        self.assertEqual(f['http_status'],403)
        self.assertEqual(f['downloaded_bytes'],0)
        self.assertEqual(f['source_positions_staged'],0)
        self.assertEqual(j['coverage_metrics'][0]['processed'],4)
        self.assertEqual(j['coverage_metrics'][-1]['processed'],0)

    def test_r31_blf_ranked_nonadditive_source(self):
        q=self.by['tw_blf_ranked_domestic_equity']
        self.assertEqual(q['stage_state'],'bounded_source_stage')
        self.assertEqual(q['license_state'],'permitted_attributed')
        self.assertEqual(q['coverage_metrics'][0]['processed'],15)
        self.assertEqual(len(q['coverage_metrics']),137)
        self.assertTrue(all(x['denominator']==x['processed']==10 for x in q['coverage_metrics'][1:] if x['unit']=='source_rows'))
        r=q['batch_receipts'][0]
        self.assertEqual(r['artifact_id'],17764949201)
        self.assertEqual(r['source_requests'],3)
        self.assertEqual(r['position_observations'],90)
        self.assertEqual(r['quarantine_entries'],90)
        self.assertEqual(r['canonical_eligible'],0)
        self.assertEqual([x['counts']['positions'] for x in r['records']],[60,30])
        self.assertEqual(len(r['durable_handoffs']),2)
        self.assertIsNone(q['vintages'][0]['native_currency'])
        self.assertIsNone(q['vintages'][0]['original_public_filing_date'])

    def test_r31_hu_undated_and_fr_correction(self):
        h=self.by['hu_mnb_raiffeisen_h1_catalogue_fund_securities']
        r=h['batch_receipts'][-5]
        self.assertEqual(r['artifact_id'],17766795101)
        self.assertEqual(r['position_observations'],48)
        self.assertEqual(r['quarantine_entries'],48)
        self.assertEqual(r['offline_recovery_source_requests'],0)
        self.assertFalse(r['raw_pdf_parser_recovered'])
        self.assertEqual(sum(v['source_position_observations'] for v in h['vintages']),701)
        self.assertEqual(h['undated_observation_receipts'][0]['source_position_observations'],30)
        self.assertIsNone(h['undated_observation_receipts'][0]['portfolio_as_of_date'])
        f=self.by['fr_dila_oam']['batch_receipts'][18]
        self.assertEqual(f['artifact_id'],17765043867)
        self.assertEqual(f['nonadditive_threshold_rows'],7)
        self.assertEqual(f['partial_quarantine_documents'],2)
        self.assertEqual(f['recovery_source_requests'],0)
        self.assertEqual(f['prior_chain_count'],192)
        u=self.by['gb_fca_nsm_investment_trust_annual_portfolio']
        self.assertEqual(u['pending_chrysalis_candidate']['position_observations'],0)
        self.assertEqual(u['pending_chrysalis_candidate']['source_requests'],1)
        for k in ('ca_saskatchewan_pension_plan_quarterly_ranked_equity','hk_treasury_capital_investment_fund_statement'):
            s=self.by[k]
            self.assertTrue(all(m['processed']==0 for m in s['coverage_metrics']))
            self.assertFalse(s['vintages'])
            self.assertEqual(s['metadata_gate_receipt']['underlying_source_requests'],0)

    def test_r32_hu_source_class_onset_and_hold_grain(self):
        h=self.by['hu_mnb_raiffeisen_h1_catalogue_fund_securities']
        r=h['batch_receipts'][-4]
        self.assertEqual(r['artifact_id'],17768922398)
        self.assertEqual(r['position_observations'],21)
        self.assertEqual(r['quarantine_entries'],21)
        self.assertEqual(r['native_denomination_counts'],{'EUR':19,'HUF':2})
        self.assertEqual(r['type_counts'],{'reported_debt_security_nominal_not_shares':15,'reported_fund_unit':6})
        self.assertEqual(r['source_requests'],3)
        self.assertEqual(r['valid_isins'],21)
        self.assertEqual(r['unique_reported_isins'],18)
        self.assertEqual({s['attachment_id'] for s in r['staged']},{'934470','934476'})
        self.assertTrue(set(s['attachment_id'] for s in r['staged']).isdisjoint(s['attachment_id'] for b in h['batch_receipts'][:-4] for s in b['staged']))
        self.assertEqual(r['source_class_and_section_iv_receipts'][0]['classes'][1]['reported_table_dates'],['2026-07-01'])
        self.assertEqual(sum(v['iv_lines'] for v in r['source_class_and_section_iv_receipts']),19)
        self.assertEqual(h['undated_observation_receipts'][0]['source_position_observations'],30)

    def test_r32_ca_au_rights_and_jp_distinct_denial(self):
        for k in ('ca_dalhousie_endowment_listed_equities','ca_umanitoba_trust_endowment_reported_weights','au_hesta_super_option_portfolio_holdings'):
            s=self.by[k]
            self.assertEqual(s['stage_state'],'excluded_pending_permission')
            self.assertTrue(all(m['processed']==0 for m in s['coverage_metrics']))
            self.assertFalse(s['vintages'])
            self.assertEqual(s['metadata_gate_receipt']['underlying_source_requests'],0)
        j=self.by['jp_edinet_manual']
        f=j['source_access_failure_receipts'][-1]
        self.assertEqual(f['source_record_id'],'S100XI18')
        self.assertEqual(f['http_status'],403)
        self.assertEqual(f['downloaded_bytes'],0)
        self.assertEqual(j['coverage_metrics'][0]['processed'],4)

    def test_r32_uk_tr1_disjoint(self):
        s=self.by['gb_fca_tr1']
        r=next(x for x in s['batch_receipts'] if x['artifact_id']==17769925223)
        self.assertEqual(r['artifact_id'],17769925223)
        self.assertEqual(r['previous_attempted_ids_excluded'],97)
        self.assertEqual(r['source_position_rows'],6)
        self.assertEqual(r['quarantined_rows'],6)
        self.assertEqual(r['unique_issuer_isins'],6)
        self.assertEqual(r['reported_percentage_sums_verified'],6)
        self.assertEqual(r['independent_source_fields_checked'],84)
        self.assertEqual(r['canonical_eligible'],0)
        self.assertTrue(set(r['record_ids']).isdisjoint(x for b in s['batch_receipts'][:s['batch_receipts'].index(r)] for x in b.get('record_ids',[])))

    def test_r32_fr_ajot_tw_and_overlap(self):
        f=self.by['fr_dila_oam']['batch_receipts'][19]
        self.assertEqual(f['artifact_id'],17777188770)
        self.assertEqual(f['nonadditive_threshold_rows'],9)
        self.assertEqual(f['wholly_quarantined_documents'],3)
        self.assertEqual(f['prior_chain_count'],203)
        self.assertEqual(f['recovery_source_requests'],0)
        u=self.by['gb_fca_nsm_investment_trust_annual_portfolio']
        r=next(x for x in u['batch_receipts'] if x['artifact_id']==17769478874)
        self.assertEqual(r['artifact_id'],17769478874)
        self.assertEqual(r['position_observations'],27)
        self.assertEqual(r['coverage_denominator']['reported_tse_codes'],23)
        self.assertEqual(r['coverage_denominator']['total_reported_equity_exposure_gbp_thousands'],399783)
        self.assertEqual(next(v for v in u['vintages'] if v['portfolio_as_of_date']=='2026-06-30')['portfolio_as_of_date'],'2026-06-30')
        self.assertIsNone(next(v for v in u['vintages'] if v['portfolio_as_of_date']=='2026-06-30')['native_currency'])
        tw=self.by['tw_blf_ranked_domestic_equity']
        b=next(x for x in tw['batch_receipts'] if x['artifact_id']==17770585337)
        self.assertEqual(b['artifact_id'],17770585337)
        self.assertEqual(b['prior_failed_artifact']['artifact_id'],17768423799)
        self.assertEqual(b['recovery_source_requests'],0)
        self.assertEqual(b['position_observations'],30)
        self.assertEqual(tw['vintages'][0]['source_position_observations'],120)
        self.assertEqual(sum(x['position_observations'] for x in tw['batch_receipts']),1200)
        h=self.by['hu_mnb_raiffeisen_h1_catalogue_fund_securities']['overlap_audit']
        self.assertEqual(h['source_positions'],373)
        self.assertEqual(h['payload_hash_size_row_checks'],72)
        self.assertEqual(h['same_date_cross_fund_isin_groups'],41)
        self.assertEqual(h['same_fund_date_isin_duplicate_groups'],16)
        self.assertEqual(h['same_date_cross_fund_mixed_valuation_currency_groups'],38)
        self.assertEqual(h['undated_excluded_from_overlap'],30)
        self.assertEqual(h['canonical_eligible'],0)

    def test_r33_uk_censored_and_metadata_gate(self):
        s=self.by['gb_fca_tr1']
        r=next(x for x in s['batch_receipts'] if x['artifact_id']==17774530571)
        self.assertEqual(r['artifact_id'],17774530571)
        self.assertEqual(r['previous_attempted_ids_excluded'],103)
        self.assertEqual(r['censored_current_observations'],3)
        self.assertEqual(r['source_position_rows'],3)
        self.assertEqual(r['quarantined_rows'],3)
        self.assertEqual(r['independent_source_fields_checked'],72)
        self.assertEqual(r['canonical_eligible'],0)
        self.assertFalse(s['pending_censored_threshold_source_records'])
        self.assertTrue(set(r['record_ids']).isdisjoint(x for b in s['batch_receipts'][:s['batch_receipts'].index(r)] for x in b.get('record_ids',[])))
        for k,state,n in [('au_first_super_option_portfolio_holdings','excluded_pending_permission',10),('ca_bc_college_pension_top25','excluded_pending_permission',25),('ca_crown_corporations_corporate_holdings','excluded_wrong_grain',1),('sg_cpf_investment_scheme_member_count','excluded_wrong_grain',164)]:
            q=self.by[k]
            self.assertEqual(q['stage_state'],state)
            self.assertEqual(q['coverage_metrics'][0]['denominator'],n)
            self.assertEqual(q['metadata_gate_receipt']['underlying_source_requests'],0)
            self.assertFalse(q['vintages'])
            self.assertTrue(all(m['processed']==0 for m in q['coverage_metrics']))

    def test_r33_hu_trust_tw_source_dates_and_recovery(self):
        h=self.by['hu_mnb_raiffeisen_h1_catalogue_fund_securities']
        r=h['batch_receipts'][-3]
        self.assertEqual(r['artifact_id'],17774411862)
        self.assertEqual(r['position_observations'],69)
        self.assertEqual(r['quarantine_entries'],69)
        self.assertEqual(r['recovery_source_requests'],0)
        self.assertFalse(r['raw_pdf_parser_recovered'])
        self.assertEqual(r['prior_stage_files_unchanged'],7)
        self.assertEqual(r['valid_isins'],69)
        self.assertEqual(r['native_denomination_counts'],{'HUF':56,'EUR':11,'USD':2})
        self.assertEqual({s['attachment_id'] for s in r['staged']},{'934468','934469'})
        self.assertTrue(set(s['attachment_id'] for s in r['staged']).isdisjoint(s['attachment_id'] for b in h['batch_receipts'][:-3] for s in b['staged']))
        self.assertEqual(h['vintages'][0]['artifact_position_counts'][-3]['reported_date_basis_counts']['explicit_Section_II_dated_NAV_table_not_printed_next_trading_day'],3)
        u=self.by['gb_fca_nsm_investment_trust_annual_portfolio']
        r=next(x for x in u['batch_receipts'] if x['artifact_id']==17774910527)
        self.assertEqual(r['artifact_id'],17774910527)
        self.assertEqual(r['position_observations'],56)
        self.assertEqual(r['reported_value_gbp_thousands'],1121582)
        self.assertEqual(r['indexed_factual_anchor_rows']+r['original_source_only_rows'],56)
        self.assertEqual(next(v for v in u['vintages'] if v['portfolio_as_of_date']=='2026-07-31')['portfolio_as_of_date'],'2026-07-31')
        self.assertIsNone(next(v for v in u['vintages'] if v['portfolio_as_of_date']=='2026-07-31')['native_currency'])
        tw=self.by['tw_blf_ranked_domestic_equity']
        r=next(x for x in tw['batch_receipts'] if x['artifact_id']==17773517850)
        self.assertEqual(r['artifact_id'],17773517850)
        self.assertEqual(r['position_observations'],120)
        self.assertEqual(r['recovery_source_requests'],0)
        self.assertEqual(r['prior_prerequisite_failure']['source_requests'],0)
        self.assertEqual(next(v for v in tw['vintages'] if v['portfolio_as_of_date']=='2025-12-31')['portfolio_as_of_date'],'2025-12-31')
        self.assertEqual(sum(v['source_position_observations'] for v in tw['vintages']),1190)
        self.assertIsNone(next(v for v in tw['vintages'] if v['portfolio_as_of_date']=='2025-12-31')['native_currency'])

    def test_r33_fr_baseline_disjoint_and_pending_correction(self):
        r=self.by['fr_dila_oam']['batch_receipts'][20]
        self.assertEqual(r['artifact_id'],17777388261)
        self.assertEqual(r['prior_chain_count'],214)
        self.assertEqual(r['nonadditive_threshold_rows'],13)
        self.assertEqual(r['quarantined_documents'],0)
        self.assertEqual(r['wholly_quarantined_documents'],0)
        self.assertEqual(r['partial_quarantine_documents'],0)
        self.assertEqual(r['resolved_same_raw_correction']['source_requests_planned'],0)
        self.assertEqual(r['canonical_eligible'],0)
        self.assertEqual(r['next_guard_sha256'],'0de5009f08d982d170ce360a58b324a5c29753aaa23d2839ae9f68188e93b5bf')

    def test_r34_hu_tw_source_grain_and_overlap(self):
        h=self.by['hu_mnb_raiffeisen_h1_catalogue_fund_securities']
        r=h['batch_receipts'][-2]
        self.assertEqual(r['artifact_id'],17778472626)
        self.assertEqual(r['position_observations'],100)
        self.assertEqual(r['quarantine_entries'],100)
        self.assertEqual(r['duplicate_groups'],12)
        self.assertEqual(r['duplicate_lines'],24)
        self.assertEqual(r['native_denomination_counts'],{'HUF':76,'EUR':24})
        self.assertTrue(set(s['attachment_id'] for s in r['staged']).isdisjoint(s['attachment_id'] for b in h['batch_receipts'][:-2] for s in b['staged']))
        self.assertIsNone(r['source_class_and_section_iv_receipts'][0]['unselected_source_tables'][0]['denominator'])
        a=h['overlap_audit_r34']
        self.assertEqual(a['source_positions'],542)
        self.assertEqual(a['payload_hash_size_row_checks'],96)
        self.assertEqual(a['same_date_cross_fund_isin_groups'],97)
        self.assertEqual(a['same_fund_date_isin_duplicate_groups'],28)
        self.assertEqual(a['same_date_cross_fund_mixed_valuation_currency_groups'],85)
        self.assertEqual(a['undated_excluded_from_overlap'],30)
        self.assertEqual(a['canonical_eligible'],0)
        tw=self.by['tw_blf_ranked_domestic_equity']
        r=next(x for x in tw['batch_receipts'] if x['artifact_id']==17778086547)
        self.assertEqual(r['artifact_id'],17778086547)
        self.assertEqual(r['position_observations'],120)
        self.assertEqual(r['quarantine_entries'],120)
        self.assertEqual(r['source_requests'],4)
        self.assertEqual(len(r['durable_handoffs']),3)
        self.assertEqual(next(v for v in tw['vintages'] if v['portfolio_as_of_date']=='2025-06-30')['portfolio_as_of_date'],'2025-06-30')
        self.assertEqual(sum(v['source_position_observations'] for v in tw['vintages']),1190)

    def test_r34_uk_fr_apac_verified(self):
        s=self.by['gb_fca_tr1']
        r=next(x for x in s['batch_receipts'] if x['artifact_id']==17778072489)
        self.assertEqual(r['artifact_id'],17778072489)
        self.assertEqual(r['previous_attempted_ids_excluded'],106)
        self.assertEqual(r['source_position_rows'],6)
        self.assertEqual(r['quarantined_rows'],6)
        self.assertTrue(set(r['record_ids']).isdisjoint(x for b in s['batch_receipts'][:s['batch_receipts'].index(r)] for x in b.get('record_ids',[])))
        u=self.by['gb_fca_nsm_investment_trust_annual_portfolio']
        self.assertEqual(u['batch_receipts'][6]['artifact_id'],17778846332)
        self.assertEqual(u['batch_receipts'][6]['position_observations'],66)
        self.assertEqual(u['batch_receipts'][6]['reported_value_gbp_thousands'],836791)
        self.assertIsNone(u['vintages'][-2]['native_currency'])
        f=self.by['fr_dila_oam']['batch_receipts'][21]
        self.assertEqual(f['artifact_id'],17782307026)
        self.assertEqual(f['prior_chain_count'],225)
        self.assertEqual(f['nonadditive_threshold_rows'],12)
        self.assertEqual(f['wholly_quarantined_documents'],1)
        self.assertEqual(f['canonical_eligible'],0)
        for key in ('au_cfs_option_portfolio_holdings','ca_dynamic_funds_quarterly_portfolio_top25','jp_daiwa_ifree_etf_reported_ranked_holdings','hk_csop_etf_annual_investment_portfolios','sg_uobam_etf_semiannual_fund_reports'):
            s=self.by[key]
            self.assertEqual(s['stage_state'],'excluded_pending_permission')
            self.assertTrue(all(m['processed']==0 for m in s['coverage_metrics']))
            self.assertIsNone(s['marketwide_ownership_denominator'])

    def test_r35_verified_disjoint_batches(self):
        for key, count, artifact in (
            ('gb_fca_tr1',6,17781706799),
            ('gb_fca_nsm_investment_trust_annual_portfolio',70,17782481657),
            ('hu_mnb_raiffeisen_h1_catalogue_fund_securities',189,17782610961),
            ('tw_blf_ranked_domestic_equity',120,17782675291),
        ):
            r=next(x for x in self.by[key]['batch_receipts'] if x['artifact_id']==artifact)
            self.assertEqual(r['artifact_id'],artifact)
            self.assertEqual(r.get('position_observations',r.get('source_position_rows')),count)
            self.assertEqual(r['canonical_eligible'],0)
        f=self.by['fr_dila_oam']['batch_receipts'][22]
        self.assertEqual(f['artifact_id'],17785877519)
        self.assertEqual(f['nonadditive_threshold_rows'],9)
        self.assertEqual(f['recovery_source_requests'],0)
        self.assertEqual(len({r for b in self.by['fr_dila_oam']['batch_receipts'] for r in b['record_ids']}),445)
        self.assertEqual(sum(x.get('metadata_gate_receipt',{}).get('commit_sha')=='df2608a4ea131b7261317f62c44025b84cd80b37' for x in self.entries),5)

    def test_r36_verified_source_only(self):
        uk=self.by['gb_fca_tr1']
        self.assertEqual(uk['coverage_metrics'][0]['processed'],214)
        trust=self.by['gb_fca_nsm_investment_trust_annual_portfolio']
        self.assertEqual(trust['batch_receipts'][8]['position_observations'],36)
        self.assertEqual(trust['coverage_metrics'][-1]['processed'],964)
        fr=self.by['fr_dila_oam']['batch_receipts'][23]
        self.assertEqual(fr['artifact_id'],17785494700)
        self.assertEqual(fr['nonadditive_threshold_rows'],12)
        tw=self.by['tw_blf_ranked_domestic_equity']
        self.assertEqual(next(x for x in tw['batch_receipts'] if x['artifact_id']==17785434519)['artifact_id'],17785434519)
        self.assertEqual(next(x for x in tw['batch_receipts'] if x['artifact_id']==17785434519)['quarantine_entries'],120)
        self.assertEqual(next(v for v in tw['vintages'] if v['portfolio_as_of_date']=='2024-06-30')['portfolio_as_of_date'],'2024-06-30')
        self.assertEqual(tw['coverage_metrics'][0]['processed'],15)
        q=self.by['hu_mnb_mbh_quarterly_reported_shareholders']
        self.assertEqual(q['batch_receipts'][0]['position_observations'],14)
        self.assertEqual(q['batch_receipts'][0]['document_lineage_review']['same_position_observation_overlap_groups'],7)
        self.assertFalse(q['batch_receipts'][0]['raw_text_parser_verified'])
        self.assertFalse(self.doc['canonical_release_verified'])

    def test_r37_fr_disjoint_artifact(self):
        route=self.by['fr_dila_oam']
        a=route['batch_receipts'][24]
        self.assertEqual(a['artifact_id'],17878101787)
        self.assertEqual(a['superseded_interpretation']['artifact_id'],17790166897)
        self.assertEqual(a['prior_chain_count'],258)
        self.assertEqual(a['nonadditive_threshold_rows'],11)
        self.assertEqual(a['wholly_quarantined_documents'],1)
        self.assertEqual(a['quarantine_entries'],2)
        self.assertEqual(a['canonical_eligible'],0)
        self.assertTrue(set(a['record_ids']).isdisjoint(x for b in route['batch_receipts'][:24] for x in b['record_ids']))

    def test_r38_uk_fr_pspf_and_legal_gates(self):
        u=next(x for x in self.by['gb_fca_tr1']['batch_receipts'] if x['artifact_id']==17877582511)
        self.assertEqual((u['artifact_id'],u['source_position_rows'],u['censored_current_observations'],u['canonical_eligible']),(17877582511,6,1,0))
        self.assertEqual(u['previous_attempted_ids_excluded'],124)
        self.assertEqual(u['independent_source_fields_checked'],46)
        self.assertEqual(len(u['staged_records']),6)
        self.assertTrue(set(u['record_ids']).isdisjoint(x for b in self.by['gb_fca_tr1']['batch_receipts'][:self.by['gb_fca_tr1']['batch_receipts'].index(u)] for x in b.get('record_ids',[])))
        q=self.by['fr_dila_oam']['batch_receipts'][25]
        self.assertEqual((q['artifact_id'],q['staged_documents'],q['nonadditive_threshold_rows'],q['wholly_quarantined_documents']),(17879954030,11,11,2))
        self.assertEqual(q['manual_partial_holds'],[])
        self.assertEqual(q['superseded_interpretation']['artifact_id'],17877323236)
        self.assertEqual(q['superseded_interpretation']['superseded_interpretation']['artifact_id'],17878076365)
        self.assertEqual(q['superseded_interpretation']['superseded_interpretation']['manual_partial_holds'],['646626_20260921'])
        self.assertEqual(q['prior_chain_count'],269)
        self.assertEqual(q['canonical_eligible'],0)
        self.assertTrue(set(q['record_ids']).isdisjoint(x for b in self.by['fr_dila_oam']['batch_receipts'][:25] for x in b['record_ids']))
        t=self.by['tw_pspf_ranked_domestic_equity']
        self.assertEqual(sum(v['source_position_observations'] for v in t['vintages']),30)
        f=t['failure_receipts'][-1]
        self.assertEqual((f['logical_source_requests'],f['successful_source_requests'],f['new_positions']),(2,0,0))
        self.assertEqual(f['pdf_get']['artifact_id'],17878151937)
        for name in ('jp_kkr_pension_holdings','jp_chikyoren_pension_holdings','au_supersa_funds_sa_options','au_gesb','hk_mpfa_scheme_reports','hk_trahk_daily_monthly_full_holdings','sg_temasek_major_investments'):
            r=self.by[name]
            self.assertEqual(r['license_state'],'restricted_permission_required')
            self.assertNotEqual(r['stage_state'],'bounded_source_stage')
            self.assertTrue(all(m['processed']==0 for m in r['coverage_metrics']))

    def test_r38_hu_annual_report_nonadditive_and_capital_failure(self):
        s=self.by['hu_mnb_mbh_annual_reported_shareholders']
        self.assertEqual(s['license_state'],'conditional')
        v=s['vintages'][0]
        self.assertEqual((v['portfolio_as_of_date'],v['source_position_observations'],v['nonadditive_same_tuple_groups'],v['quarantine_entries']),('2025-12-31',14,7,20))
        self.assertEqual(v['ownership_denominator_shares'],322529625)
        self.assertEqual({x['source_document_publication_date'] for x in v['document_versions']},{'2026-04-02','2026-04-21'})
        self.assertEqual(len({x['raw_pdf_sha256'] for x in v['document_versions']}),1)
        self.assertTrue(all(x['original_public_filing_date'] is None and x['latest_position_specific_amendment_date'] is None and x['trade_date'] is None for x in v['document_versions']))
        r=s['batch_receipts'][0]
        self.assertEqual((r['artifact_id'],r['source_requests'],r['replayed_exact_bundles'],r['prior_cross_archive_payload_hash_checks']),(17877043793,8,2,54))
        self.assertEqual(r['document_lineage_review']['incremental_unique_named_holder_groups_vs_monthly'],0)
        self.assertEqual(r['canonical_eligible'],0)
        c=self.by['hu_mnb_mbh_monthly_share_capital_reference']
        self.assertEqual(c['stage_state'],'excluded_wrong_grain')
        self.assertEqual(c['coverage_metrics'][0]['processed'],0)
        self.assertEqual(len(c['failure_receipts'][0]['failed_documents']),2)
        self.assertEqual(c['failure_receipts'][0]['normalized_denominator_documents'],0)

    def test_r39_uk_disjoint_bounded_tr1(self):
        s=self.by['gb_fca_tr1']
        r=next(x for x in s['batch_receipts'] if x['artifact_id']==17880286865)
        self.assertEqual((r['artifact_id'],r['source_position_rows'],r['censored_current_observations'],r['canonical_eligible']),(17880286865,6,1,0))
        self.assertEqual(r['previous_attempted_ids_excluded'],130)
        self.assertEqual(r['independent_source_fields_checked'],58)
        self.assertEqual(len(r['staged_records']),6)
        self.assertTrue(set(r['record_ids']).isdisjoint(x for b in s['batch_receipts'][:s['batch_receipts'].index(r)] for x in b.get('record_ids',[])))
        self.assertEqual(s['coverage_metrics'][0]['processed'],214)
        self.assertIsNone(s['marketwide_ownership_denominator'])

    def test_r39_fr_HU_reference_EAPF_coverage(self):
        f=self.by['fr_dila_oam']
        r=f['batch_receipts'][26]
        self.assertEqual((r['artifact_id'],r['staged_documents'],r['nonadditive_threshold_rows'],r['wholly_quarantined_documents']),(17880861681,11,11,2)
        )
        self.assertEqual(r['superseded_interpretation']['artifact_id'],17881025444)
        self.assertEqual(r['prior_chain_count'],280)
        self.assertTrue(set(r['record_ids']).isdisjoint(x for b in f['batch_receipts'][:26] for x in b['record_ids']))
        c=self.by['hu_mnb_mbh_monthly_share_capital_reference']
        self.assertEqual(c['stage_state'],'excluded_wrong_grain')
        self.assertEqual(c['coverage_metrics'][0]['processed'],0)
        self.assertEqual(c['reference_document_metrics'][0]['processed'],2)
        n=c['reference_recovery_receipt']
        self.assertEqual((n['artifact_id'],n['source_requests'],n['source_positions'],n['prior_pdf_and_metadata_hashes_identical']),(17880082540,4,0,2))
        self.assertEqual(n['june_same_date_position_version_ratio_checks'],14)
        self.assertEqual(n['june_both_candidate_voting_bases_match'],14)
        self.assertIsNone(n['net_voting_denominator_verified'])
        self.assertEqual({x['reported_issued_shares'] for x in n['reference_facts']},{322529625})
        self.assertEqual({x['reported_total_treasury_shares'] for x in n['reference_facts']},{180712,291077})
        e=self.by['gb_eapf_quarterly']['shared_issuer_source_coverage_r39']
        self.assertEqual((e['source_rows_reopened'],e['manifest_payload_hash_checks'],e['source_requests'],e['source_positions_added']),(13998,18,0,0))
        self.assertEqual(len(e['checks']),9)
        self.assertEqual({x['test_issuer'] for x in e['checks']},{'KDP','AAPL','NVDA'})
        self.assertTrue(all(x['exact_identifier_name_matches']==1 and not x['canonical_identity_verified'] for x in e['checks']))
        self.assertEqual(sum(x['name_only_candidates'] for x in e['checks']),2)

    def test_r39_SAINTS_new_vintage_not_new_fund_and_NZ_gates(self):
        s=self.by['gb_fca_nsm_investment_trust_annual_portfolio']
        r=next(x for x in s['batch_receipts'] if x['artifact_id']==17881120862)
        self.assertEqual((r['artifact_id'],r['position_observations'],r['reported_value_gbp_thousands'],r['incremental_distinct_fund_count']),(17881120862,69,832243,0))
        self.assertEqual(r['reported_fund_lei'],'549300NF03XVC5IFB447')
        self.assertEqual(r['prior_same_fund_different_vintage_artifact_id'],17782481657)
        self.assertEqual(r['source_scope_counts'],{'bonds':10,'global_equities':54,'infrastructure_equities':5})
        v=next(v for v in s['vintages'] if v['portfolio_as_of_date']=='2026-06-30')
        self.assertEqual((v['source_position_observations'],v['distinct_source_scope_count']),(170,4))
        self.assertEqual({x['source_position_observations'] for x in v['source_scope_vintages']},{16,27,58,69})
        self.assertEqual(sum(v['source_position_observations'] for v in s['vintages']),964)
        self.assertEqual(s['coverage_metrics'][-1]['processed'],964)
        n=self.by['nz_super_direct']
        self.assertEqual(sum(v['source_position_observations'] for v in n['vintages'] if v['portfolio_as_of_date']!='2025-06-30'),2082)
        self.assertTrue(all(v['valuation_currency']=='NZD' and v['native_currency'] is None and v['supersedes_interpretation_artifact_id']==17655367220 for v in n['vintages'] if v['portfolio_as_of_date']!='2025-06-30'))
        a=n['source_currency_restatement_r39']
        self.assertEqual(a['artifact_id'],17880955508)
        self.assertEqual(a['receipt']['new_source_positions'],0)
        self.assertEqual(a['receipt']['source_requests'],0)
        self.assertEqual(a['receipt']['position_observations_reinterpreted'],2082)
        f=self.by['nz_super_substantial_product_holdings']
        self.assertEqual(f['stage_state'],'excluded_source_validation')
        self.assertEqual(f['license_state'],'permitted_attributed')
        self.assertEqual((f['coverage_metrics'][0]['denominator'],f['coverage_metrics'][0]['processed']),(19,0))
        self.assertFalse(f['vintages'])

    def test_r40_uk_fr_trust_HU_CA_verified_and_fail_closed(self):
        u=self.by['gb_fca_tr1']
        x=next(x for x in u['batch_receipts'] if x['artifact_id']==17883405889)
        self.assertEqual((x['artifact_id'],x['selected_documents'],x['source_position_rows'],x['censored_current_observations'],x['failed_documents'],x['canonical_eligible']),(17883405889,6,5,2,1,0))
        self.assertEqual(x['previous_attempted_ids_excluded'],136)
        self.assertEqual(x['independent_source_fields_checked'],51)
        self.assertEqual(len(set(x['attempted_ids'])),6)
        self.assertTrue(set(x['attempted_ids']).isdisjoint(y for b in u['batch_receipts'][:u['batch_receipts'].index(x)] for y in b.get('record_ids',[])))
        self.assertNotIn(x['failed'][0]['record_id'],x['record_ids'])
        f=next(x for x in self.by['fr_dila_oam']['batch_receipts'] if x['artifact_id']==17883561419)
        self.assertEqual((f['artifact_id'],f['staged_documents'],f['nonadditive_threshold_rows'],f['wholly_quarantined_documents'],f['recovery_source_requests']),(17883561419,11,7,4,0))
        self.assertEqual(f['superseded_interpretation']['artifact_id'],17881959222)
        self.assertEqual(f['record_ids'],f['superseded_interpretation']['record_ids'])
        self.assertTrue(set(f['record_ids']).isdisjoint(y for b in self.by['fr_dila_oam']['batch_receipts'][:self.by['fr_dila_oam']['batch_receipts'].index(f)] for y in b['record_ids']))
        self.assertEqual(f['new_anchor_offset'],301)
        s=self.by['gb_fca_nsm_investment_trust_annual_portfolio']
        r=next(x for x in s['batch_receipts'] if x['artifact_id']==17883167945)
        self.assertEqual((r['artifact_id'],r['position_observations'],r['reported_value_gbp_thousands'],r['balance_sheet_securities_gbp_thousands'],r['incremental_distinct_fund_count']),(17883167945,69,915549,915545,0))
        self.assertEqual(r['schedule_minus_balance_sheet_gbp_thousands'],4)
        self.assertEqual(next(v for v in s['vintages'] if v['portfolio_as_of_date']=='2025-06-30')['source_position_observations'],69)
        self.assertEqual(len(s['vintages']),10)
        m=self.by['hu_mnb_mbh_monthly_issuer_snapshot']
        v=next(v for v in m['vintages'] if v['portfolio_as_of_date']=='2026-09-30')
        a,b=v['document_versions']
        self.assertEqual(a['raw_pdf_sha256'],b['raw_pdf_sha256'])
        self.assertEqual(b['related_original_record_id'],a['source_record_id'])
        self.assertEqual((v['original_public_filing_date'],b['source_document_publication_date'],b['position_specific_amendment_date']),('2026-10-02','2026-10-05',None))
        self.assertEqual((v['source_position_observations'],v['same_asof_document_position_observations'],b['incremental_distinct_position_groups']),(7,14,0))
        for key in ('ca_boc_own_fixed_income_par_holdings',):
            k=self.by[key]
            self.assertEqual(k['stage_state'],'excluded_source_validation')
            self.assertFalse(k['vintages'])
            self.assertTrue(all(m['processed']==0 for m in k['coverage_metrics']))
        self.assertEqual(self.by['ca_boc_own_fixed_income_par_holdings']['failure_receipts'][0]['source_http_status'],403)
        self.assertFalse(self.doc['canonical_release_verified'])

    def test_r41_verified_disjoint_and_indexed_manual_only(self):
        uk=self.by['gb_fca_tr1']
        r=next(x for x in uk['batch_receipts'] if x['artifact_id']==17885384351)
        self.assertEqual((r['artifact_id'],r['selected_documents'],r['source_position_rows'],r['censored_current_observations'],r['canonical_eligible']),(17885384351,6,6,1,0))
        self.assertEqual(r['previous_attempted_ids_excluded'],142)
        self.assertEqual(r['independent_source_fields_checked'],63)
        self.assertTrue(set(r['attempted_ids']).isdisjoint(i for b in uk['batch_receipts'][:uk['batch_receipts'].index(r)] for i in b.get('record_ids',[])))
        fr=self.by['fr_dila_oam']
        f=next(x for x in fr['batch_receipts'] if x['artifact_id']==17885113151)
        self.assertEqual((f['artifact_id'],f['staged_documents'],f['nonadditive_threshold_rows'],f['contributing_documents'],f['wholly_quarantined_documents'],f['recovery_source_requests']),(17885113151,11,10,9,2,0))
        self.assertEqual(f['superseded_interpretation']['artifact_id'],17885613307)
        self.assertEqual(f['record_ids'],f['superseded_interpretation']['record_ids'])
        self.assertTrue(set(f['record_ids']).isdisjoint(i for b in fr['batch_receipts'][:fr['batch_receipts'].index(f)] for i in b['record_ids']))
        self.assertEqual(f['new_anchor_offset'],312)
        s=self.by['gb_fca_nsm_investment_trust_annual_portfolio']
        r=next(x for x in s['batch_receipts'] if x['artifact_id']==17885931272)
        self.assertEqual((r['artifact_id'],r['position_observations'],r['reported_value_gbp_thousands'],r['balance_sheet_nav_gbp_thousands']),(17885931272,32,1697977,1720475))
        v=next(v for v in s['vintages'] if v['portfolio_as_of_date']=='2025-12-31')
        self.assertEqual((v['source_position_observations'],v['distinct_source_scope_count']),(102,2))
        self.assertEqual({x['reported_fund_lei'] for x in v['source_scope_vintages']},{'549300NF03XVC5IFB447','52990070BDK2OKX5TH79'})
        self.assertEqual(sum(x['source_position_observations'] for x in s['vintages']),964)
        nz=self.by['nz_super_direct']
        r=nz['batch_receipts'][-1]
        self.assertEqual((r['artifact_id'],r['position_observations'],r['scope_nz_overlap_rows'],r['explicit_percentage_rows'],r['missing_percentage_rows'],r['recovery_source_requests']),(17885553942,1138,50,49,1,0))
        self.assertEqual(r['prior_acquisition']['artifact_id'],17884798854)
        self.assertEqual(sum(v['source_position_observations'] for v in nz['vintages']),3220)
        self.assertIsNone(r['source_native_currency'])
        self.assertEqual(r['valuation_currency'],'NZD')
        self.assertEqual(r['receipt']['result']['issuer_smoke_tests']['KDP'][0]['shares'],'499581')
        h=self.by['hu_mnb_mbh_debt_issuer_equity_summary']
        self.assertEqual(h['stage_state'],'bounded_source_stage')
        self.assertEqual((h['batch_receipts'][0]['artifact_id'],h['batch_receipts'][0]['position_observations'],h['batch_receipts'][0]['indirect_relationship_candidates'],h['batch_receipts'][0]['incremental_distinct_holder_asof_groups']),(17885747587,7,3,0))
        self.assertFalse(h['batch_receipts'][0]['raw_text_parser_verified'])
        self.assertFalse(h['batch_receipts'][0]['raw_parser_recovered'])
        self.assertEqual(h['failure_receipts'][1]['artifact_id'],17886175589)
        self.assertEqual(h['failure_receipts'][0]['raw_pdf_sha256'],h['failure_receipts'][1]['raw_pdf_sha256'])
        self.assertEqual(h['coverage_metrics'][3]['processed'],0)
        self.assertIsNone(h['vintages'][0]['reported_equity_isin'])
        self.assertFalse(self.doc['canonical_release_verified'])

    def test_r42_uk_fr_new_batches(self):
        uk=self.by['gb_fca_tr1']
        r=next(x for x in uk['batch_receipts'] if x['artifact_id']==17888925385)
        self.assertEqual((r['previous_attempted_ids_excluded'],r['selected_documents'],r['source_position_rows'],r['censored_current_observations'],r['independent_source_fields_checked'],r['canonical_eligible']),(148,6,6,1,53,0))
        self.assertTrue(set(r['attempted_ids']).isdisjoint(i for b in uk['batch_receipts'][:uk['batch_receipts'].index(r)] for i in b.get('attempted_ids',b.get('record_ids',[]))))
        fr=self.by['fr_dila_oam']
        f=next(x for x in fr['batch_receipts'] if x['artifact_id']==17888870621)
        self.assertEqual((f['prior_chain_count'],f['staged_documents'],f['nonadditive_threshold_rows'],f['wholly_quarantined_documents'],f['new_anchor_offset'],f['canonical_eligible']),(313,11,10,1,323,0))
        self.assertTrue(set(f['record_ids']).isdisjoint(i for b in fr['batch_receipts'][:fr['batch_receipts'].index(f)] for i in b['record_ids']))
        self.assertEqual(f['next_guard_sha256'],'d376e382f23ae3ee44ca5547503c07fb23caf4e49680970f9ff65fbbb315ac5e')

    def test_r42_otp_and_murray_source_dates(self):
        o=self.by['hu_mnb_otp_quarterly_reported_shareholders']
        self.assertEqual(o['stage_state'],'bounded_source_stage')
        r=o['batch_receipts'][0]
        self.assertEqual((r['artifact_id'],r['source_documents'],r['position_observations'],r['distinct_source_row_groups'],r['distinct_corporate_holder_asof_groups'],r['canonical_eligible']),(17888298670,2,10,5,3,0))
        self.assertTrue(r['independent_offline_replay'])
        self.assertEqual(r['source_facts'][0]['reported_rows'],r['source_facts'][1]['reported_rows'])
        self.assertNotEqual(r['source_facts'][0]['raw_pdf_sha256'],r['source_facts'][1]['raw_pdf_sha256'])
        self.assertEqual(r['source_facts'][0]['reported_rows'][1]['shares'],sum(x['shares'] for x in r['source_facts'][0]['reported_rows'][2:4]))
        v=o['vintages'][0]
        self.assertIsNone(v['latest_position_specific_amendment_date'])
        self.assertEqual(v['ownership_denominator_shares'],280000010)
        self.assertEqual([x['source_record_id'] for x in v['document_versions']],['K395251/2026','K395254/2026'])
        u=self.by['gb_fca_nsm_investment_trust_annual_portfolio']
        a=next(x for x in u['batch_receipts'] if x['artifact_id']==17887858327)
        self.assertEqual((a['position_observations'],a['reported_value_gbp_thousands'],a['summary_nav_gbp_thousands']),(58,2162779,2094665))
        self.assertEqual(a['canonical_eligible'],0)
        self.assertEqual(sum(x['source_position_observations'] for x in u['vintages']),964)

    def test_r42_apac_historical_supplement_and_failed_closed(self):
        tw=self.by['tw_blf_ranked_domestic_equity']
        r=next(x for x in tw['batch_receipts'] if x['artifact_id']==17888137516)
        self.assertEqual((r['position_observations'],r['quarantine_entries'],r['source_documents'],r['canonical_eligible']),(30,30,1,0))
        self.assertEqual(r['records'][0]['portfolio_as_of_date'],'2023-12-31')
        self.assertEqual(sum(r['records'][0]['source_scope_denominators'].values()),30)
        self.assertEqual(tw['coverage_metrics'][0]['processed'],15)
        nz=self.by['nz_super_direct']
        f=next(x for x in nz['failure_receipts'] if x['artifact_id']==17888895036)
        self.assertEqual((f['source_position_observations'],f['source_requests'],f['source_row_denominator']),(0,3,None))
        self.assertEqual(sum(x['source_position_observations'] for x in nz['vintages']),3220)
        self.assertIsNone(nz['marketwide_ownership_denominator'])
        self.assertEqual(self.by['nz_acc_ranked_listed_equity_2025']['stage_state'],'excluded_pending_permission')

    def test_r43_new_handoffs_and_grain(self):
        uk=self.by['gb_fca_tr1']
        r=next(x for x in uk['batch_receipts'] if x['artifact_id']==17890493199)
        self.assertEqual((r['artifact_id'],r['previous_attempted_ids_excluded'],r['source_position_rows'],r['censored_current_observations'],r['independent_source_fields_checked'],r['canonical_eligible']),(17890493199,154,6,1,65,0))
        self.assertTrue(set(r['attempted_ids']).isdisjoint(i for b in uk['batch_receipts'][:uk['batch_receipts'].index(r)] for i in b.get('attempted_ids',b.get('record_ids',[]))))
        fr=self.by['fr_dila_oam']
        f=next(x for x in fr['batch_receipts'] if x['artifact_id']==17890482046)
        self.assertEqual((f['artifact_id'],f['prior_chain_count'],f['staged_documents'],f['nonadditive_threshold_rows'],f['wholly_quarantined_documents'],f['new_anchor_offset'],f['canonical_eligible']),(17890482046,324,11,8,3,334,0))
        self.assertEqual(f['next_guard_sha256'],'bb810a1c52e3eb6ad7d815a7feba76cae1bd0c8324e8ebdb6fe81e9649762e15')
        self.assertTrue(set(f['record_ids']).isdisjoint(i for b in fr['batch_receipts'][:fr['batch_receipts'].index(f)] for i in b['record_ids']))
        o=self.by['hu_mnb_otp_quarterly_reported_shareholders']
        a=next(x for x in o['batch_receipts'] if x['artifact_id']==17891050933)
        self.assertEqual((a['artifact_id'],a['source_documents'],a['position_observations'],a['distinct_corporate_holder_asof_groups'],a['canonical_eligible']),(17891050933,1,5,3,0))
        self.assertEqual({v['portfolio_as_of_date']:v['source_position_observations'] for v in o['vintages']},{'2026-06-30':10,'2026-09-30':5,'2026-03-31':5,'2025-09-30':4})
        s=self.by['hu_mnb_spp_quarterly_reported_shareholders']
        b=s['batch_receipts'][0]
        self.assertEqual((b['source_position_observations'],b['distinct_reported_holder_asof_groups'],b['quarantine_entries'],b['canonical_eligible']),(15,5,18,0))
        self.assertFalse(b['raw_parser_recovered'])
        self.assertFalse(b['raw_text_parser_verified'])
        self.assertEqual(b['scope_row_denominators'],{'gross_capital_all_classes':5,'gross_capital_special_decision_votes':5,'listed_series':5})
        self.assertEqual(s['vintages'][0]['portfolio_as_of_date'],'2026-03-31')
        tw=self.by['tw_blf_ranked_domestic_equity']
        c=next(x for x in tw['batch_receipts'] if x['artifact_id']==17889748841)
        self.assertEqual((c['artifact_id'],c['source_documents'],c['position_observations'],c['actual_dated_rows'],c['position_date_conflict_rows'],c['canonical_eligible']),(17889748841,2,90,80,10,0))
        self.assertEqual(sum(v['source_position_observations'] for v in tw['vintages']),1190)
        self.assertEqual(tw['undated_source_observations'][0]['source_position_observations'],10)
        self.assertIsNone(tw['undated_source_observations'][0]['portfolio_as_of_date'])
        u=self.by['gb_fca_nsm_investment_trust_annual_portfolio']
        d=next(x for x in u['failure_receipts'] if x['artifact_id']==17891015888)
        self.assertEqual((d['artifact_id'],d['position_observations'],d['canonical_eligible_rows']),(17891015888,0,0))
        self.assertFalse(self.doc['canonical_release_verified'])

    def test_r44_disjoint_and_corrected_receipts(self):
        uk=self.by['gb_fca_tr1']
        r=next(x for x in uk['batch_receipts'] if x['artifact_id']==17893072091)
        self.assertEqual((r['previous_attempted_ids_excluded'],r['source_position_rows'],r['censored_current_observations'],r['independent_source_fields_checked'],r['canonical_eligible']),(160,6,0,66,0))
        self.assertTrue(set(r['attempted_ids']).isdisjoint(i for b in uk['batch_receipts'][:uk['batch_receipts'].index(r)] for i in b.get('attempted_ids',b.get('record_ids',[]))))
        fr=self.by['fr_dila_oam']
        f=next(x for x in fr['batch_receipts'] if x['artifact_id']==17892739507)
        self.assertEqual((f['original_artifact_id'],f['prior_chain_count'],f['staged_documents'],f['nonadditive_threshold_rows'],f['wholly_quarantined_documents'],f['partial_quarantine_documents'],f['new_anchor_offset'],f['canonical_eligible']),(17893012119,335,11,12,1,1,345,0))
        self.assertEqual(f['next_guard_sha256'],'6594cb724dbecd94e85ec9e1ffc0ed2bb69fc232a8b73d16c247537686189301')
        self.assertTrue(set(f['record_ids']).isdisjoint(i for b in fr['batch_receipts'][:fr['batch_receipts'].index(f)] for i in b['record_ids']))
        o=self.by['hu_mnb_otp_quarterly_reported_shareholders']
        a=next(x for x in o['batch_receipts'] if x['artifact_id']==17893170994)
        self.assertEqual((a['source_documents'],a['position_observations'],a['distinct_corporate_holder_asof_groups'],a['canonical_eligible']),(1,5,3,0))
        self.assertTrue(a['raw_text_parser_verified'])
        v=next(x for x in o['vintages'] if x['portfolio_as_of_date']=='2026-03-31')
        self.assertEqual(v['original_public_filing_date'],'2026-05-15')
        self.assertIsNone(v['latest_position_specific_amendment_date'])
        s=self.by['hu_mnb_spp_quarterly_reported_shareholders']
        b=next(x for x in s['failure_receipts'] if x['artifact_id']==17893540799)
        self.assertFalse(b['raw_parser_recovered'])
        self.assertEqual(b['raw_pdf_sha256'],b['prior_raw_sha256'])
        self.assertEqual(b['incremental_source_observations'],0)
        tw=self.by['tw_blf_ranked_domestic_equity']
        c=next(x for x in tw['batch_receipts'] if x['artifact_id']==17893360822)
        self.assertEqual((c['source_documents'],c['position_observations'],c['actual_dated_rows'],c['position_date_conflict_rows'],c['recovery_source_requests'],c['canonical_eligible']),(1,60,60,0,0,0))
        self.assertEqual(tw['coverage_metrics'][0]['processed'],15)
        self.assertEqual(sum(x['position_observations'] for x in tw['batch_receipts']),1200)
        self.assertEqual(sum(v['source_position_observations'] for v in tw['vintages']),1190)
        self.assertEqual(self.by['ca_alberta_heritage_top10']['metadata_gate_r44']['source_position_observations'],0)
        trust=self.by['gb_fca_nsm_investment_trust_annual_portfolio']
        d=next(x for x in trust['failure_receipts'] if x['artifact_id']==17892624757)
        self.assertFalse(d['exact_prior_raw_sha256_match'])
        self.assertEqual(d['position_observations'],0)
        a=trust['manual_indexed_batch_receipts'][0]
        self.assertEqual((a['source_documents'],a['position_observations'],a['previous_raw_stage'],a['cumulative_verified_manual_inclusive'],a['canonical_eligible']),(1,54,742,796,0))
        self.assertFalse(a['raw_text_parser_verified'])
        self.assertEqual(trust['manual_indexed_vintages'][0]['portfolio_as_of_date'],'2025-06-30')
        self.assertEqual(sum(x['source_position_observations'] for x in trust['vintages']),964)
        self.assertFalse(self.doc['canonical_release_verified'])

    def test_r45_source_batches_and_correct_target_denominators(self):
        uk=self.by['gb_fca_tr1']
        r=next(x for x in uk['batch_receipts'] if x['artifact_id']==17894902940)
        self.assertEqual((r['previous_attempted_ids_excluded'],r['source_position_rows'],r['censored_current_observations'],r['independent_source_fields_checked'],r['canonical_eligible']),(166,6,1,63,0))
        self.assertTrue(set(r['attempted_ids']).isdisjoint(i for b in uk['batch_receipts'][:uk['batch_receipts'].index(r)] for i in b.get('attempted_ids',b.get('record_ids',[]))))
        fr=self.by['fr_dila_oam']
        f=next(x for x in fr['batch_receipts'] if x['artifact_id']==17896060232)
        self.assertEqual((f['original_artifact_id'],f['prior_chain_count'],f['staged_documents'],f['nonadditive_threshold_rows'],f['quarantined_documents'],f['new_anchor_offset'],f['canonical_eligible']),(17895427603,346,11,11,0,356,0))
        self.assertTrue(set(f['record_ids']).isdisjoint(i for b in fr['batch_receipts'][:fr['batch_receipts'].index(f)] for i in b['record_ids']))
        o=self.by['hu_mnb_otp_quarterly_reported_shareholders']
        a=next(x for x in o['batch_receipts'] if x['artifact_id']==17895626654)
        self.assertEqual((a['source_documents'],a['position_observations'],a['quarantine_entries'],a['canonical_eligible']),(1,4,6,0))
        self.assertEqual(o['failure_receipts'][0]['source_position_observations'],0)
        b=o['manual_indexed_batch_receipts'][0]
        self.assertEqual((b['source_documents'],b['source_position_observations'],b['quarantine_entries'],b['recovery_source_requests']),(1,5,6,0))
        self.assertFalse(b['raw_text_parser_verified'])
        self.assertIsNone(o['manual_indexed_vintages'][0]['source_document_publication_date'])
        self.assertEqual(o['manual_indexed_vintages'][0]['original_public_filing_date'],'2026-03-06')
        tw=self.by['tw_blf_ranked_domestic_equity']
        c=next(x for x in tw['batch_receipts'] if x['artifact_id']==17895222168)
        self.assertEqual((c['source_documents'],c['position_observations'],c['actual_dated_rows'],c['canonical_eligible']),(2,60,60,0))
        q=tw['coverage_classification_r45']
        self.assertEqual((q['verified_target_documents'],q['verified_target_rank_rows'],q['verified_prior_actual_rank_rows'],q['unresolved_actual_date_rows'],q['all_held_rank_rows']),(6,240,590,10,840))
        self.assertEqual(sum(v['source_position_observations'] for v in tw['vintages'] if v['portfolio_as_of_date'] in q['actual_source_target_dates']),240)
        self.assertEqual(sum(v['source_position_observations'] for v in tw['vintages'] if v['portfolio_as_of_date'] not in q['actual_source_target_dates']),950)
        self.assertEqual(self.by['tw_pspf_ranked_domestic_equity']['coverage_classification_r45']['verified_target_rank_rows'],30)
        self.assertEqual(self.by['gb_fca_nsm_investment_trust_annual_portfolio']['coverage_metrics'][0]['processed'],17)
        self.assertEqual(self.by['ca_psp_investments_capital_markets']['stage_state'],'excluded_wrong_grain')
        self.assertFalse(self.doc['canonical_release_verified'])

    def test_r46_verified_disjoint_source_batches(self):
        fi=self.by['se_fi_ucits']; v=next(v for v in fi['vintages'] if v['portfolio_as_of_date']=='2025-09-30')
        self.assertEqual((v['source_position_observations'],v['quarantine_entries'],v['canonical_eligible_rows']),(109382,38305,0))
        self.assertEqual((fi['coverage_metrics'][0]['processed'],fi['coverage_metrics'][0]['denominator']),(11,32))
        uk=self.by['gb_fca_tr1']; u=next(r for r in uk['batch_receipts'] if r['artifact_id']==17898176544)
        self.assertEqual((u['previous_attempted_ids_excluded'],u['source_position_rows'],u['independent_source_fields_checked'],u['canonical_eligible']),(172,6,66,0))
        self.assertEqual(len(set(u['record_ids'])),6)
        fr=self.by['fr_dila_oam']; f=next(r for r in fr['batch_receipts'] if r.get('supersedes_interpretation_artifact_id')==17896894414)['superseded_interpretation']
        self.assertEqual((f['prior_chain_count'],f['staged_documents'],f['nonadditive_threshold_rows'],f['quarantine_entries'],f['canonical_eligible']),(357,11,5,6,0))
        self.assertEqual(f['new_anchor'],'642572_20260817')
        trust=self.by['gb_fca_nsm_investment_trust_annual_portfolio']; s=next(r for r in trust['batch_receipts'] if r['artifact_id']==17897273301)
        self.assertEqual((s['position_observations'],s['source_get_count'],s['quarantine_entries'],s['canonical_eligible']),(16,1,16,0))
        self.assertEqual(trust['pending_r45_candidate']['source_requests'],0)
        tw=self.by['tw_blf_ranked_domestic_equity']; q=tw['coverage_classification_r46']
        self.assertEqual((q['verified_target_rank_rows'],q['verified_prior_actual_rank_rows'],q['unresolved_actual_date_rows'],q['all_held_rank_rows']),(240,620,10,870))
        a=next(r for r in tw['batch_receipts'] if r['artifact_id']==17897967356)
        self.assertEqual((a['source_requests'],a['position_observations'],a['canonical_eligible']),(2,30,0))

    def test_r47_fi_shape_failure_and_tw_exact_vintages(self):
        fi=self.by['se_fi_ucits']; f=fi['failure_receipts'][0]
        self.assertEqual((f['first_archive_http'],f['archive_get_count'],f['verified_positions'],f['local_regression_tests_passed'],f['recovery_source_requests']),(200,1,0,7,0))
        self.assertIsNone(f['artifact_id']); self.assertFalse(f['canonical_merge_performed'])
        self.assertEqual((fi['coverage_metrics'][0]['processed'],fi['coverage_metrics'][0]['denominator']),(11,32))
        tw=self.by['tw_blf_ranked_domestic_equity']; q=tw['coverage_classification_r47']; v=next(v for v in tw['vintages'] if v['portfolio_as_of_date']=='2022-12-31')
        self.assertEqual((q['verified_target_rank_rows'],q['verified_prior_actual_rank_rows'],q['unresolved_actual_date_rows'],q['all_held_rank_rows']),(240,680,10,930))
        self.assertEqual((v['source_position_observations'],v['quarantine_entries'],len(v['source_document_records'])),(120,120,3))
        b=next(r for r in tw['batch_receipts'] if r['artifact_id']==17900322888)
        self.assertEqual((b['position_observations'],b['source_requests'],b['canonical_eligible']),(60,2,0))

    def test_r47_uk_tr1_disjoint(self):
        uk=self.by['gb_fca_tr1']; u=next(r for r in uk['batch_receipts'] if r['artifact_id']==17899974428)
        self.assertEqual((u['previous_attempted_ids_excluded'],u['source_position_rows'],u['quarantined_rows'],u['independent_source_fields_checked'],u['canonical_eligible']),(178,6,6,66,0))
        self.assertEqual(len(set(u['record_ids'])),6)

    def test_r47_trust_disclosed_actual_date(self):
        s=self.by['gb_fca_nsm_investment_trust_annual_portfolio']; r=next(r for r in s['batch_receipts'] if r['artifact_id']==17900746963)
        self.assertEqual((r['position_observations'],r['reported_value_gbp_thousands'],r['reported_total_assets_gbp_thousands'],r['source_get_count'],r['canonical_eligible']),(48,485893,494721,1,0))
        v=next(v for v in s['vintages'] if v['portfolio_as_of_date']=='2026-01-31')
        self.assertEqual((v['source_position_observations'],v['source_document_publication_date'],v['source_board_approval_date']),(48,'2026-04-24','2026-04-23'))
        self.assertIsNone(v['trade_date'])

    def test_r47_fr_restatement_and_disjoint_next(self):
        fr=self.by['fr_dila_oam']; a=next(r for r in fr['batch_receipts'] if r['artifact_id']==17900811303); b=next(r for r in fr['batch_receipts'] if r.get('supersedes_interpretation_artifact_id')==17900597136)['superseded_interpretation']
        self.assertEqual((a['nonadditive_threshold_rows'],a['quarantine_entries'],a['recovery_source_requests'],a['original_artifact_id']),(9,2,0,17896894414))
        self.assertEqual(len(a['recovered_record_ids']),4)
        self.assertTrue(a['raw_vintage_unchanged'])
        self.assertEqual((b['prior_chain_count'],b['staged_documents'],b['nonadditive_threshold_rows'],b['quarantine_entries'],b['canonical_eligible']),(368,11,4,7,0))
        self.assertEqual(b['new_anchor'],'642559_20260817')

    def test_r48_verified_fi_version_and_alias_recovery(self):
        fi=self.by['se_fi_ucits']; v=next(v for v in fi['vintages'] if v['portfolio_as_of_date']=='2025-06-30'); c=v['reviewed_archive_occurrence_census']
        self.assertEqual((v['source_position_observations'],v['quarantine_entries'],v['canonical_eligible_rows']),(111833,44696,0))
        self.assertEqual((c['archive_xml_member_occurrences'],c['distinct_xml_payloads'],c['distinct_reported_fund_numbers'],c['identical_xml_alias_row_occurrences_not_recounted']),(705,704,701,117))
        self.assertEqual(set(c['duplicate_fund_report_groups']),{'60423','60424','60638','60667'})
        self.assertEqual(v['recovery_source_requests'],0)
        tw=self.by['tw_blf_ranked_domestic_equity']; self.assertEqual(tw['coverage_classification_r48']['all_held_rank_rows'],960)

    def test_r51_exact_restatement_and_distinct_source_scopes(self):
        from hashlib import sha256
        fr=self.by['fr_dila_oam']; old=next(b for b in fr['batch_receipts'] if b['artifact_id']==17911330251)
        self.assertEqual((old['nonadditive_threshold_rows'],old['quarantine_entries'],old['wholly_quarantined_documents']),(8,5,3))
        self.assertEqual(old['record_ids'],old['superseded_interpretation']['record_ids'])
        self.assertEqual(old['recovery_source_requests'],0)
        self.assertEqual(old['changed_documents']['639064_20260724']['new_counts']['positions'],0)
        fresh=next(b for b in fr['batch_receipts'] if b.get('supersedes_interpretation_artifact_id')==17910378658)
        ids=sorted(i for b in fr['batch_receipts'][:fr['batch_receipts'].index(fresh)+1] for i in b['record_ids'])
        self.assertEqual(len(ids),423)
        self.assertEqual(len(set(ids)),423)
        self.assertEqual(sha256(('\n'.join(ids)+'\n').encode()).hexdigest(),'2de571359ffc25a2387fc1dc2235aea9c259a8c1695909ffb222847ded63335d')
        tr=self.by['gb_fca_nsm_investment_trust_annual_portfolio']; v=next(v for v in tr['vintages'] if v['portfolio_as_of_date']=='2026-04-30')
        self.assertEqual((v['source_position_observations'],v['distinct_source_scope_count']),(203,3))
        self.assertEqual({b['source_position_observations'] for b in v['source_scope_vintages']},{70,36,97})
        fi=self.by['se_fi_ucits']; v=next(v for v in fi['vintages'] if v['portfolio_as_of_date']=='2024-09-30')
        self.assertEqual((v['source_position_observations'],v['quarantine_entries'],v['canonical_eligible_rows']),(111408,42577,0))
        tw=self.by['tw_blf_ranked_domestic_equity']; v=next(v for v in tw['vintages'] if v['portfolio_as_of_date']=='2022-06-30')
        self.assertEqual(len(v['source_document_records']),3)
        self.assertEqual(v['source_position_observations'],120)

    def test_r53_canada_metadata_only_rights_exclusion(self):
        s=self.by['ca_smu_annual_endowment_restricted_funds']
        self.assertEqual(s['stage_state'],'excluded_pending_rights')
        self.assertEqual((s['coverage_metrics'][0]['denominator'],s['coverage_metrics'][0]['processed']),(2,0))
        self.assertEqual(s['coverage_metrics'][0]['unit'],'public_report_links')
        self.assertFalse(s['vintages'])
        self.assertIsNone(s['marketwide_ownership_denominator'])

    def test_r53_fi_exact_empty_fund_and_fr_anchor(self):
        from hashlib import sha256
        fi=self.by['se_fi_ucits']; v=next(v for v in fi['vintages'] if v['portfolio_as_of_date']=='2024-03-31')
        self.assertEqual((v['source_position_observations'],v['quarantine_entries'],v['canonical_eligible_rows']),(112489,40419,0))
        self.assertEqual(len(v['reviewed_empty_funds']),3)
        self.assertEqual(next(f for f in v['reviewed_empty_funds'] if f['fund_number']=='60962')['nav_residual_sek'],1)
        fr=self.by['fr_dila_oam']; last=next(b for b in fr['batch_receipts'] if b.get('new_anchor')=='638986_20260724')
        ids=sorted(i for b in fr['batch_receipts'][:fr['batch_receipts'].index(last)+1] for i in b['record_ids'])
        self.assertEqual(len(ids),434)
        self.assertEqual(len(set(ids)),434)
        self.assertEqual(sha256(('\n'.join(ids)+'\n').encode()).hexdigest(),'53bcef264e2ec8ef22d9b19a5273efc9795beede98279e0f2db38d3631c97f14')

    def test_r54_release_first_no_double_count(self):
        from hashlib import sha256
        fr=self.by['fr_dila_oam']; a,b=fr['batch_receipts'][-2:]
        self.assertEqual(a['supersedes_interpretation_artifact_id'],17913780512)
        self.assertEqual(a['record_ids'],a['superseded_interpretation']['record_ids'])
        ids=sorted(i for x in fr['batch_receipts'] for i in x['record_ids'])
        self.assertEqual(len(ids),445)
        self.assertEqual(len(set(ids)),445)
        self.assertEqual(sha256(('\n'.join(ids)+'\n').encode()).hexdigest(),b['next_guard_sha256'])
        self.assertEqual((a['nonadditive_threshold_rows'],b['nonadditive_threshold_rows']),(9,3))
        self.assertEqual(self.doc['release_first_r54']['canonical_eligible'],0)
        self.assertEqual(self.doc['release_first_r54']['source_gets'],0)

if __name__=='__main__': unittest.main()
