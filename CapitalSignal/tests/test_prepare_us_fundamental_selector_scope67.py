"""Run also with CS227_SELECTOR pointing to the pinned #420 script for hold regression."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prepare_us_fundamental_selector_scope67 as m

PATH = Path(os.environ.get("CS227_SELECTOR", m.DEFAULT))
PREFIX = "2026-12-29-us-selector-scope67-"


def receipt(which):
    return json.loads((m.VALIDATION / (PREFIX + which + ".json")).read_bytes())


class InstantSelector(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.native, digest = m.selector(PATH)
        cls.candidate = m.SELECTORS[digest] == m.CANDIDATE
        cls.panels = {p["cik"]: p for _, p in m.panels()}

    def cache(self, cik):
        return self.native.read(m.CACHE / (cik + ".json.gz"))[0]

    def test_full_replay(self):
        report = m.build(m.CACHE, PATH)
        expected = receipt("420" if self.candidate else "main")
        self.assertEqual(json.loads(json.dumps(report)), expected)
        self.assertEqual(report["observations"], dict(source_exact=148, exposed_conflict=4,
                                                       absent_cash_equivalents=4))
        self.assertEqual(sum(report["metrics"].values()), 182)
        self.assertEqual(report["metrics"]["numeric"], 170)
        self.assertEqual(sum(len(p["blocked_by_conflict"]) for p in report["panels"]), 5)
        self.assertIsNone(report["generation"])
        self.assertEqual(report["canonical_admitted"], 0)

    def test_identical_results_and_exact_exclusions(self):
        a, b = receipt("main"), receipt("420")
        for key in ("selector_commit", "selector_sha256"):
            self.assertNotEqual(a.pop(key), b.pop(key))
        self.assertEqual(a, b)
        holds = m.proposed_holds(a["exclusions"])
        self.assertEqual(len(holds), 4)
        for key in holds:
            for i in range(len(key)):
                changed = key[:i] + (None,) + key[i+1:]
                self.assertNotIn(changed, holds)
        a["exclusions"][0]["key"][-1] += 1
        with self.assertRaisesRegex(ValueError, "exclusion pin"):
            m.proposed_holds(a["exclusions"])

    def test_hold_after_ranking_and_earlier_comparative(self):
        # Private module instance only. Exercise the actual candidate hook if present.
        holds = m.proposed_holds(receipt("420")["exclusions"])
        native = self.native
        seen = 0
        for cik, panel in self.panels.items():
            source = m.CacheRows(self.cache(cik))
            for obs in panel["observations"]:
                chosen = m.select(native, source, obs)
                key = tuple(chosen[k] for k in m.KEY) if chosen else None
                held = key in holds
                self.assertEqual(held, obs["missing_reason"] == "original_cache_conflict")
                seen += held
                if not self.candidate:
                    continue
                with patch.dict(native._REVIEWED_INSTANT_SCOPE_HOLDS, holds):
                    for asof in (m.FILED, m.CUTOFF):
                        ambiguous = set()
                        points = native.history(source, cik, obs["role"], "instant", asof, 2,
                                                obs["period_end"], ambiguous)
                        self.assertEqual(points, [] if held or chosen is None else [chosen])
                        self.assertEqual(ambiguous, {obs["period_end"]} if held else set())
                    if held and obs["period_end"] == "2025-12-31":
                        earlier = m.select(native, source, obs, "2026-11-11")
                        self.assertEqual(earlier["filed"], "2026-08-12")
                        self.assertNotEqual(earlier["accession"], chosen["accession"])
        self.assertEqual(seen, 4)

    def test_competing_same_day_accession(self):
        cik = "0001831868"
        cache = self.cache(cik)
        obs = self.panels[cik]["observations"][0]
        cache["fields"][obs["role"]].append(dict(obs["cache_tuple"], accn="other"))
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            m.select(self.native, m.CacheRows(cache), obs)

    def test_cash_and_value_leaks(self):
        p = self.panels["0001831868"]
        obs = next(o for o in p["observations"] if o["cache_tuple"] is None)
        with self.assertRaisesRegex(ValueError, "substitution"):
            m.reconcile(obs, self.cache(p["cik"]), {"tag": "Cash"})
        row = next(r for r in p["metrics"] if r["missing_reason"] == "original_cache_conflict")
        states = dict.fromkeys(row["operand_ids"], "exposed_conflict")
        with self.assertRaisesRegex(ValueError, "conflict leaked"):
            m.dependencies(dict(metrics=[dict(row, value="0", missing_reason=None)]), states)

    def test_no_implicit_generation(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(m.sqlite3, "connect") as connect:
            path = Path(folder) / "current.json"
            raw = json.dumps(dict(database="other.sqlite", sha256="a"*64)).encode()
            path.write_bytes(raw)
            for trusted, message in ((None, "manifest pin"), (m.sha(raw), "sealed name")):
                with self.assertRaisesRegex(ValueError, message), m.sealed(self.native, path, trusted):
                    self.fail()
            with self.assertRaisesRegex(ValueError, "selector pin"):
                m.selector(path)
            connect.assert_not_called()

    def test_unpinned_query_or_cache(self):
        with self.assertRaisesRegex(ValueError, "unexpected selector query"):
            m.CacheRows({}).execute("SELECT * FROM fact", [])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cik = next(iter(self.panels))
            (root / (cik + ".json.gz")).write_bytes((m.CACHE / "0001831868.json.gz").read_bytes())
            with self.assertRaisesRegex(ValueError, "cache pin"):
                m.build(root, PATH)
