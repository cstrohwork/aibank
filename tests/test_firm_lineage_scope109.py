"""Requires the isolated private Scope109 inputs and actual immutable successor."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import firm_lineage_scope109 as app

ROOT = None
OUTPUT = "e5f4d9581dd0f34a647ed6f25042b5a04f116e4499b99cc987a04669298290a2"


class Lineage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if ROOT is None:
            raise unittest.SkipTest("requires retained firm evidence")
        cls.packet = app.build(ROOT, DB)
        cls.reports = json.loads((ROOT/"86-reports.json").read_bytes())
        cls.lines = {(x["accession"], x["ordinal"]): x for x in app.streams(ROOT, "86-lines.jsonl.gz")}
        cls.examples = {}
        for event in app.streams(ROOT, "86-events.jsonl.gz"):
            cls.examples.setdefault(event["status"], event)

    def test_frozen(self):
        self.assertEqual(app.sha(app.encode(self.packet)), OUTPUT)
        self.assertEqual(sum(self.packet["counts"].values()), 110223)
        self.assertEqual(sum(self.packet["excluded"].values()), 1343)
        self.assertFalse(self.packet["approved"] or self.packet["admitted"])
        self.assertTrue(self.packet["must_deny"])

    def test_clock_relation(self):
        holds = {row[2] for row in json.loads((ROOT/"negative.json").read_bytes())}
        rows = self.packet["review"]
        self.assertEqual(len(rows), 1570)
        self.assertEqual(len({tuple(r[:2]) for r in rows}), len(rows))
        self.assertEqual([r[:2] for r in rows], self.packet["inverse_keys"])
        target = {}
        for _, _, _, _, a, ordinals, sid, _, status, collision, reasons in self.packet["groups"]:
            self.assertEqual(collision, sid in holds)
            if not collision and not reasons:
                for j in ordinals:
                    target[a, j] = status
        self.assertEqual(Counter(target.values()), {"amended": 881, "unchanged": 446, "new": 243})
        with app.open_verified(DB, app.prior.PHYSICAL) as db:
            for a, j, kind, first, latest, stamp, raw in rows:
                self.assertEqual(kind, "replace")
                sid, day = db.execute("SELECT security_id,filing_date FROM positions WHERE accession=? "
                                      "AND source_row=?", (a, j)).fetchone()
                self.assertNotIn(sid, holds)
                status = target.pop((a, j))
                self.assertEqual(first == day, status == "new")
                self.assertEqual(latest, day if status == "amended" else None)
                self.assertIn(stamp[-6:], ("-04:00", "-05:00"))
                self.assertEqual(len(raw), 64)
            self.assertEqual(db.execute("SELECT count(*) FROM position_disclosure").fetchone(), (98,))
        self.assertEqual(target, {})

    def test_removals_are_not_positions(self):
        removed = self.packet["removed_events"]
        self.assertEqual(len(removed), 1550)
        self.assertEqual(sum(x[-1] for x in removed), 1121)
        pairs = {(g[4], g[6]) for g in self.packet["groups"] if g[5]}
        for o, j, a, sid, owner, first, latest, stamp, held in removed:
            self.assertNotIn((a, sid), pairs)
            self.assertLess(first, latest)

    def test_dates(self):
        for status in ("new", "unchanged", "amended", "removed", "unresolved"):
            event = self.examples[status]
            self.assertEqual(app.validate_event(event, self.reports, self.lines), status)
            for key in ("first_public_filed_on", "latest_public_update_on", "trade_date", "position_effective_date"):
                with self.assertRaises(ValueError):
                    app.validate_event(dict(event, **{key: "2026-09-30"}), self.reports, self.lines)

    def test_class_and_amount(self):
        event = self.examples["unchanged"]
        key = event["observed"], event["current"][0]
        for name in ("title", "discretion", "manager", "security_id", "value", "shares"):
            lines = self.lines.copy()
            lines[key] = dict(lines[key], **{name: "-1"})
            with self.assertRaises(ValueError):
                app.validate_event(event, self.reports, lines)

    def test_nonunique_and_order(self):
        event = deepcopy(self.examples["amended"])
        event["chain"].append(event["observed"])
        with self.assertRaises(ValueError):
            app.validate_event(event, self.reports, self.lines)
        event["chain"].pop()
        reports = deepcopy(self.reports)
        reports[event["original"]]["sec_acceptance_header"] = reports[event["observed"]]["sec_acceptance_header"]
        with self.assertRaises(ValueError):
            app.validate_event(event, reports, self.lines)


if __name__ == "__main__":
    ROOT, DB = [Path(sys.argv.pop(1)) for _ in range(2)]
    unittest.main(verbosity=2)
