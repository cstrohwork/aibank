import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

try:
    from audit_ownership_shadow import (
        added_candidates, audited_date_evidence, identity_quarantine, inventory, next_batch, stratified_sample,
        stored_security_rows, verify_carried_evidence, verify_security_rows,
    )
    from ownership_store import INVALID_MATCHED_FUND_LEI, candidate_digest, decimal_value, filing_totals, load_filing, open_store
    from measure_ownership_throughput import measure
    from quarantine_ownership_identity import quarantine_copy
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership shadow store") from error


class OwnershipAuditTests(unittest.TestCase):
    def test_throughput_rejects_replay_and_mismatched_verification(self):
        report = dict(schema_version=2, source_commit="a" * 40, quarter="2026Q1", selected=2,
                      selected_by_form={"13F-HR": 2}, failures=[], elapsed_seconds=3)
        load = dict(report, verify_only=False, results={"inserted": 2, "reconciled": 2, "13f_rows": 7})
        verify = dict(report, verify_only=True, results={"inserted": 0, "reconciled": 2, "13f_rows": 7})
        self.assertEqual(measure(load, verify)["local_load_and_verify_seconds_per_filing"], 3)
        with self.assertRaisesRegex(ValueError, "different filing selections"):
            measure(load, dict(verify, quarter="2026Q2"))
        with self.assertRaisesRegex(ValueError, "must insert the whole selection"):
            measure(dict(load, results={"inserted": 0, "reconciled": 2}), verify)
        with self.assertRaisesRegex(ValueError, "position counts differ"):
            measure(load, dict(verify, results={"reconciled": 2, "13f_rows": 8}))

    def test_security_line_verification_detects_quantity_drift_with_equal_filing_totals(self):
        document = dict(
            accession="0000000001-26-000001", form="13F-HR", manager_cik="1",
            report_date="2026-09-30", filing_date="2026-10-01",
            source="https://www.sec.gov/Archives/edgar/data/1/0000000001-26-000001.txt",
            holdings=[{"cusip": "037833100", "shares": 5, "value_usd": 125, "share_type": "SH"},
                      {"cusip": "49271V100", "shares": 9, "value_usd": 270, "share_type": "SH"}],
        )
        accession = document["accession"]
        security_ids = {"cusip:49271V100"}
        with open_store(":memory:") as db:
            load_filing(db, document, "digest")
            original = filing_totals(db, accession, "firm")
            rows = stored_security_rows(db, security_ids)["firm", accession]
            self.assertEqual(verify_security_rows(document, "firm", security_ids, rows)[0][1], 2)
            db.execute("UPDATE firm_holdings SET quantity = 8 WHERE source_row = 2")
            self.assertEqual(filing_totals(db, accession, "firm"), original)
            altered = stored_security_rows(db, security_ids)["firm", accession]
            with self.assertRaisesRegex(ValueError, "position lines differ"):
                verify_security_rows(document, "firm", security_ids, altered)
            with self.assertRaisesRegex(ValueError, "position lines differ"):
                verify_security_rows(document, "firm", security_ids, [])

    def test_carried_exception_requires_same_raw_release_and_normalized_sources(self):
        original = (dict(accession="0000000001-26-000001", form="NPORT-P", cik="0000000001",
                         filing_date="2026-10-01", source="https://www.sec.gov/", sha256="a" * 64,
                         release_asset_sha256="b" * 64), "normalized/funds/original")
        source, path = original
        accessions = {source["accession"]}
        verify_carried_evidence([original], [original], accessions, {"normalized/funds/unrelated"})
        for field in ("sha256", "release_asset_sha256", "filing_date", "source"):
            with self.assertRaisesRegex(ValueError, "carried exception source changed"):
                verify_carried_evidence([original], [({**source, field: "changed"}, path)], accessions, set())
        with self.assertRaisesRegex(ValueError, "carried exception source changed"):
            verify_carried_evidence([original], [original], accessions, {path})
        with self.assertRaisesRegex(ValueError, "carried exception source changed"):
            verify_carried_evidence([original], [], accessions, set())

    def test_delta_selection_rejects_changed_or_missing_prior_inputs(self):
        source = {"accession": "0000000001-26-000001", "form": "13F-HR",
                  "cik": "0000000001", "filing_date": "2026-10-01"}
        original = (source, "normalized/13f/original")
        addition = ({**source, "accession": "0000000001-26-000002"}, "normalized/13f/addition")
        self.assertEqual(added_candidates([original], [original, addition], {addition[1]}), [addition])
        for latest, paths in (
            ([addition], set()),
            ([original, addition], {original[1]}),
            ([({**source, "filing_date": "2026-10-02"}, original[1]), addition], set()),
        ):
            with self.assertRaisesRegex(ValueError, source["accession"]):
                added_candidates([original], latest, paths)

    def test_quarantine_evidence_requires_exact_checkpoint_and_specific_identity_failure(self):
        ref, accession = "a" * 40, "0000000001-26-000001"
        report = dict(
            schema_version=2, source_commit=ref, quarter="2026Q4", verify_only=True,
            sample_per_form=None, selected=2, results={"reconciled": 1},
            failures=[{"accession": accession, "reason": INVALID_MATCHED_FUND_LEI}],
        )
        raw = json.dumps(report).encode()
        digest = hashlib.sha256(raw).hexdigest()
        self.assertEqual(identity_quarantine(raw, digest, ref, "2026Q4"), {accession})
        with self.assertRaisesRegex(ValueError, "identity audit checksum differs"):
            identity_quarantine(raw, "b" * 64, ref, "2026Q4")
        report["failures"][0]["reason"] = "database reconciliation mismatch"
        raw = json.dumps(report).encode()
        with self.assertRaisesRegex(ValueError, "unsupported or duplicate"):
            identity_quarantine(raw, hashlib.sha256(raw).hexdigest(), ref, "2026Q4")

    def test_quarantine_copy_preserves_pinned_source_and_other_fund_filing(self):
        with TemporaryDirectory() as temporary:
            source, target = (Path(temporary) / name for name in ("source.duckdb", "shadow.duckdb"))
            doc = dict(
                form="NPORT-P", registrant_cik="0000000001", series_id="S000032099",
                report_date="2026-09-30", filing_date="2026-10-01",
                holdings=[{"cusip": "49271V100", "reported_value_usd": "5.25"}],
            )
            bad, good = "0000000001-26-000001", "0000000001-26-000002"
            with open_store(source) as db:
                for accession, pin in ((bad, "bad"), (good, "good")):
                    load_filing(db, {**doc, "accession": accession,
                                     "source": f"https://www.sec.gov/Archives/edgar/data/1/{accession}.txt"}, pin)
            with open_store(source, read_only=True) as db:
                proof = {bad: filing_totals(db, bad, "fund")}
                digest = candidate_digest(db)
            with self.assertRaisesRegex(ValueError, "source shadow checksum differs"):
                quarantine_copy(source, target, "0" * 64, proof)
            self.assertFalse(target.exists())
            self.assertNotEqual(quarantine_copy(source, target, digest, proof), digest)
            with open_store(source, read_only=True) as db:
                self.assertEqual(candidate_digest(db), digest)
                self.assertIsNotNone(filing_totals(db, bad, "fund"))
            with open_store(target, read_only=True) as db:
                self.assertIsNone(filing_totals(db, bad, "fund"))
                self.assertEqual(filing_totals(db, good, "fund")[0], "good")

    def test_stratified_sample_windows_are_disjoint_stable_and_exhaust_small_forms(self):
        candidates = [
            (dict(accession=f"{form}-{n}", form=form), f"{form}/{n}")
            for form, count in (("13F-HR", 5), ("NPORT-P", 3), ("NPORT-P/A", 1))
            for n in range(count)
        ]
        first = stratified_sample(candidates, 2)
        second = stratified_sample(candidates, 2, 2)
        third = stratified_sample(candidates, 2, 4)
        self.assertEqual([len(first), len(second), len(third)], [5, 3, 1])
        self.assertEqual({path for _, path in first + second + third}, {path for _, path in candidates})
        self.assertEqual(second, stratified_sample(reversed(candidates), 2, 2))

    def test_inventory_distinguishes_checkpoint_gaps(self):
        def row(number, **fields):
            result = dict(accession=f"0000000001-26-{number:06}", filing_date="2026-10-02",
                          form="13F-HR", cik="0000000001")
            result.update(fields)
            return result

        with_path = row(1, status="archived", normalized_files=[
            "history/normalized/13f/0000000001-26-000001.json.gz",
        ])
        mismatched = row(2, status="archived", filing_date="2026-10-03")
        no_document = row(3, status="archived")
        bad_path = row(4, status="archived", normalized_files=["../wrong.json.gz"])
        out_of_range = row(5, filing_date="2026-09-30")
        archive = {record["accession"]: record for record in [
            with_path, mismatched, no_document, bad_path, out_of_range,
        ]}
        counts, candidates = inventory(
            [row(2), row(3), row(4), row(6)], archive, "2026-10-01", "2027-01-01",
        )
        self.assertEqual(dict(counts), {
            "discovered": 5, "in_catalogue": 4, "archive_state_only": 1,
            "metadata_conflict": 1, "no_normalized_document": 1,
            "normalized_path_conflict": 1, "normalized_document_listed": 1,
            "not_archived": 1,
        })
        self.assertEqual(candidates, [
            (with_path, "CapitalSignal/data/history/normalized/13f/0000000001-26-000001.json.gz")
        ])

    def test_fund_unavailable_balance_does_not_become_zero(self):
        self.assertIsNone(decimal_value("N/A", allow_unavailable=True))
        with self.assertRaises(ArithmeticError):
            decimal_value("N/A")

    def test_bounded_resume_excludes_existing_accessions(self):
        candidates = [({"accession": accession}, accession) for accession in ("a", "b", "c")]
        with open_store(":memory:") as db:
            db.execute("INSERT INTO entities VALUES ('cik:0000000001')")
            db.execute("""
                INSERT INTO filings VALUES ('b', 'cik:0000000001', 'cik:0000000001',
                    '13F-HR', 'firm', '2026-09-30', '2026-10-01', NULL, 'original',
                    'https://www.sec.gov/', 'hash', 0)
            """)
            self.assertEqual(next_batch(db, candidates, 1), (candidates[:1], 1, 1))

    def test_date_audit_is_pinned_and_cannot_override_identity(self):
        accession, ref = "0000000001-26-000001", "f" * 40
        cat = dict(accession=accession, filing_date="2026-10-02", form="13F-HR", cik="0000000001")
        arc = dict(cat, filing_date="2026-10-01", status="archived", sha256="a" * 64,
                   release_asset_sha256="b" * 64, normalized_files=[f"history/normalized/13f/{accession}.json.gz"])
        finding = dict(accession=accession, form="13F-HR", classification="official_filing_date_matches_catalogue",
                       official_filing_date="2026-10-02", catalogue_filing_date="2026-10-02",
                       archive_filing_date="2026-10-01", acceptance_date="2026-10-01",
                       raw_sha256="a" * 64, release_sha256="b" * 64, normalized_sha256="c" * 64)
        raw = json.dumps(dict(source_commit=ref, quarter="2026Q4", errors=[], unresolved_selected=0,
                              findings=[finding], results={finding["classification"]: 1})).encode()
        digest = hashlib.sha256(raw).hexdigest()
        with self.assertRaisesRegex(ValueError, "checksum differs"):
            audited_date_evidence(raw + b" ", digest, ref, "2026Q4")
        dates = audited_date_evidence(raw, digest, ref, "2026Q4")
        args = ({accession: arc}, "2026-10-01", "2027-01-01")
        counts, candidates = inventory([cat], *args, dates=dates, source_commit=ref, audit_digest=digest)
        self.assertEqual(counts["verified_filing_date_corrections"], 1)
        self.assertEqual(candidates[0][0]["filing_date"], arc["filing_date"])
        self.assertEqual(candidates[0][0]["date_evidence"].official_filing_date.isoformat(), cat["filing_date"])
        with self.assertRaisesRegex(ValueError, "conflicts with checkpoint"):
            inventory([{**cat, "cik": "0000000002"}], *args, dates=dates, source_commit=ref, audit_digest=digest)
