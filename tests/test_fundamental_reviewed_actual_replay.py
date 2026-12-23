"""Read-only replay of exact source-reviewed native annual staging blobs.

Fixtures are pinned Git blobs from the independent staging lane, not production
data or a claim of submissions-catalog completeness.
"""
import datetime as dt
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from security_fundamentals_db import connect
from security_fundamentals_reviewed_lines import (
    annual_reviewed_view, git_blob_sha, load_reviewed_batch,
)

BATCHES = (
    ("0001046179", "TWD", "480ace6f8b519fc1060bb70fc1817667613f62db", 52),
    ("0001000184", "EUR", "a5c41aaae48fac3a6c40f4cd01a7baa2bffdca0f", 44),
    ("0000353278", "DKK", "c035a2f740ebd85c9e08afa90b982b305342f3e3", 54),
    ("0000901832", "USD", "357b0a30b647f6d4b948e3635a960e1c0511323d", 55),
    ("0001306965", "USD", "d37783ec2c3cdb7d5dee7bdb3059f5d4b597112d", 59),
)


class ReviewedActualBatchReplay(unittest.TestCase):
    def test_exact_five_issuer_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = connect(pathlib.Path(tmp) / "reviewed.sqlite")
            self.addCleanup(db.close)
            root = pathlib.Path(__file__).parent / "fixtures/reviewed_native_20261223"
            total = views = 0
            for cik, currency, digest, count in BATCHES:
                raw = (root / (cik + ".json")).read_bytes()
                self.assertEqual(git_blob_sha(raw), digest)
                batch = json.loads(raw)
                db.execute("INSERT INTO issuer VALUES (?,?,?,?,?)",
                           (cik, "Reviewed replay", "https://data.sec.gov/", "2026-12-23", "fixture"))
                db.commit()
                self.assertEqual(load_reviewed_batch(db, raw, digest)["added"], count)
                self.assertEqual(load_reviewed_batch(db, raw, digest)["added"], 0)
                total += count
                rows = batch["rows"]
                filed = rows[0]["filed"]
                prior = (dt.date.fromisoformat(filed) - dt.timedelta(days=1)).isoformat()
                for period in sorted({row["end_date"] for row in rows}):
                    view = annual_reviewed_view(db, cik, period, filed, currency)
                    self.assertEqual(view["status"], "reviewed_native_candidate_not_production")
                    self.assertEqual(view["submissions_coverage"], "unverified")
                    self.assertEqual(len(view["observations"]), sum(row["end_date"] == period for row in rows))
                    self.assertEqual(annual_reviewed_view(db, cik, period, prior, currency)["status"], "unavailable")
                    wrong = "EUR" if currency != "EUR" else "USD"
                    self.assertEqual(annual_reviewed_view(db, cik, period, filed, wrong)["status"], "unavailable")
                    views += 1
            self.assertEqual(total, 264)
            self.assertEqual(views, 13)
            self.assertEqual(db.execute("SELECT count(*) FROM reviewed_filed_line").fetchone()[0], 264)
            self.assertEqual(db.execute("SELECT count(*) FROM fact").fetchone()[0], 0)
