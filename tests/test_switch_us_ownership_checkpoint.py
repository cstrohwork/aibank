from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from switch_ownership_checkpoint import switch_checkpoint


class SQLiteOwnershipSwitchTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def fixture(self, name, domain, tag):
        path = self.root / (name + ".sqlite")
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE generation(domain TEXT, tag TEXT)")
            db.execute("INSERT INTO generation VALUES (?,?)", (domain, tag))
            db.commit()
        return path, self.digest(path)

    @staticmethod
    def digest(path):
        return sha256(path.read_bytes()).hexdigest()

    def test_switch_rollback_and_noop_are_independent_by_domain(self):
        for domain in ("firm", "fund"):
            with self.subTest(domain=domain):
                prior, old_pin = self.fixture(domain + "-prior", domain, "prior")
                next_, new_pin = self.fixture(domain + "-next", domain, "next")
                active = self.root / (domain + "-active")
                active.symlink_to(prior)
                self.assertTrue(switch_checkpoint(active, next_, old_pin, new_pin,
                                                  sqlite_domain=domain)["changed"])
                self.assertEqual(active.resolve(), next_)
                self.assertFalse(switch_checkpoint(active, next_, new_pin, new_pin,
                                                   sqlite_domain=domain)["changed"])
                restored = switch_checkpoint(active, prior, new_pin, old_pin, sqlite_domain=domain)
                self.assertTrue(restored["changed"])
                self.assertEqual(active.resolve(), prior)
                self.assertEqual((self.digest(prior), self.digest(next_)), (old_pin, new_pin))

    def test_wrong_lane_or_mutable_payload_never_repoints(self):
        prior, old_pin = self.fixture("live", "firm", "prior")
        foreign, foreign_pin = self.fixture("foreign", "fund", "next")
        next_, new_pin = self.fixture("same", "firm", "next")
        active = self.root / "active"
        active.symlink_to(prior)
        with self.assertRaisesRegex(ValueError, "different or ambiguous"):
            switch_checkpoint(active, foreign, old_pin, foreign_pin, sqlite_domain="firm")
        self.assertEqual(active.resolve(), prior)
        with self.assertRaisesRegex(ValueError, "reviewed digest"):
            switch_checkpoint(active, next_, old_pin, foreign_pin, sqlite_domain="firm")
        self.assertEqual(active.resolve(), prior)
        wal = next_.with_name(next_.name + "-wal")
        wal.write_bytes(b"unfinished")
        with self.assertRaisesRegex(ValueError, "transaction sidecar"):
            switch_checkpoint(active, next_, old_pin, new_pin, sqlite_domain="firm")
        self.assertEqual(active.resolve(), prior)
        wal.unlink()
        with closing(sqlite3.connect(next_)) as db:
            db.execute("INSERT INTO generation VALUES ('firm','second')")
            db.commit()
        with self.assertRaisesRegex(ValueError, "different or ambiguous"):
            switch_checkpoint(active, next_, old_pin, self.digest(next_), sqlite_domain="firm")
        self.assertEqual(active.resolve(), prior)

    def test_concurrent_stale_predecessor_guard(self):
        prior, old_pin = self.fixture("old", "fund", "prior")
        next_, new_pin = self.fixture("new", "fund", "next")
        active = self.root / "active"
        active.symlink_to(prior)
        with ThreadPoolExecutor(2) as pool:
            operations = [pool.submit(switch_checkpoint, active, next_, old_pin,
                                      new_pin, sqlite_domain="fund") for _ in range(2)]
        results = [f for f in operations if f.exception() is None]
        errors = [f.exception() for f in operations if f.exception() is not None]
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].result()["changed"])
        self.assertEqual(len(errors), 1)
        self.assertRegex(str(errors[0]), "active ownership checkpoint differs")
        self.assertEqual(active.resolve(), next_)

    def test_snapshot_path_change_during_switch_restores_the_prior_pointer(self):
        for domain, other in (("firm", "fund"), ("fund", "firm")):
            with self.subTest(domain=domain):
                prior, old_pin = self.fixture(domain + "-old", domain, "prior")
                candidate, new_pin = self.fixture(domain + "-new", domain, "next")
                replacement, _ = self.fixture(domain + "-other", other, "other")
                active = self.root / (domain + "-active")
                active.symlink_to(prior)
                replace = Path.replace

                def swap_candidate(source, dest):
                    if replacement.exists():
                        replace(replacement, candidate)
                    return replace(source, dest)

                with patch.object(Path, "replace", swap_candidate):
                    with self.assertRaisesRegex(ValueError, "checkpoint changed"):
                        switch_checkpoint(active, candidate, old_pin, new_pin, sqlite_domain=domain)
                self.assertEqual(active.resolve(), prior)
                self.assertEqual(self.digest(active), old_pin)

    def test_directory_sync_failure_restores_or_reports_uncertain_recovery(self):
        for domain in ("firm", "fund"):
            for persistent in (False, True):
                with self.subTest(domain=domain, persistent=persistent):
                    suffix = f"{domain}-{persistent}"
                    prior, old_pin = self.fixture("old-" + suffix, domain, "prior")
                    candidate, new_pin = self.fixture("new-" + suffix, domain, "next")
                    active = self.root / ("active-" + suffix)
                    active.symlink_to(prior)
                    sync = os.fsync
                    failures = iter((True, persistent))

                    def fail_on_sync(fd):
                        if next(failures):
                            raise OSError("directory sync fault")
                        sync(fd)

                    with patch.object(os, "fsync", side_effect=fail_on_sync) as sync_mock:
                        message = "recovery uncertain" if persistent else "directory sync fault"
                        with self.assertRaisesRegex(OSError, message):
                            switch_checkpoint(active, candidate, old_pin, new_pin, sqlite_domain=domain)
                        self.assertEqual(sync_mock.call_count, 2)
                    self.assertEqual(active.resolve(), prior)
                    self.assertEqual(self.digest(active), old_pin)

    def test_group_writable_release_directory_is_rejected(self):
        prior, old_pin = self.fixture("before", "firm", "prior")
        candidate, new_pin = self.fixture("candidate", "firm", "next")
        active = self.root / "active"
        active.symlink_to(prior)
        self.root.chmod(0o770)
        with self.assertRaisesRegex(ValueError, "exclusive release-writer access"):
            switch_checkpoint(active, candidate, old_pin, new_pin, sqlite_domain="firm")
        self.assertEqual(active.resolve(), prior)

    def test_group_writable_or_aliased_payload_is_rejected(self):
        for domain in ("firm", "fund"):
            with self.subTest(domain=domain):
                prior, old_pin = self.fixture("prior-" + domain, domain, "prior")
                candidate, new_pin = self.fixture("candidate-" + domain, domain, "next")
                active = self.root / ("active-" + domain)
                active.symlink_to(prior)
                for checkpoint in (prior, candidate):
                    original_mode = checkpoint.stat().st_mode & 0o777
                    checkpoint.chmod(0o666)
                    with self.assertRaisesRegex(ValueError, "exclusive release-writer access"):
                        switch_checkpoint(active, candidate, old_pin, new_pin, sqlite_domain=domain)
                    checkpoint.chmod(original_mode)
                    alias = self.root / "alias"
                    alias.hardlink_to(checkpoint)
                    with self.assertRaisesRegex(ValueError, "hard-link aliases"):
                        switch_checkpoint(active, candidate, old_pin, new_pin, sqlite_domain=domain)
                    alias.unlink()
                    self.assertEqual(active.resolve(), prior)
                    self.assertEqual(self.digest(active), old_pin)
