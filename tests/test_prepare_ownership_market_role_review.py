from datetime import date
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
try:
    from prepare_ownership_market_role_review import prepare, verify
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership market builder") from error


def encoded(payload):
    return (json.dumps(payload, sort_keys=True) + "\n").encode()


class MarketRoleReviewTests(unittest.TestCase):
    period = date(2026, 9, 30)
    accession = "0000000001-26-000002"

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.receipt = root / "review.json"
        self.ledger = root / "ledger.gz"
        self.hold = root / "hold.json"
        self.candidate = root / "candidate.json"
        self.prior = root / "prior.json"
        self.source = {self.accession: {"accession": self.accession, "cik": "0000000001",
                                        "form": "13F-HR", "status": "archived",
                                        "sha256": "a" * 64, "filing_date": "2026-11-09"}}
        filing = {"accession": self.accession, "source_rows": 3, "normalized_archive_sha256": "c" * 64}
        scoped = [{**filing, "raw_source_sha256": "a" * 64, "reviewed_scope": "scope_fixture"}]
        filings_pin = sha256(json.dumps(scoped, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self.scopes = [{"id": "scope_fixture", "source_rows": 3, "filing_count": 1, "filings_sha256": filings_pin,
                        "source_evidence_sha256": "b" * 64, "hold_input_sha256": "e" * 64,
                        "hosted_evidence_sha256": "f" * 64}]
        scope_pin = sha256(json.dumps(self.scopes, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self.manifest = {"schema_version": 1, "report_period": self.period.isoformat(),
                         "archive_evidence_sha256": scope_pin, "filings": [filing]}
        self.payload = {**self.manifest, "scope": "bounded_role_hold_review",
                        "hold_manifest_sha256": sha256(encoded(self.manifest)).hexdigest(),
                        "reviewed_scopes": self.scopes, "filings": scoped}
        self.receipt.write_bytes(encoded(self.payload))
        self.write_ledger()

    def write_ledger(self):
        self.ledger.write_bytes(gzip.compress(encoded(self.source), mtime=0))

    def test_reconstructs_exact_hold_from_matching_current_archive(self):
        review = prepare(self.receipt, self.ledger, self.period, self.hold)
        self.assertEqual(self.hold.read_bytes(), encoded(self.manifest))
        self.assertEqual(review["held_filings"], 1)
        self.assertEqual(review["held_source_rows"], 3)
        self.assertEqual(review["archive_ledger_sha256"], sha256(self.ledger.read_bytes()).hexdigest())

    def test_rejects_competing_amendment_and_changed_raw_provenance(self):
        row = self.source[self.accession]
        self.source["0000000001-26-000003"] = dict(row, form="13F-HR/A")
        self.write_ledger()
        with self.assertRaisesRegex(ValueError, "additional filings"):
            prepare(self.receipt, self.ledger, self.period, self.hold)
        del self.source["0000000001-26-000003"]
        row["sha256"] = "d" * 64
        self.write_ledger()
        with self.assertRaisesRegex(ValueError, "archive evidence differs"):
            prepare(self.receipt, self.ledger, self.period, self.hold)
        self.assertFalse(self.hold.exists())

    def test_rejects_role_input_that_differs_from_independently_pinned_manifest(self):
        self.payload["filings"][0]["source_rows"] = 2
        self.receipt.write_bytes(encoded(self.payload))
        with self.assertRaisesRegex(ValueError, "verified hold manifest"):
            prepare(self.receipt, self.ledger, self.period, self.hold)
        self.assertFalse(self.hold.exists())

    def test_rejects_unbound_scope_evidence_and_misassigned_filing(self):
        self.scopes[0]["hosted_evidence_sha256"] = "d" * 64
        self.receipt.write_bytes(encoded(self.payload))
        with self.assertRaisesRegex(ValueError, "scope evidence"):
            prepare(self.receipt, self.ledger, self.period, self.hold)
        self.scopes[0]["hosted_evidence_sha256"] = "f" * 64
        self.payload["filings"][0]["reviewed_scope"] = "other"
        self.receipt.write_bytes(encoded(self.payload))
        with self.assertRaisesRegex(ValueError, "scope filing or row count"):
            prepare(self.receipt, self.ledger, self.period, self.hold)
        self.payload["filings"][0]["reviewed_scope"] = "scope_fixture"
        self.payload["filings"][0]["raw_source_sha256"] = "d" * 64
        self.receipt.write_bytes(encoded(self.payload))
        with self.assertRaisesRegex(ValueError, "scope filings do not match"):
            prepare(self.receipt, self.ledger, self.period, self.hold)
        self.assertFalse(self.hold.exists())

    def test_candidate_requires_exact_counts_and_a_preserved_predecessor(self):
        review = prepare(self.receipt, self.ledger, self.period, self.hold)
        candidate = {"tag": "new", "build_fingerprint": "e" * 64, "report_period": self.period.isoformat(),
                     "firm_role_review": {k: v for k, v in review.items()
                                          if k not in {"review_receipt_sha256", "archive_ledger_sha256"}},
                     "outcomes_firm": {"source_manager_role_hold": 3}}
        self.candidate.write_bytes(encoded(candidate))
        with self.assertRaisesRegex(ValueError, "no preserved predecessor"):
            verify(self.candidate, review, "e" * 64, self.period, self.prior)
        self.prior.write_bytes(encoded({"tag": "prior"}))
        result = verify(self.candidate, review, "e" * 64, self.period, self.prior)
        self.assertEqual(result["predecessor_tag"], "prior")
        self.assertEqual(result["predecessor_manifest_sha256"], sha256(self.prior.read_bytes()).hexdigest())
        candidate["outcomes_firm"]["source_manager_role_hold"] = 2
        self.candidate.write_bytes(encoded(candidate))
        with self.assertRaisesRegex(ValueError, "does not match"):
            verify(self.candidate, review, "e" * 64, self.period, self.prior)


if __name__ == "__main__":
    unittest.main()
