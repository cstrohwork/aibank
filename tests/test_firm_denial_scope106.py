"""Run directly with the private directory and retained immutable SQLite control."""
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import firm_denial_scope106 as app

ROOT = None
PIN = "93284e5afb3e69e8a0df0392637510304a11d1956ee03ba426eb8ee123fd81d3"


class Denials(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if ROOT is None:
            raise unittest.SkipTest("private inputs required")
        cls.packet = app.build(ROOT, CONTROL)

    def test_denominators(self):
        p = self.packet
        self.assertEqual(app.sha(app.encode(p)), PIN)
        self.assertFalse(p["approved"])
        self.assertIsNone(p["target_readback"])
        self.assertEqual(p["control_readback"]["rows"], 1438)
        self.assertEqual(len(p["blocked"]), 193)
        self.assertEqual(sum(p["counts"].values()), 19299)
        self.assertEqual(p["counts"]["ambiguous_additive_overlap"], 8952)
        total = withheld = 0
        for acc, rows in p["blocked"].items():
            v = p["receipts"][acc]
            self.assertEqual([r[1] for r in rows], list(range(1, v["rows"]+1)))
            self.assertEqual(app.sha(app.encode(rows)), v["digest"])
            self.assertIsNone(v["trade_date"])
            self.assertFalse(v["approved"])
            n = sum(bool(r[-1]) for r in rows)
            if v["status"] == "published_denial":
                self.assertGreater(n, 0)
            else:
                self.assertEqual(n, 0)
                withheld += 1
            total += n
        self.assertEqual((total, withheld), (9606, 149))

    def test_cross_set_substitution(self):
        with self.assertRaisesRegex(ValueError, "filing collision"):
            app.verify_split(set(range(8731)), set(range(8731, 8775)), set(range(8774, 8923)))

    def test_prior_is_not_successor(self):
        with closing(sqlite3.connect(CONTROL.resolve().as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
            with self.assertRaisesRegex(ValueError, "source membership"):
                app.physical(db, self.packet["blocked"], [], app.OLD)
            with self.assertRaisesRegex(ValueError, "successor"):
                app.check_review(db, self.packet, PIN, app.OLD)
            with self.assertRaisesRegex(ValueError, "review size"):
                app.check_review(db, self.packet, PIN, (*self.packet["target"], app.OLD[-1]))

    def test_mutations(self):
        for k, v in [("approved", True), ("blocked", {}), ("domain", "other")]:
            with self.assertRaisesRegex(ValueError, "untrusted"):
                app.check_review(None, dict(self.packet, **{k: v}), PIN, app.OLD)


if __name__ == "__main__":
    ROOT, CONTROL = map(Path, sys.argv[1:3])
    unittest.main(argv=sys.argv[:1], verbosity=2)
