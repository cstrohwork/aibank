import hashlib
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

try:
    from bundle_ownership_checkpoint import inspect_bundle, package, restore_bundle, restore_zip
    from ownership_store import candidate_digest, export_snapshot, load_filing, open_store
    from restore_ownership_snapshot import restore_snapshot
    from stage_ownership_product import validate_checkpoint
    from stage_ownership_acceptance import stage_acceptance
    from verify_ownership_snapshot import open_snapshot_reader, verify_snapshot
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership shadow store") from error


class SnapshotVerificationTests(unittest.TestCase):
    def test_snapshot_is_independent_of_filing_load_order(self):
        filings = [
            {"accession": "0000000002-26-000001", "form": "NPORT-P",
             "registrant_cik": "2", "registrant_name": "Fund Trust", "series_id": "S000000001",
             "fund_name": "Fund", "filing_date": "2026-11-01", "report_date": "2026-09-30",
             "source": "https://www.sec.gov/Archives/edgar/data/2/0000000002-26-000001.txt",
             "holdings": [{"cusip": "67066G104", "balance": 4, "reported_value_usd": 600}]},
            {"accession": "0000000001-26-000001", "form": "13F-HR",
             "manager_cik": "1", "manager_name": "Firm", "filing_date": "2026-11-02",
             "report_date": "2026-09-30", "source": "https://www.sec.gov/Archives/edgar/data/1/0000000001-26-000001.txt",
             "holdings": [{"cusip": "49271V100", "shares": 20, "value_usd": 500}]},
        ]
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name, documents in (("first", filings), ("reversed", reversed(filings))):
                with open_store(":memory:") as db:
                    for doc in documents:
                        digest = hashlib.sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest()
                        self.assertTrue(load_filing(db, doc, digest))
                    export_snapshot(db, root / name)
            self.assertEqual((root / "first" / "manifest.json").read_bytes(),
                             (root / "reversed" / "manifest.json").read_bytes())

    def test_acceptance_evidence_survives_bundle_and_zip_restore(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            original = root / "original"
            corrected = root / "corrected"
            evidence = root / "proof.json"
            accession = "0000000001-26-000001"
            normalized_digest = "a" * 64
            with open_store(":memory:") as db:
                load_filing(db, {
                    "accession": accession, "form": "13F-HR", "filing_date": "2026-10-22",
                    "report_date": "2026-09-30", "manager_cik": "1",
                    "source": "https://www.sec.gov/Archives/edgar/data/1/0000000001-26-000001.txt",
                    "holdings": [{"cusip": "49271V100", "shares": 200, "value_usd": 2500}],
                }, normalized_digest)
                export_snapshot(db, original)
            evidence.write_text(json.dumps([{
                "accession": accession, "normalized_sha256": normalized_digest,
                "accepted_at": "2026-10-22T11:00:00-04:00",
                "raw_sha256": "b" * 64, "release_sha256": "c" * 64,
            }]))
            manifest = hashlib.sha256((original / "manifest.json").read_bytes()).hexdigest()
            proof = hashlib.sha256(evidence.read_bytes()).hexdigest()
            staged = stage_acceptance(original, corrected, manifest, evidence, proof)
            self.assertEqual(staged["changed_filings"], 1)
            database = root / "corrected.duckdb"
            restore_snapshot(corrected, database, staged["manifest_sha256"])
            bundle = root / "bundle"
            audit_path = root / "audit.json"
            with open_store(database, read_only=True) as db:
                audit_path.write_text(json.dumps({
                    "schema_version": 2, "verify_only": True, "quarter": "2026Q4",
                    "source_commit": "e" * 40, "database_sha256": candidate_digest(db),
                    "source_coverage": {"normalized_document_listed": 1},
                    "results": {"reconciled": 1, "13f_rows": 1},
                }))
                result = package(db, corrected, audit_path, {}, bundle)
            digest = result["bundle_manifest_sha256"]
            sidecar = bundle / "snapshot/acceptance_evidence.json"
            self.assertEqual(sidecar.read_bytes(), evidence.read_bytes())
            archive = root / "transfer.zip"
            with ZipFile(archive, "w") as zipped:
                for path in bundle.rglob("*"):
                    if path.is_file():
                        zipped.write(path, path.relative_to(bundle).as_posix())
            restored = root / "round-trip.duckdb"
            restore_zip(archive, restored, hashlib.sha256(archive.read_bytes()).hexdigest(), digest)
            with open_store(restored, read_only=True) as db:
                self.assertEqual(db.execute("SELECT hour(accepted_at) FROM filings").fetchone(), (15,))
            sidecar.write_text("{}")
            with self.assertRaisesRegex(ValueError, "acceptance evidence checksum differs"):
                inspect_bundle(bundle, digest)
            (corrected / "acceptance_evidence.json").unlink()
            with self.assertRaisesRegex(ValueError, "acceptance evidence is missing"):
                open_snapshot_reader(corrected, staged["manifest_sha256"])

    def test_shadow_cli_reads_pinned_snapshot_and_rejects_corruption(self):
        with TemporaryDirectory() as temporary:
            snapshot = Path(temporary) / "snapshot"
            with open_store(":memory:") as db:
                load_filing(db, {
                    "accession": "0000000001-26-000001", "form": "13F-HR", "filing_date": "2026-10-22",
                    "report_date": "2026-09-30", "manager_cik": "1",
                    "source": "https://www.sec.gov/Archives/edgar/data/1/0000000001-26-000001.txt",
                    "holdings": [{"cusip": "49271V100", "shares": 200, "value_usd": 2500}],
                }, "digest")
                export_snapshot(db, snapshot)
            digest = hashlib.sha256((snapshot / "manifest.json").read_bytes()).hexdigest()
            script = Path(__file__).resolve().parents[1] / "scripts" / "read_ownership_shadow.py"
            command = [sys.executable, str(script), str(snapshot), "firm", "2026-09-30", "--cusip", "49271V100"]

            missing = subprocess.run(command, capture_output=True, text=True)
            self.assertIn("use --snapshot-manifest-sha256", missing.stderr)
            pinned = command + ["--snapshot-manifest-sha256", digest]
            response = subprocess.run(pinned, capture_output=True, text=True, check=True)
            payload = json.loads(response.stdout)
            self.assertEqual(payload["snapshot_manifest_sha256"], digest)
            self.assertEqual(payload["positions"][0]["quantity"], "200.000000000000")

            holdings = snapshot / "firm_holdings.parquet"
            content = holdings.read_bytes()
            holdings.write_bytes(bytes([content[0] ^ 1]) + content[1:])
            corrupted = subprocess.run(pinned, capture_output=True, text=True)
            self.assertEqual(corrupted.returncode, 2)
            self.assertEqual(corrupted.stdout, "")
            self.assertIn("snapshot hash differs for firm_holdings", corrupted.stderr)
            self.assertEqual(list(snapshot.parent.glob("*.duckdb")), [])

    def test_checkpoint_handoff_requires_evidence_and_rejects_unexpected_files(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            database, snapshot, bundle = (root / n for n in ("source.duckdb", "snapshot", "bundle"))
            audit_path = root / "audit.json"
            with open_store(database) as db:
                load_filing(db, {
                    "accession": "0000000001-26-000001", "form": "13F-HR", "filing_date": "2026-10-22",
                    "report_date": "2026-09-30", "manager_cik": "1",
                    "source": "https://www.sec.gov/Archives/edgar/data/1/0000000001-26-000001.txt",
                    "holdings": [{"cusip": "49271V100", "shares": 200, "value_usd": 2500, "share_type": "SH"}],
                }, "digest")
                export_snapshot(db, snapshot)
            with open_store(database, read_only=True) as db:
                audit = {
                    "schema_version": 2, "verify_only": True, "quarter": "2026Q4", "source_commit": "a" * 40,
                    "database_sha256": candidate_digest(db),
                    "source_coverage": {"normalized_document_listed": 1},
                    "results": {"reconciled": 1, "13f_rows": 1},
                }
                audit_path.write_text(json.dumps({**audit, "identity_quarantine_audit_sha256": "b" * 64}))
                with self.assertRaisesRegex(ValueError, "handoff evidence does not match"):
                    package(db, snapshot, audit_path, {}, bundle)
                self.assertFalse(bundle.exists())
                audit_path.write_text(json.dumps(audit))
                result = package(db, snapshot, audit_path, {}, bundle)
            digest = result["bundle_manifest_sha256"]
            self.assertEqual(inspect_bundle(bundle, digest)["quarter"], "2026Q4")
            archive = root / "transfer.zip"
            with ZipFile(archive, "w") as zipped:
                for path in bundle.rglob("*"):
                    if path.is_file():
                        zipped.write(path, path.relative_to(bundle).as_posix())
            archive_sha = hashlib.sha256(archive.read_bytes()).hexdigest()
            script = Path(__file__).resolve().parents[1] / "scripts" / "bundle_ownership_checkpoint.py"
            interrupted_target = root / "interrupted.duckdb"
            driver = """
import pathlib, runpy, signal, sys
from unittest.mock import patch
script = sys.argv.pop(1)
sys.path.insert(0, str(pathlib.Path(script).parent))
with patch("shutil.copyfileobj", side_effect=lambda *_: signal.raise_signal(signal.SIGTERM)):
    runpy.run_path(script, run_name="__main__")
"""
            interrupted = subprocess.run([
                sys.executable, "-c", driver, str(script), "restore-zip", str(archive), str(interrupted_target),
                "--archive-sha256", archive_sha, "--bundle-sha256", digest,
            ], capture_output=True, text=True)
            self.assertEqual(interrupted.returncode, 143)
            self.assertEqual(interrupted.stdout, "")
            self.assertFalse(interrupted_target.exists())
            self.assertEqual(list(root.glob(".ownership-*")), [])
            zip_target = root / "zip-received.duckdb"
            with self.assertRaisesRegex(ValueError, "ownership ZIP checksum differs"):
                restore_zip(archive, zip_target, "0" * 64, digest)
            self.assertEqual(restore_zip(archive, zip_target, archive_sha, digest)["tables"]["firm_holdings"], 1)
            with ZipFile(archive, "a") as zipped:
                zipped.writestr("../unexpected.json", "{}")
            invalid_target = root / "invalid-zip.duckdb"
            with self.assertRaisesRegex(ValueError, "differ from the pinned bundle inventory"):
                restore_zip(archive, invalid_target, hashlib.sha256(archive.read_bytes()).hexdigest(), digest)
            self.assertFalse(invalid_target.exists())
            self.assertFalse((root / "unexpected.json").exists())
            self.assertEqual(list(root.glob(".ownership-unpack-*")), [])
            destination = root / "received.duckdb"
            restored = restore_bundle(bundle, destination, digest)
            self.assertEqual(restored["tables"]["firm_holdings"], 1)
            self.assertEqual(restored["bundle_manifest_sha256"], digest)
            self.assertEqual(restored["restored_database"]["sha256"], hashlib.sha256(destination.read_bytes()).hexdigest())
            received_audit = restored["restored_audit"]
            self.assertEqual(received_audit["restored_from"], {
                "audited_database_sha256": audit["database_sha256"],
                "bundle_manifest_sha256": digest,
                "snapshot_manifest_sha256": restored["snapshot_manifest_sha256"],
            })
            self.assertEqual(received_audit["database_sha256"], restored["restored_database"]["sha256"])
            with open_store(destination, read_only=True) as db:
                validate_checkpoint(db, received_audit)
                with self.assertRaisesRegex(ValueError, "reconciled"):
                    validate_checkpoint(db, {**received_audit, "results": {"reconciled": 0}})
            self.assertGreater(restored["storage"]["free_bytes_with_restored_database"], 0)
            below_reserve = root / "below-reserve.duckdb"
            with patch("bundle_ownership_checkpoint.shutil.disk_usage", side_effect=[
                SimpleNamespace(free=100), SimpleNamespace(free=49),
            ]):
                with self.assertRaisesRegex(ValueError, "retaining the restored database"):
                    restore_bundle(bundle, below_reserve, digest, reserve_free_bytes=50)
            self.assertFalse(below_reserve.exists())
            self.assertEqual(list(root.glob(".ownership-receive-*")), [])
            with patch("bundle_ownership_checkpoint.shutil.disk_usage", return_value=SimpleNamespace(free=49)):
                with self.assertRaisesRegex(ValueError, "already has less free space"):
                    restore_bundle(bundle, below_reserve, digest, reserve_free_bytes=50)
            with self.assertRaises(FileExistsError):
                restore_bundle(bundle, destination, digest)
            with self.assertRaisesRegex(ValueError, "bundle manifest checksum differs"):
                inspect_bundle(bundle, "0" * 64)
            extra = bundle / "unexpected.json"
            extra.write_text("{}")
            with self.assertRaisesRegex(ValueError, "unexpected files"):
                inspect_bundle(bundle, digest)
            extra.unlink()
            (bundle / "audit.json").write_text(json.dumps({**audit, "database_sha256": "0" * 64}))
            with self.assertRaisesRegex(ValueError, "bundle file checksum or inventory differs"):
                restore_bundle(bundle, root / "rejected.duckdb", digest)
            self.assertFalse((root / "rejected.duckdb").exists())

    def test_reopens_snapshot_and_detects_changed_rows(self):
        with open_store(":memory:") as db, TemporaryDirectory() as temporary:
            target = Path(temporary) / "snapshot"
            db.execute("INSERT INTO entities VALUES ('cik:0000000001')")
            export_snapshot(db, target)
            self.assertEqual(verify_snapshot(db, target)["entities"], 1)
            db.execute("UPDATE entities SET entity_id = 'cik:0000000002'")
            with self.assertRaisesRegex(ValueError, "snapshot rows differ for entities"):
                verify_snapshot(db, target)

    def test_restore_keeps_existing_destination_and_rejects_corruption(self):
        with open_store(":memory:") as db, TemporaryDirectory() as temporary:
            root = Path(temporary)
            snapshot, target = root / "snapshot", root / "restored.duckdb"
            db.execute("INSERT INTO entities VALUES ('cik:0000000001')")
            export_snapshot(db, snapshot)
            digest = hashlib.sha256((snapshot / "manifest.json").read_bytes()).hexdigest()
            with self.assertRaisesRegex(ValueError, "manifest checksum differs"):
                restore_snapshot(snapshot, target, "0" * 64)
            self.assertFalse(target.exists())
            self.assertEqual(restore_snapshot(snapshot, target, digest)["entities"], 1)
            with self.assertRaises(FileExistsError):
                restore_snapshot(snapshot, target, digest)
            with open_store(target, read_only=True) as restored:
                self.assertEqual(restored.execute("SELECT * FROM entities").fetchall(), [("cik:0000000001",)])
            (snapshot / "entities.parquet").write_bytes(b"damaged")
            with self.assertRaisesRegex(ValueError, "snapshot size differs"):
                restore_snapshot(snapshot, root / "second.duckdb", digest)
            self.assertFalse((root / "second.duckdb").exists())

    def test_restore_recomputes_revision_status_after_loading_filings(self):
        with open_store(":memory:") as db, TemporaryDirectory() as temporary:
            root = Path(temporary)
            snapshot, target = root / "snapshot", root / "restored.duckdb"
            db.execute("INSERT INTO entities VALUES ('cik:0000000001')")
            db.execute("""
                INSERT INTO filings VALUES ('test', 'cik:0000000001', 'cik:0000000001',
                    '13F-HR', 'firm', '2026-09-30', '2026-10-01', NULL, 'original',
                    'https://www.sec.gov/', 'hash', 0)
            """)
            export_snapshot(db, snapshot)
            path = snapshot / "ownership_revision_status.parquet"
            db.execute("""
                COPY (SELECT * REPLACE ('superseded' AS status) FROM ownership_revision_status)
                TO ? (FORMAT PARQUET)
            """, [str(path)])
            manifest = snapshot / "manifest.json"
            updated = json.loads(manifest.read_bytes())
            changed = path.read_bytes()
            updated["tables"]["ownership_revision_status"].update(
                bytes=len(changed), sha256=hashlib.sha256(changed).hexdigest(),
            )
            manifest.write_text(json.dumps(updated))
            digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
            with self.assertRaisesRegex(ValueError, "snapshot rows differ for ownership_revision_status"):
                restore_snapshot(snapshot, target, digest)
            self.assertFalse(target.exists())
