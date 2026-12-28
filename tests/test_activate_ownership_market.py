from hashlib import sha256
from pathlib import Path
import shutil
from subprocess import run
from tempfile import TemporaryDirectory
import unittest

ACTIVATE = Path(__file__).resolve().parents[1] / "scripts/activate_ownership_market.sh"
DESTINATION = Path("CapitalSignal/data/ownership_market/manifest.json")
PRIOR = b'{"tag":"prior","rows":117}\n'
CANDIDATE = b'{"tag":"candidate","rows":120}\n'
COMPETING = b'{"tag":"competing","rows":128}\n'


def digest(data):
    return sha256(data).hexdigest()


@unittest.skipUnless(shutil.which("git") and shutil.which("bash") and shutil.which("sha256sum"),
                     "requires the market publisher command-line tools")
class OwnershipActivationTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        remote = self.root / "remote"
        self.writer = self.root / "writer"
        self.current = self.root / "current"
        self.git(self.root, "init", "--bare", "--initial-branch=main", str(remote))
        self.git(self.root, "clone", str(remote), str(self.current))
        self.configure(self.current)
        self.push_current(PRIOR)
        self.git(self.root, "clone", str(remote), str(self.writer))
        self.configure(self.writer)
        self.manifest = self.root / "verified-candidate.json"
        self.manifest.write_bytes(CANDIDATE)

    def git(self, cwd, *args):
        result = run(["git", *args], cwd=cwd, capture_output=True, check=True)
        return result.stdout

    def configure(self, cwd):
        self.git(cwd, "config", "user.email", "ownership-test@example.test")
        self.git(cwd, "config", "user.name", "Ownership test")

    def push_current(self, pointer=None):
        if pointer is None:
            path = self.current / "unrelated.txt"
            path.write_text("An unrelated main commit.\n")
        else:
            path = self.current / DESTINATION
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(pointer)
        self.git(self.current, "add", str(path))
        self.git(self.current, "commit", "-m", "Update main fixture")
        self.git(self.current, "push", "origin", "HEAD:main")

    def read_remote(self):
        self.git(self.current, "fetch", "origin", "main")
        return self.git(self.current, "show", f"FETCH_HEAD:{DESTINATION}")

    def activate(self, candidate=CANDIDATE, predecessor=PRIOR):
        return run(["bash", str(ACTIVATE), str(self.manifest), digest(candidate), digest(predecessor)],
                   cwd=self.writer, capture_output=True, text=True, timeout=15)

    def test_activates_and_rolls_back_exact_bytes_without_losing_unrelated_main_work(self):
        self.push_current()
        first = self.activate()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn("Verified exact ownership release pointer", first.stdout)
        self.assertEqual(self.read_remote(), CANDIDATE)
        self.assertEqual(self.git(self.current, "show", "FETCH_HEAD:unrelated.txt"),
                         b"An unrelated main commit.\n")
        active = self.git(self.current, "rev-parse", "FETCH_HEAD")
        replay = self.activate()
        self.assertEqual(replay.returncode, 0, replay.stderr)
        self.assertIn("already active", replay.stdout)
        self.read_remote()
        self.assertEqual(self.git(self.current, "rev-parse", "FETCH_HEAD"), active)
        self.manifest.write_bytes(PRIOR)
        rollback = self.activate(candidate=PRIOR, predecessor=CANDIDATE)
        self.assertEqual(rollback.returncode, 0, rollback.stderr)
        self.assertEqual(self.read_remote(), PRIOR)

    def test_retained_cutover_sparse_checkout_activates_and_restores_exact_pointer(self):
        self.git(self.writer, "sparse-checkout", "set", "--no-cone",
                 "/scripts/", f"/{DESTINATION}")
        self.assertEqual(self.git(self.writer, "ls-files", "-v", "--", str(DESTINATION)),
                         f"H {DESTINATION}\n".encode())
        self.push_current()
        activated = self.activate()
        self.assertEqual(activated.returncode, 0, activated.stderr)
        self.assertEqual(self.read_remote(), CANDIDATE)
        self.manifest.write_bytes(PRIOR)
        restored = self.activate(candidate=PRIOR, predecessor=CANDIDATE)
        self.assertEqual(restored.returncode, 0, restored.stderr)
        self.assertEqual(self.read_remote(), PRIOR)
        self.assertEqual(self.git(self.current, "show", "FETCH_HEAD:unrelated.txt"),
                         b"An unrelated main commit.\n")

    def test_refuses_stale_predecessor_without_overwriting_new_pointer(self):
        self.push_current(COMPETING)
        result = self.activate()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("predecessor changed", result.stderr)
        self.assertEqual(self.read_remote(), COMPETING)

    def test_refuses_changed_candidate_from_original_build_pin(self):
        self.manifest.write_bytes(COMPETING)
        result = self.activate()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not match the verified build", result.stderr)
        self.assertEqual(self.read_remote(), PRIOR)


if __name__ == "__main__":
    unittest.main()
