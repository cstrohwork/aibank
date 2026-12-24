from datetime import date
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from recover_ownership_acceptance import DATA, LEDGER, merge_receipts, read_prior_receipt, recover
from test_reconcile_ownership_archive_dates import fixture


class RecoverAcceptanceTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.checkout = self.root / "checkout"
        self.checkout.mkdir()
        self.git("init", "-q")
        self.shard = self.root / "fixture.tar"
        self.records, self.paths = {}, {}
        with tarfile.open(self.shard, "w") as archive:
            self.add_record(archive, 1, "13F-HR", "2025-12-31", normalized_date="2026-06-15")
            self.add_record(archive, 2, "NPORT-P/A", "2025-12-31")
            self.add_record(archive, 3, "NPORT-P", "2026-03-31")
            self.add_record(archive, 4, "13F-HR/A", "2025-12-31", accepted="2026-06-15T18:00:00-04:00")
            self.add_record(archive, 5, "NPORT-P", "2025-12-31", xml_day="2025-11-30")
            self.add_record(archive, 6, "13F-HR", "2025-12-31", pointer=False)
        pin = sha256(self.shard.read_bytes()).hexdigest()
        for record in self.records.values():
            record["release_asset_sha256"] = pin
        ledger = self.checkout / LEDGER
        ledger.write_bytes(gzip.compress(json.dumps(self.records).encode(), mtime=0))
        self.git("add", ".")
        self.git("-c", "user.name=Ownership QA", "-c", "user.email=qa@example.invalid", "commit", "-qm", "Fixture")
        self.revision = self.git("rev-parse", "HEAD").strip()
        self.period = date(2025, 12, 31)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.checkout), *args], text=True)

    def add_record(self, archive, number, form, period, *, normalized_date="2026-06-16", accepted=None,
                   xml_day=None, pointer=True):
        accession = f"0000000123-26-{number:06d}"
        record, _, compressed = fixture(accession, form, period.replace("-", ""), xml_day=xml_day)
        member = tarfile.TarInfo(record["raw_file"])
        member.size = len(compressed)
        archive.addfile(member, BytesIO(compressed))
        if pointer:
            lane = "13f" if form.startswith("13F") else "funds"
            relative = f"history/normalized/{lane}/{accession}.json.gz"
            path = self.checkout / (DATA + relative)
            path.parent.mkdir(parents=True, exist_ok=True)
            doc = {"accession": accession, "form": form, "report_date": period,
                   "filing_date": normalized_date, "accepted_at": accepted,
                   "source": record["source"], "holdings": [{"cusip": "49271V100"}]}
            path.write_bytes(gzip.compress(json.dumps(doc).encode(), mtime=0))
            record["normalized_files"] = [relative]
            self.paths[number] = path
        self.records[accession] = record

    def test_recovers_only_pinned_target_missing_acceptance_and_replays(self):
        out = recover(self.checkout, self.revision, self.period, [self.shard])
        self.assertEqual(out, recover(self.checkout, self.revision, self.period, [self.shard, self.shard]))
        self.assertEqual(len(out["recovered"]), 2)
        first = out["recovered"]["0000000123-26-000001"]
        self.assertEqual(first["normalized_filing_date"], "2026-06-15")
        self.assertEqual(first["public_filing_date"], "2026-06-16")
        self.assertEqual(first["accepted_at"], "2026-06-15T18:00:00-04:00")
        self.assertEqual(first["acceptance_date"], "2026-06-15")
        self.assertEqual(first["knowledge_date"], "2026-06-16")
        self.assertEqual(first["source_position_count"], 1)
        self.assertEqual(first["normalized_sha256"], sha256(gzip.decompress(self.paths[1].read_bytes())).hexdigest())
        hold = out["held"]["0000000123-26-000005"]
        self.assertEqual(hold["reasons"], ["unverified_or_different_portfolio_date"])
        stages = {(row["family"], row["stage"]): row["filings"] for row in out["stage_counts"]}
        for key in (("firm", "acceptance_already_present"), ("firm", "no_normalized_pointer"),
                    ("fund", "other_normalized_period"), ("firm", "official_date_differs_from_normalized")):
            self.assertEqual(stages[key], 1)

    def test_rejects_wrong_head_and_dirty_ledger(self):
        with self.assertRaisesRegex(ValueError, "HEAD differs"):
            recover(self.checkout, "a" * 40, self.period, [self.shard])
        ledger = self.checkout / LEDGER
        ledger.write_bytes(ledger.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "source blob differs"):
            recover(self.checkout, self.revision, self.period, [self.shard])

    def test_rejects_dirty_normalized_document_and_unknown_raw_shard(self):
        path = self.paths[1]
        path.write_bytes(path.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "source blob differs"):
            recover(self.checkout, self.revision, self.period, [self.shard])
        self.shard.write_bytes(self.shard.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "do not match the pinned ledger"):
            recover(self.checkout, self.revision, self.period, [self.shard])

    def test_bare_git_cache_reconstructs_the_identical_receipt_without_a_worktree(self):
        baseline = recover(self.checkout, self.revision, self.period, [self.shard])
        cache = self.root / "source.git"
        self.git("clone", "--bare", "--no-hardlinks", "-q", ".", str(cache))
        self.paths[1].unlink()
        (self.checkout / LEDGER).unlink()
        plan = recover(cache, self.revision, self.period, [self.shard], plan=True)
        self.assertEqual(plan["normalized_paths"], 5)
        self.assertEqual(len(plan["required_blobs"]), 5)
        self.assertEqual(plan["ledger_sha256"], baseline["ledger_sha256"])
        self.assertEqual(plan["raw_shard_sha256"], baseline["raw_shard_sha256"])
        self.assertEqual(recover(cache, self.revision, self.period, [self.shard], git_objects=True), baseline)

    def test_object_plan_reports_uncached_blobs_without_fetching(self):
        cache = self.root / "source.git"
        self.git("clone", "--bare", "--no-hardlinks", "-q", ".", str(cache))
        relative = self.paths[1].relative_to(self.checkout).as_posix()
        oid = self.git("rev-parse", f"HEAD:{relative}").strip()
        (cache / "objects" / oid[:2] / oid[2:]).unlink()
        plan = recover(cache, self.revision, self.period, [self.shard], plan=True)
        self.assertIn(oid, plan["required_blobs"])
        with self.assertRaisesRegex(ValueError, "pinned Git blob is unavailable locally"):
            recover(cache, self.revision, self.period, [self.shard], git_objects=True)

    def test_merges_disjoint_receipts_without_recounting_an_exact_replay(self):
        batch = recover(self.checkout, self.revision, self.period, [self.shard])
        prior = dict(batch, raw_shard_sha256=["a" * 64],
                     recovered={"0000000467-26-000001": {"accepted_at": "2026-06-18T12:00:00-04:00"}},
                     held={}, stage_counts=[{"family": "fund", "stage": "verified", "filings": 1}])
        path = self.root / "prior.json"
        content = json.dumps(prior).encode()
        path.write_bytes(content)
        pinned_prior = read_prior_receipt(path, sha256(content).hexdigest())
        merged = merge_receipts(batch, [pinned_prior, pinned_prior])
        self.assertEqual(merged, merge_receipts(pinned_prior, [batch]))
        self.assertEqual(len(merged["recovered"]), 3)
        self.assertEqual(merged["held"], batch["held"])
        self.assertEqual(merged["raw_shard_sha256"], sorted(batch["raw_shard_sha256"] + ["a" * 64]))
        matched = [row for row in merged["stage_counts"] if (row["family"], row["stage"]) == ("fund", "verified")]
        self.assertEqual(matched, [{"family": "fund", "stage": "verified", "filings": 2}])
        path.write_bytes(content + b" ")
        with self.assertRaisesRegex(ValueError, "receipt digest differs"):
            read_prior_receipt(path, sha256(content).hexdigest())

    def test_merge_rejects_partial_overlap_conflicting_accessions_and_changed_pins(self):
        batch = recover(self.checkout, self.revision, self.period, [self.shard])
        overlap = dict(batch, raw_shard_sha256=batch["raw_shard_sha256"] + ["a" * 64])
        with self.assertRaisesRegex(ValueError, "overlap raw shards"):
            merge_receipts(batch, [overlap])
        repeated_accessions = dict(batch, raw_shard_sha256=["a" * 64])
        with self.assertRaisesRegex(ValueError, "conflicting accession"):
            merge_receipts(batch, [repeated_accessions])
        for field, value in (("source_revision", "b" * 40), ("portfolio_date", "2026-03-31"),
                             ("normalized_tree", "c" * 40), ("ledger_sha256", "d" * 64)):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "source or portfolio pin differs"):
                merge_receipts(batch, [dict(batch, **{field: value})])


if __name__ == "__main__":
    unittest.main()
