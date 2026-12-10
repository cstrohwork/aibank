from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

try:
    from ownership_store import export_snapshot, open_store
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
