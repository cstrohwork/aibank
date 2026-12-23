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
                         {'2025-12-31':112193,'2026-03-31':116720,'2026-09-30':122224})
        self.assertEqual(fi['coverage_metrics'][1]['denominator'],4)
        self.assertEqual(fi['coverage_metrics'][1]['processed'],len(fi['vintages']))
        self.assertEqual(self.by['gb_eapf_quarterly']['coverage_metrics'][0]['processed'],2)

    def test_priority_markets_and_registrar_gate(self):
        actual={s['jurisdiction'] for s in self.entries}
        self.assertTrue(set(self.doc['priority_markets'])-{'EU'} <= actual)
        self.assertTrue(set(self.doc['eu_reviewed_members']) <= actual)
        self.assertTrue(self.doc['unknown_other_eu_member_coverage'])
        registrar=self.by['gb_registrar_monthly']
        self.assertIsNone(registrar['coverage_metrics'][0]['denominator'])
        self.assertEqual(registrar['stage_state'],'excluded_pending_permission')
        for country in ('CA','AU','HK','SG'):
            self.assertTrue(all(s['stage_state']!='bounded_source_stage' for s in self.entries if s['jurisdiction']==country))
        self.assertEqual(self.doc['freeze_deadline'],'2027-01-05')
        self.assertEqual(self.doc['integration_target'],'2027-01-29')
        self.assertEqual(self.doc['owner_deadline'],'2027-01-31')

if __name__=='__main__': unittest.main()
