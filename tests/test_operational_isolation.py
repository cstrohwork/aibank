"""Prevent regression to data-triggered deploys and unbounded SEC refresh work."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github/workflows"


class OperationalIsolationTests(unittest.TestCase):
    def content(self, name):
        return (WORKFLOWS / name).read_text(encoding="utf-8")

    def test_reachability_does_not_require_full_repository_checkout(self):
        text = self.content("site-availability.yml")
        self.assertIn("3,18,33,48 * * * *", text)
        self.assertIn("private_access_gate", text)
        self.assertIn("anonymous_challenge", text)
        self.assertNotIn("actions/checkout@", text)
        self.assertIn("actions/upload-artifact@", text)

    def test_refresh_persists_sources_and_defers_heavy_derived_work(self):
        text = self.content("refresh-sec.yml")
        self.assertIn("Persist acquired filing snapshots before historical calculations", text)
        self.assertIn("Verify acquisition manifests before releasing worker slot", text)
        self.assertIn("SEC ingestion automatic recovery", self.content("sec-worker-recovery.yml"))
        self.assertNotIn("run: python scripts/rebuild_history.py", text)
        self.assertNotIn("run: python scripts/build_investor_profiles.py", text)
        self.assertNotIn("run: python scripts/build_fund_firms.py", text)
        self.assertIn("Resume ingestion after refresh success or failure", text)

    def test_public_release_does_not_launch_on_raw_sec_archives(self):
        text = self.content("publish-public-site.yml")
        push = text.split("  push:", 1)[1].split("\npermissions:", 1)[0]
        self.assertNotIn("'CapitalSignal/**'", push)
        self.assertNotIn("'CapitalSignal/data/history/**'", push)
        self.assertIn("'CapitalSignal/workerdashboard/index.html'", push)
        self.assertIn("scripts/validate_public_site.py", text)
        self.assertIn("rsync -a --delete", text)

    def test_visual_backup_avoids_full_history_and_source_data_churn(self):
        text = self.content("capture-site-visual-backups.yml")
        self.assertIn("fetch-depth: 1", text)
        self.assertNotIn("'CapitalSignal/**'", text)
        self.assertIn("snapshots/$day", text)

    def test_independent_analytics_follow_completed_acquisition(self):
        for name in ("intelligence-pipeline.yml", "investor-profile-queue.yml"):
            text = self.content(name)
            self.assertIn("Refresh SEC EDGAR public-data cache", text)
            self.assertIn("Backfill SEC filing history", text)
            self.assertIn("workflow_run:", text)


if __name__ == "__main__":
    unittest.main()
