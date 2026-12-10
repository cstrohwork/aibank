import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

try:
    from ownership_store import export_snapshot, open_store
    from restore_ownership_snapshot import restore_snapshot
    from verify_ownership_snapshot import verify_snapshot
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for the ownership shadow store") from error


class SnapshotVerificationTests(unittest.TestCase):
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
