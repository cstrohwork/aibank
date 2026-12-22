from datetime import date
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from select_ownership_archive_batch import ARCHIVE_ROOT, select_batch


class OwnershipArchiveBatchTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Archive Test")
        self.git("config", "user.email", "archive@example.invalid")
        self.baseline = self.commit("starting intake")
        self.period = date(2026, 9, 30)
        self.cutoff = date(2026, 12, 22)

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "--allow-empty", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def write(self, accession, form="13F-HR", *, period="2026-09-30", filed="2026-12-22", rows=1):
        family = "13f" if form.startswith("13F") else "funds"
        path = self.repo / ARCHIVE_ROOT / family / f"{accession}.json.gz"
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(dict(accession=accession, form=form, report_date=period, filing_date=filed,
                              holdings=[{}] * rows)).encode()
        path.write_bytes(gzip.compress(raw))
        return path, sha256(raw).hexdigest()

    def select(self, head, max_filings=4):
        return select_batch(self.repo, self.baseline, head, self.period, self.cutoff, max_filings)

    def test_selects_pinned_period_and_preserves_fund_amendment(self):
        _, pin = self.write("0000000010-26-000001", "NPORT-P/A", rows=2)
        self.write("0000000011-26-000001", period="2026-10-31")
        future_path, _ = self.write("0000000012-26-000001", filed="2026-12-23")
        head = self.commit("mixed intake")
        future_path.unlink()  # Uncommitted working-tree drift has no effect.
        result = self.select(head)
        self.assertEqual(result, self.select(head))
        self.assertEqual(result["excluded"], {"other_period": 1})
        self.assertEqual([r["accession"] for r in result["deferred_after_cutoff"]], ["0000000012-26-000001"])
        self.assertIsNone(result["next_baseline_commit"])
        row, = result["selected"]
        self.assertEqual((row["form"], row["source_rows"], row["normalized_sha256"]), ("NPORT-P/A", 2, pin))

    def test_rejects_oversized_batch(self):
        self.write("0000000010-26-000001")
        self.write("0000000011-26-000001")
        with self.assertRaisesRegex(ValueError, "exceeds filing budget"):
            self.select(self.commit("two filings"), max_filings=1)

    def test_rejects_changes_to_previously_pinned_current_period(self):
        path, _ = self.write("0000000010-26-000001")
        self.baseline = self.commit("archived filing")
        self.write("0000000010-26-000001", period="2026-10-31")
        with self.assertRaisesRegex(ValueError, "changed or removed"):
            self.select(self.commit("rewrote report period"))
        path.unlink()
        with self.assertRaisesRegex(ValueError, "changed or removed"):
            self.select(self.commit("removed archive"))

    def test_no_changes_and_reversed_commit_range(self):
        head = self.commit("no archive changes")
        self.assertEqual(self.select(head)["selected"], [])
        self.assertEqual(self.select(head)["next_baseline_commit"], head)
        with self.assertRaises(subprocess.CalledProcessError):
            select_batch(self.repo, head, self.baseline, self.period, self.cutoff, 1)


if __name__ == "__main__":
    unittest.main()
