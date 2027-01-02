"""Current investor intake must complete before June-quarter and older backfill."""
import datetime as dt
import pathlib
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
from sec_history import investor_intake_window, select_download_queue


class InvestorQuarterPriorityTests(unittest.TestCase):
    def setUp(self):
        # Intake windows are filing dates; pin the quarter so this test remains
        # deterministic across CI dates and does not imply portfolio coverage.
        clock = patch('sec_history.dt.datetime', wraps=dt.datetime)
        self.addCleanup(clock.stop)
        clock.start().now.return_value = dt.datetime(2026, 12, 22, 23, tzinfo=dt.timezone.utc)

    def rows(self):
        return [
            dict(accession='current', form='13F-HR', filing_date='2026-11-12'),
            dict(accession='notice', form='13F-NT', filing_date='2026-11-11'),
            dict(accession='other', form='8-K', filing_date='2026-11-12'),
            dict(accession='june', form='13F-HR', filing_date='2026-08-14'),
            dict(accession='old', form='13F-HR', filing_date='2026-05-14')]

    def test_current_investor_capture_precedes_june_and_older(self):
        rows = self.rows()
        queue, plan = select_download_queue(rows, {}, rows, 10)
        self.assertEqual([row['accession'] for row in queue], ['current', 'notice', 'other'])
        self.assertEqual(plan['active_target_report_date'], '2026-09-30')

    def test_june_automatically_follows_completed_current_capture(self):
        rows = self.rows()
        state = {key: {'status': 'archived'} for key in ('current', 'notice')}
        available = [row for row in rows if row['accession'] not in state]
        queue, plan = select_download_queue(rows, state, available, 10)
        self.assertEqual([row['accession'] for row in queue], ['june', 'other'])
        self.assertEqual(plan['active_target_report_date'], '2026-06-30')

    def test_current_failed_or_deferred_source_holds_june_backfill(self):
        rows = self.rows()
        for status in ('failed', 'deferred'):
            with self.subTest(status=status):
                state = {'current': {'status': status}, 'notice': {'status': 'archived'}}
                available = [row for row in rows if row['accession'] not in state]
                queue, plan = select_download_queue(rows, state, available, 10)
                self.assertNotIn('june', [row['accession'] for row in queue])
                self.assertEqual(plan['active_target_report_date'], '2026-09-30')

    def test_new_current_filing_interrupts_june_backfill(self):
        rows = self.rows()
        state = {key: {'status': 'archived'} for key in ('current', 'notice')}
        new = dict(accession='live', form='NPORT-P', filing_date='2026-11-13')
        rows.insert(0, new)
        queue, plan = select_download_queue(rows, state, [new, rows[-2], rows[-1]], 10)
        self.assertEqual([row['accession'] for row in queue], ['live'])
        self.assertEqual(plan['active_target_report_date'], '2026-09-30')

    def test_older_investor_capture_follows_completed_june(self):
        rows = self.rows()
        state = {key: {'status': 'archived'} for key in ('current', 'notice', 'june')}
        queue, plan = select_download_queue(rows, state, [rows[2], rows[4]], 10)
        self.assertEqual([row['accession'] for row in queue], ['old', 'other'])
        self.assertEqual(plan['active_target_report_date'], '2026-03-31')

    def test_intake_window_boundaries(self):
        for day, period in [('2026-09-30', '2026-09-30'), ('2026-09-29', '2026-06-30'),
                            ('2026-07-01', '2026-06-30'), ('2026-06-30', '2026-03-31')]:
            self.assertEqual(investor_intake_window({'filing_date': day}), period)

    def test_owner_backfill_order_after_completed_june(self):
        rows = self.rows() + [
            dict(accession='sep25', form='13F-HR', filing_date='2025-11-14'),
            dict(accession='dec25', form='13F-HR', filing_date='2026-02-13')]
        state = {key: {'status': 'archived'} for key in ('current', 'notice', 'june')}
        for accession, period in [('old', '2026-03-31'), ('dec25', '2025-12-31'), ('sep25', '2025-09-30')]:
            available = [row for row in rows if row['accession'] not in state]
            queue, plan = select_download_queue(rows, state, available, 10)
            self.assertEqual(plan['priority_order'], ['2026-09-30', '2026-06-30', '2026-03-31', '2025-12-31', '2025-09-30', 'historical'])
            self.assertEqual(plan['active_target_report_date'], period)
            self.assertEqual(queue[0]['accession'], accession)
            state[accession] = {'status': 'archived'}

    def test_year_end_voting_gaps_precede_discretionary_history(self):
        rows = self.rows() + [
            dict(accession='current-target', form='13F-HR', filing_date='2026-09-30'),
            dict(accession='vote', form='N-PX', filing_date='2026-06-01'),
            dict(accession='vote-amend', form='N-PX/A', filing_date='2026-06-02'),
            dict(accession='prior-year-vote', form='N-PX', filing_date='2025-12-31')]
        state = {key: {'status': 'archived'} for key in ('current', 'notice', 'june')}
        available = [row for row in rows if row['accession'] not in state]
        queue, plan = select_download_queue(rows, state, available, 3)
        self.assertEqual([row['accession'] for row in queue],
                         ['current-target', 'vote', 'vote-amend'])
        self.assertEqual(plan['calendar_2026_npx_priority_queued'], 2)
        # After the current target completes, the Q2 voting entries are also
        # part of the ordinary active investor window; never queue them twice.
        state['current-target'] = {'status': 'archived'}
        available = [row for row in rows if row['accession'] not in state]
        queue, plan = select_download_queue(rows, state, available, 10)
        self.assertEqual([row['accession'] for row in queue],
                         ['vote', 'vote-amend', 'old', 'other'])
        self.assertEqual(plan['calendar_2026_npx_priority_queued'], 2)
        self.assertEqual(len(queue), len({row['accession'] for row in queue}))
        state['vote'] = {'status': 'archived'}
        state['vote-amend'] = {'status': 'deferred'}
        available = [row for row in rows if row['accession'] not in state]
        queue, plan = select_download_queue(rows, state, available, 10)
        self.assertEqual(plan['calendar_2026_npx_priority_queued'], 0)
        self.assertNotIn('vote-amend', [row['accession'] for row in queue])

    def test_voting_priority_never_bypasses_incomplete_current_investor(self):
        rows = self.rows() + [
            dict(accession='vote', form='N-PX', filing_date='2026-06-01')]
        for status in ('failed', 'deferred'):
            with self.subTest(status=status):
                state = {'current': {'status': status}, 'notice': {'status': 'archived'}}
                available = [row for row in rows if row['accession'] not in state]
                queue, plan = select_download_queue(rows, state, available, 10)
                self.assertNotIn('vote', [row['accession'] for row in queue])
                self.assertEqual(plan['calendar_2026_npx_priority_queued'], 0)

    def test_voting_priority_does_not_duplicate_due_failure_retry(self):
        rows = self.rows() + [
            dict(accession='vote-retry', form='N-PX/A', filing_date='2026-06-01'),
            dict(accession='vote-fresh', form='N-PX', filing_date='2026-06-02')]
        state = {key: {'status': 'archived'} for key in ('current', 'notice', 'june')}
        state['vote-retry'] = {'status': 'failed', 'error': 'transient'}
        available = [row for row in rows
                     if state.get(row['accession'], {}).get('status') != 'archived']
        queue, plan = select_download_queue(rows, state, available, 2)
        self.assertEqual([row['accession'] for row in queue], ['vote-retry', 'vote-fresh'])
        self.assertEqual(plan['failure_recovery_slots'], 1)
        self.assertEqual(plan['calendar_2026_npx_priority_queued'], 1)
