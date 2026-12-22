from pathlib import Path
from shlex import quote
import subprocess
from tempfile import TemporaryDirectory
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/advance_ownership_market_pointer.sh"
POINTER = Path("CapitalSignal/data/ownership_market/manifest.json")


class AdvanceOwnershipPointerTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.remote = self.root / "remote.git"
        self.operator = self.root / "operator"
        self.worker = self.root / "worker"
        self.manifest = self.root / "verified-manifest.json"
        self.git(self.root, "init", "-q", "--bare", "--initial-branch=main", str(self.remote))
        self.git(self.root, "clone", "-q", str(self.remote), str(self.operator))
        self.configure(self.operator)
        self.write(self.operator / POINTER, '{"tag":"existing"}\n')
        self.commit(self.operator, "initial release")
        self.git(self.operator, "push", "-q", "origin", "main")
        self.git(self.root, "clone", "-q", str(self.remote), str(self.worker))
        self.configure(self.worker)
        self.expected = self.git(self.worker, "rev-parse", f"HEAD:{POINTER.as_posix()}")
        self.write(self.manifest, '{"tag":"candidate"}\n')

    @staticmethod
    def git(repo, *args):
        return subprocess.run(["git", "-C", str(repo), *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    @staticmethod
    def write(path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def configure(self, repo):
        self.git(repo, "config", "user.name", "Ownership Release Test")
        self.git(repo, "config", "user.email", "release@example.invalid")

    def commit(self, repo, message):
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-qm", message)

    def remote_commit(self):
        return self.git(self.remote, "rev-parse", "main")

    def remote_pointer(self):
        return self.git(self.remote, "show", f"main:{POINTER.as_posix()}")

    def advance(self):
        return subprocess.run(["bash", str(SCRIPT), str(self.manifest), self.expected],
                              cwd=self.worker, capture_output=True, text=True)

    def test_unrelated_main_changes_survive_pointer_activation(self):
        self.write(self.operator / "ingestion-checkpoint", "new filings")
        self.commit(self.operator, "independent intake advanced")
        self.git(self.operator, "push", "-q", "origin", "main")
        result = self.advance()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.remote_pointer(), '{"tag":"candidate"}')
        self.assertEqual(self.git(self.remote, "show", "main:ingestion-checkpoint"), "new filings")
        self.assertEqual(self.git(self.remote, "diff-tree", "--no-commit-id", "--name-only", "-r", "main"),
                         POINTER.as_posix())

    def test_a_rollback_committed_during_build_cannot_be_overwritten(self):
        self.write(self.operator / POINTER, '{"tag":"operator-rollback"}\n')
        self.commit(self.operator, "operator rolled back")
        self.git(self.operator, "push", "-q", "origin", "main")
        previous = self.remote_commit()
        result = self.advance()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("pointer changed", result.stderr)
        self.assertEqual(self.remote_commit(), previous)
        self.assertEqual(self.remote_pointer(), '{"tag":"operator-rollback"}')

    def test_retry_of_already_active_bytes_adds_no_commit(self):
        self.assertEqual(self.advance().returncode, 0)
        previous = self.remote_commit()
        self.assertEqual(self.advance().returncode, 0)
        self.assertEqual(self.remote_commit(), previous)

    def test_push_race_rechecks_the_pinned_pointer_before_retry(self):
        self.write(self.operator / POINTER, '{"tag":"rollback-during-push"}\n')
        self.commit(self.operator, "operator rolled back")
        hook = self.worker / ".git/hooks/pre-push"
        self.write(hook, f'#!/bin/sh\ngit -C {quote(str(self.operator))} push -q origin main\n')
        hook.chmod(0o755)
        result = self.advance()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("pointer changed", result.stderr)
        self.assertEqual(self.remote_pointer(), '{"tag":"rollback-during-push"}')
        self.assertEqual(self.remote_commit(), self.git(self.operator, "rev-parse", "HEAD"))

    def test_refuses_to_reset_a_dirty_checkout(self):
        self.write(self.worker / POINTER, '{"tag":"local edit"}\n')
        result = self.advance()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("clean release checkout", result.stderr)
        self.assertEqual((self.worker / POINTER).read_text(), '{"tag":"local edit"}\n')
        self.assertEqual(self.remote_pointer(), '{"tag":"existing"}')


if __name__ == "__main__":
    unittest.main()
