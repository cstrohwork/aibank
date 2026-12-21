from pathlib import Path
import sqlite3
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from plan_ownership_d1_transition import plan_transitions


class OwnershipD1TransitionTests(unittest.TestCase):
    def setUp(self):
        self.active = "pilot-20261219-07dcc223a7ab"
        self.candidate = "canonical-" + "a" * 64
        self.receipt = {
            "audit_sha256": "a" * 64, "release_id": self.candidate,
            "retained_release_id": self.active, "verified_rows": 36,
            "verified_retained_rows": 22,
            "source_database_sha256": "b" * 64,
            "retained_audit_sha256": "c" * 64, "retained_source_database_sha256": "d" * 64,
            "coverage": {"firm:NVDA": 5, "fund:NVDA": 8, "firm:KDP": 1,
                         "fund:KDP": 8, "firm:AAPL": 6, "fund:AAPL": 8},
        }
        self.plan = plan_transitions(self.receipt)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE ownership_releases (
                release_id TEXT PRIMARY KEY,
                status TEXT CHECK (status IN ('active', 'staged', 'retired')),
                audit_sha256 TEXT NOT NULL, source_database_sha256 TEXT NOT NULL
            );
            CREATE UNIQUE INDEX sole_active ON ownership_releases(status) WHERE status='active';
            CREATE TABLE ownership_positions (release_id TEXT, source_row INTEGER,
                PRIMARY KEY (release_id, source_row));
        """)
        self.db.executemany("INSERT INTO ownership_releases VALUES (?, ?, ?, ?)", [
            (self.active, "active", "c" * 64, "d" * 64),
            (self.candidate, "staged", "a" * 64, "b" * 64),
        ])
        self.db.executemany("INSERT INTO ownership_positions VALUES (?, ?)",
                            [(release, i) for release, count in ((self.active, 22), (self.candidate, 36))
                             for i in range(1, count + 1)])
        self.db.commit()

    def batch(self, name):
        # SQLite transaction models the single atomic D1 batch.
        with self.db:
            self.db.execute("BEGIN")
            for statement in self.plan[name]:
                self.db.execute(statement["sql"], statement["params"]).fetchall()

    def current(self):
        return self.db.execute("SELECT release_id FROM ownership_releases WHERE status='active'").fetchall()

    def test_activate_and_roll_back_without_mutating_positions(self):
        before = self.db.execute("SELECT * FROM ownership_positions ORDER BY 1, 2").fetchall()
        self.batch("activate")
        self.assertEqual(self.current(), [(self.candidate,)])
        with self.assertRaisesRegex(sqlite3.OperationalError, "malformed JSON"):
            self.batch("activate")
        self.assertEqual(self.current(), [(self.candidate,)])
        self.batch("rollback")
        self.assertEqual(self.current(), [(self.active,)])
        self.assertEqual(self.db.execute("SELECT * FROM ownership_positions ORDER BY 1, 2").fetchall(), before)

    def test_incomplete_stage_leaves_prior_release_active(self):
        with self.db:
            self.db.execute("DELETE FROM ownership_positions WHERE release_id=? AND source_row=36",
                            (self.candidate,))
        with self.assertRaisesRegex(sqlite3.OperationalError, "malformed JSON"):
            self.batch("activate")
        self.assertEqual(self.current(), [(self.active,)])

    def test_older_period_cannot_activate_but_a_new_period_can_roll_back(self):
        june = ("2026-06-30", "2026-12-19")
        september = ("2026-09-30", "2026-12-19")
        with self.assertRaisesRegex(ValueError, "report period predates the current release"):
            plan_transitions(self.receipt, candidate_dates=june, retained_dates=september)
        self.assertEqual(self.current(), [(self.active,)])

        self.db.execute("ALTER TABLE ownership_releases ADD COLUMN report_period TEXT")
        self.db.execute("ALTER TABLE ownership_releases ADD COLUMN published_at TEXT")
        self.db.executemany("UPDATE ownership_releases SET report_period=?, published_at=? WHERE release_id=?",
                            [(*june, self.active), (*september, self.candidate)])
        self.db.commit()
        self.plan = plan_transitions(self.receipt, candidate_dates=september, retained_dates=june)
        self.batch("activate")
        self.assertEqual(self.current(), [(self.candidate,)])
        self.batch("rollback")
        self.assertEqual(self.current(), [(self.active,)])
        self.assertEqual(self.db.execute("SELECT report_period FROM ownership_releases WHERE status='active'").fetchone(),
                         (june[0],))

    def test_postcondition_rolls_back_failed_second_update(self):
        self.db.executescript("""
            CREATE TRIGGER skip_stage_activation BEFORE UPDATE ON ownership_releases
            WHEN OLD.status='staged' AND NEW.status='active'
            BEGIN SELECT RAISE(IGNORE); END;
        """)
        with self.assertRaisesRegex(sqlite3.OperationalError, "malformed JSON"):
            self.batch("activate")
        self.assertEqual(self.current(), [(self.active,)])

    def test_activation_requires_rollback_rows_but_rollback_tolerates_candidate_row_count_drift(self):
        with self.db:
            self.db.execute("DELETE FROM ownership_positions WHERE release_id=? AND source_row=22",
                            (self.active,))
        with self.assertRaisesRegex(sqlite3.OperationalError, "malformed JSON"):
            self.batch("activate")
        self.assertEqual(self.current(), [(self.active,)])
        with self.db:
            self.db.execute("INSERT INTO ownership_positions VALUES (?, 22)", (self.active,))
        self.batch("activate")
        with self.db:
            self.db.execute("DELETE FROM ownership_positions WHERE release_id=? AND source_row=36",
                            (self.candidate,))
        self.batch("rollback")
        self.assertEqual(self.current(), [(self.active,)])
        self.assertEqual(self.db.execute("SELECT count(*) FROM ownership_positions WHERE release_id=?",
                                         (self.active,)).fetchone(), (22,))
        self.assertEqual(self.db.execute("SELECT count(*) FROM ownership_positions WHERE release_id=?",
                                         (self.candidate,)).fetchone(), (35,))

    def test_incomplete_retained_release_leaves_candidate_active(self):
        self.batch("activate")
        with self.db:
            self.db.execute("DELETE FROM ownership_positions WHERE release_id=? AND source_row=22",
                            (self.active,))
        with self.assertRaisesRegex(sqlite3.OperationalError, "malformed JSON"):
            self.batch("rollback")
        self.assertEqual(self.current(), [(self.candidate,)])

    def test_rejects_a_receipt_with_inconsistent_pins_or_coverage(self):
        for fields in ({"audit_sha256": "b" * 64}, {"verified_rows": 35},
                       {"retained_release_id": self.candidate}, {"retained_audit_sha256": ""},
                       {"verified_retained_rows": None}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                plan_transitions({**self.receipt, **fields})

    def test_rejects_candidate_provenance_drift_at_same_count(self):
        with self.db:
            self.db.execute("UPDATE ownership_releases SET source_database_sha256=? WHERE release_id=?",
                            ("e" * 64, self.candidate))
        with self.assertRaisesRegex(sqlite3.OperationalError, "malformed JSON"):
            self.batch("activate")
        self.assertEqual(self.current(), [(self.active,)])

    def test_rejects_retained_provenance_drift_before_rollback(self):
        self.batch("activate")
        with self.db:
            self.db.execute("UPDATE ownership_releases SET audit_sha256=? WHERE release_id=?",
                            ("e" * 64, self.active))
        with self.assertRaisesRegex(sqlite3.OperationalError, "malformed JSON"):
            self.batch("rollback")
        self.assertEqual(self.current(), [(self.candidate,)])
