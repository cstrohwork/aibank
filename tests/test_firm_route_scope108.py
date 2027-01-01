"""Replay against a retained read-only firm checkpoint and private Scope108 packet."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import firm_route_scope108 as app

ROOT = None
PIN = "0f6b2e09432698c5934abeeeb129a588eaaf43007535a0685dfe6391a4ae9aaf"


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if ROOT is None:
            raise unittest.SkipTest("private packet required")
        cls.packet = app.pinned(OUTPUT, PIN)
        cls.routes = cls.packet["routes"]
        cls.neg = app.rev.read(ROOT, "negative.json")
        cls.excluded = app.exclusion_rows(ROOT, cls.neg)
        cls.db = cls.enterClassContext(app.rev.open_verified(DB, app.PHYSICAL))

    def pages(self, key):
        axis = 0 if key.startswith("cusip:") else 2
        rows = list(self.db.execute(app.AXES[axis], (key,)))
        rows.extend(r for r in self.excluded if r[axis] == key)
        ordered = [["firm", *r] for r in sorted(rows, key=lambda r: r[6:8])]
        return [ordered[i:i+200] for i in range(0, len(ordered), 200)]

    def test_all_holds(self):
        for prefix, col, count, empty in (("cik:", 3, 38, 38), ("cusip:", 2, 2999, 21)):
            keys = {k for k in self.routes if k.startswith(prefix)}
            self.assertEqual(len(keys), count)
            self.assertEqual(sum(self.routes[k]["native_rows"] == 0 for k in keys), empty)
            seen = []
            for k in keys:
                r = self.routes[k]
                self.assertIs(r["must_deny"], True)
                self.assertEqual(r["expected_market_rows"]-r["native_rows"], len(r["removed"]))
                for place, index in r["removed"]:
                    self.assertEqual(self.neg[index][col], k)
                    self.assertTrue(0 <= place < r["expected_market_rows"])
                    seen.append(index)
            self.assertEqual(sorted(seen), list(range(9606)))
        self.assertFalse(self.packet["approved"] or self.packet["hosted_observed"] or self.packet["admitted"])

    def test_reporter_and_empty_routes(self):
        for k, r in self.routes.items():
            if not r["native_rows"]:
                app.compare_preview(r, self.neg, self.pages(k))

    def test_pilots(self):
        for sid, expected, native in (("037833100", 9633, 9597), ("49271V100", 1398, 1393),
                                      ("67066G104", 9543, 9508), ("78409V104", 3026, 3016)):
            key = "cusip:"+sid
            r = self.routes[key]
            self.assertEqual((r["expected_market_rows"], r["native_rows"]), (expected, native))
            app.compare_preview(r, self.neg, self.pages(key))

    def test_fail_closed(self):
        key = "cusip:49271V100"
        r = self.routes[key]
        good = self.pages(key)
        for bad in (good[:-1], good+[[]], good[::-1], [good[0][1:]]+good[1:]):
            with self.assertRaises(ValueError):
                app.compare_preview(r, self.neg, bad)
        for field in (0, 1, 3, 5, 6, 7, 8, 9, 10, 11):
            bad = deepcopy(good)
            bad[0][0][field] = None
            with self.assertRaises(ValueError):
                app.compare_preview(r, self.neg, bad)
        bad = deepcopy(r)
        bad["removed"][0][1] += 1
        with self.assertRaises(ValueError):
            app.compare_preview(bad, self.neg, good)

    def test_collision(self):
        row = self.excluded[0]
        with self.assertRaises(ValueError):
            app.route(row[0], 0, [row], [0], self.excluded, {})


if __name__ == "__main__":
    ROOT, DB, OUTPUT = [Path(sys.argv.pop(1)) for _ in range(3)]
    unittest.main(verbosity=2)
