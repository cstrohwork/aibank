import copy
import gzip
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import calendar_cutoff_ledger as target

A = "0000000001-26-000001"
B = "0000000001-26-000002"
C = "0000000001-26-000003"
D = "0000000001-26-000004"
E = "0000000001-26-000005"
F = "0000000001-26-000006"


def cat(acc, date="2026-08-15", form="N-PX", cik="1", **other):
    return dict(accession=acc, filing_date=date, form=form, cik=cik,
                source=f"edgar/{acc}.txt", **other)


def arch(acc, date="2026-08-15", form="N-PX", cik="1", **other):
    x = cat(acc, date, form, cik)
    x.update(status="archived", sha256="a"*64, raw_bytes=345)
    x.update(other)
    return x


class TestLedger(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.cache = self.dir / "cache"
        self.cache.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def manifest(self, ar=None, parts=None, timestamp="2026-12-30T17:00:00Z"):
        paths = {p: [] for p in target.PARTS}
        paths.update({target.ARCH: ar or {}})
        paths.update(parts or {})
        result = dict(schema="npx-cutoff-input-v1", main_commit="f"*40,
                      source_review_url="https://github.com/cstrohwork/aibank/issues/52",
                      observed_utc=timestamp, pins={})
        for path, obj in paths.items():
            raw = gzip.compress(target.packed(obj), mtime=0)
            pin = target.git_blob(raw)
            (self.cache / (pin + ".gz")).write_bytes(raw)
            result["pins"][path] = dict(git_blob=pin, sha256=target.sha(raw),
                                       compressed_bytes=len(raw))
        return result

    def compare(self, a, b):
        return target.compare(target.Reader(self.cache), a, b)

    def test_unchanged_reuses_exact_five_inputs_and_no_acceptance(self):
        a = self.manifest({A: arch(A)}, {target.PARTS[0]: [cat(A)]})
        b = copy.deepcopy(a)
        b["observed_utc"] = "2027-01-01T05:01:00Z"
        r = self.compare(a, b)
        self.assertEqual(r["unique_path_blob_reads"], 5)
        self.assertEqual(r["changed_accession_count"], 0)
        self.assertEqual(r["current_summary"]["known"], 1)
        self.assertTrue(r["observed_at_or_after_calendar_end"])
        for key in ("final_shared_sec_intake_independently_verified", "calendar_close_accepted",
                    "release_admission_authorized", "production_writes", "current_tree_locally_verified"):
            self.assertFalse(r[key])
        self.assertEqual(r["prior_summary"], r["current_summary"])

    def test_full_quarters_amendment_not_reporting_cycle(self):
        a = self.manifest()
        b = self.manifest({A: arch(A, "2026-03-31"), B: arch(B, "2026-06-30"),
                           C: arch(C), D: arch(D, "2026-12-31", "N-PX/A")},
                          {target.PARTS[0]: [cat(C)], target.PARTS[1]: [cat(A, "2026-03-31")],
                           target.PARTS[2]: [cat(B, "2026-06-30")],
                           target.PARTS[3]: [cat(D, "2026-12-31", "N-PX/A")]},
                          "2027-01-02T05:01:00Z")
        r = self.compare(a,b)
        self.assertEqual(r["change_reason_counts"], {"newly_observed":4})
        self.assertEqual(r["current_summary"]["identity_clean_known_by_quarter_form"]["Q4"],
                         {"N-PX":0,"N-PX/A":1})
        self.assertEqual(set(r["changes"]), {A,B,C,D})
        self.assertFalse(r["calendar_close_accepted"])

    def test_exact_presence_regression_and_bytes_change(self):
        a = self.manifest({A: arch(A), C: arch(C), D: arch(D), E: arch(E)},
                          {target.PARTS[0]: [cat(A),cat(B),cat(C),cat(D)]})
        b = self.manifest({B: arch(B), C: arch(C, sha256="b"*64), D: arch(D, status="failed")},
                          {target.PARTS[0]: [cat(A),cat(B),cat(C),cat(D),cat(F)]})
        r = self.compare(a,b)
        self.assertIn("archive_source_pin_regression_hold",r["changes"][A]["reasons"])
        self.assertIn("new_archive_source_pin",r["changes"][B]["reasons"])
        self.assertIn("archive_source_bytes_changed_hold",r["changes"][C]["reasons"])
        self.assertIn("archive_source_pin_regression_hold",r["changes"][D]["reasons"])
        self.assertEqual(r["changes"][E]["reasons"], ["no_longer_observed_hold"])
        self.assertIn("newly_observed",r["changes"][F]["reasons"])
        self.assertEqual(r["current_summary"]["catalogue_only"],2)
        self.assertEqual(r["current_summary"]["not_source_pinned"],3)
        self.assertEqual(r["changed_accession_count"],6)

    def test_conflicting_identity_and_quarter_retains_all(self):
        a = self.manifest()
        b = self.manifest({A: arch(A, cik="3")}, {target.PARTS[0]: [cat(A), cat(A)],
                                                target.PARTS[1]: [cat(A)]})
        r = self.compare(a,b)
        item = r["current_full_ledger"][A]
        self.assertEqual(len(item["catalogue"]),3)
        self.assertEqual(item["status"], "held_conflict")
        self.assertEqual(item["conflicts"], ["identity_disagreement","catalogue_quarter_mismatch"])
        self.assertEqual(r["current_summary"]["archived_source_metadata_pinned"],1)
        self.assertEqual(r["current_summary"]["identity_clean_source_metadata_pinned"],0)

    def test_metadata_only_keeps_old_new_hashes_and_duplicate_multiplicity(self):
        a = self.manifest({A: arch(A, notes="x")}, {target.PARTS[0]: [cat(A)]})
        b = self.manifest({A: arch(A, notes="y")}, {target.PARTS[0]: [cat(A),cat(A)]})
        r = self.compare(a,b)
        self.assertEqual(r["changes"][A]["reasons"], ["metadata_only_changed"])
        self.assertNotEqual(r["changes"][A]["prior"]["archive"][0]["metadata_sha256"],
                            r["changes"][A]["current"]["archive"][0]["metadata_sha256"])
        self.assertEqual(len(r["changes"][A]["current"]["catalogue"]),2)

    def test_prior_crosscheck_exact_and_reject(self):
        a = self.manifest({A: arch(A)}, {target.PARTS[0]: [cat(A)]})
        b = copy.deepcopy(a)
        summary = self.compare(a,b)["prior_summary"]
        keys = ("known", "archived_source_metadata_pinned", "catalogue_only", "archive_only",
                "not_source_pinned", "known_accession_roster_sha256",
                "archived_pinned_roster_sha256", "unarchived_or_unpinned_roster_sha256")
        a["prior_physical_receipt_summary"] = {k:summary[k] for k in keys}
        self.assertTrue(self.compare(a,b)["prior_physical_receipt_crosscheck"])
        a["prior_physical_receipt_summary"]["known"] = 100
        with self.assertRaisesRegex(ValueError, "prior physical"):
            self.compare(a,b)

    def test_evidence_not_truncated(self):
        many = {f"0000000001-26-{i:06}":arch(f"0000000001-26-{i:06}") for i in range(1,141)}
        r = self.compare(self.manifest(), self.manifest(many))
        self.assertEqual(r["changed_accession_count"],140)
        self.assertEqual(len(r["changes"]),140)
        self.assertEqual(len(r["current_full_ledger"]),140)

    def test_bad_git_digest_rejected(self):
        a = self.manifest()
        p = a["pins"][target.ARCH]
        path = self.cache / (p["git_blob"]+".gz")
        raw = path.read_bytes()
        path.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        with self.assertRaisesRegex(ValueError,"Git bytes mismatch"):
            self.compare(a,a)

    def test_wrong_strong_digest_on_reused_blob_rejected(self):
        a = self.manifest()
        b = copy.deepcopy(a)
        b["pins"][target.ARCH]["sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError,"conflicting SHA-256"):
            self.compare(a,b)

    def test_missing_pin_and_reversed_observation_rejected(self):
        a = self.manifest()
        b = copy.deepcopy(a)
        del b["pins"][target.PARTS[2]]
        with self.assertRaisesRegex(ValueError,"all five"):
            self.compare(a,b)
        b = copy.deepcopy(a)
        b["observed_utc"]="2026-12-29T00:00:00Z"
        with self.assertRaisesRegex(ValueError,"observation order"):
            self.compare(a,b)

    def test_bad_npx_filing_date_and_wrong_key_rejected(self):
        for ar in ({A: arch(B)}, {A: arch(A,"2026-02-30")}):
            a=self.manifest(ar)
            with self.assertRaises(ValueError):
                self.compare(a,a)

    def test_non_target_archive_year_not_scope_catalogue_fail_closed(self):
        a=self.manifest({A:arch(A,"2025-12-31")})
        self.assertEqual(self.compare(a,a)["current_summary"]["known"],0)
        b=self.manifest({}, {target.PARTS[3]:[cat(A,"2025-12-31")]})
        with self.assertRaisesRegex(ValueError,"out-of-year"):
            self.compare(a,b)

    def test_duplicate_json_archive_key_rejected(self):
        a=self.manifest()
        raw=gzip.compress(b'{"duplicate":{},"duplicate":{}}',mtime=0)
        pin=target.git_blob(raw)
        (self.cache/(pin+".gz")).write_bytes(raw)
        a["pins"][target.ARCH]=dict(git_blob=pin,compressed_bytes=len(raw))
        with self.assertRaisesRegex(ValueError,"duplicate JSON key"):
            self.compare(a,a)

    def test_local_git_commit_binding_without_network(self):
        a=self.manifest({A:arch(A)}, {target.PARTS[0]:[cat(A)]})
        repo=self.dir/"repo"
        repo.mkdir()
        def git(*args):
            return subprocess.check_output(["git","-C",str(repo),*args],stderr=subprocess.DEVNULL).decode().strip()
        git("init")
        git("config","user.name","Synthetic QA")
        git("config","user.email","synthetic@example.invalid")
        for path,p in a["pins"].items():
            dest=repo/(target.ROOT+path)
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes((self.cache/(p["git_blob"]+".gz")).read_bytes())
        git("add",".")
        git("commit","-m","synthetic local fixture")
        a["main_commit"]=git("rev-parse","HEAD")
        r=target.compare(target.Reader(None,repo),a,a)
        self.assertTrue(r["prior_tree_locally_verified"])
        self.assertEqual(r["current_summary"]["known"],1)
        b=copy.deepcopy(a)
        b["pins"][target.PARTS[0]]=copy.deepcopy(a["pins"][target.PARTS[1]])
        with self.assertRaisesRegex(ValueError,"local commit tree mismatch"):
            target.compare(target.Reader(None,repo),a,b)

    def test_catalogue_source_disagreement_not_admitted(self):
        a=self.manifest()
        first=cat(A)
        second=dict(first,source="different")
        b=self.manifest({A:arch(A)},{target.PARTS[0]:[first,second]})
        r=self.compare(a,b)
        self.assertEqual(r["current_full_ledger"][A]["conflicts"], ["catalogue_source_ref_disagreement"])

if __name__ == "__main__":
    unittest.main()
