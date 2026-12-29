import json
import sys
import unittest
from pathlib import Path

CS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CS/"scripts"), str(CS.parent/"scripts")]
import prepare_us_fundamental_close_scope59 as m

ROOT = CS/"validation"


def read(key):
    return json.loads((ROOT/(m.P+key+".json")).read_bytes())


def index(panel):
    return {(x["role"], x["period_end"]):x for x in panel["instant_cases"]}


class Close(unittest.TestCase):
    def setUp(self):
        self.a, self.c = read(m.bs.A), read(m.bs.C)
        self.cases = index(self.c)
        self.end = "2025-09-30"
        self.x = self.cases[m.SHARES, self.end]
        instant = m.authenticated(ROOT, m.bs.P, m.parent.RECEIPTS[m.bs.P])
        self.w, = [w for w in instant[m.bs.C]["source_facts"]
                   if w["observation_id"] == self.x["observation_id"]]
        self.raw = self.x["earlier_raw"]+[self.x["raw_preferred"]]

    def check_vector(self):
        return m.vector(self.c["source"], self.w, self.x["raw_preferred"], self.raw, [])

    def test_receipts(self):
        for pin in read("receipt")["panels"]:
            self.assertEqual(dict(path=pin["path"], **m.o.pin((ROOT/pin["path"]).read_bytes())), pin)
        m.authenticated(ROOT, m.parent.P, m.PIN)

    def test_population(self):
        raw = []
        for panel in (self.a, self.c):
            cases = index(panel)
            self.assertEqual(len(cases), 11)
            for x in cases.values():
                raw.extend([x["raw_preferred"]]+x["earlier_raw"]+x["excluded_for_role"])
            ends = sorted([d for k,d in cases if k == m.SHARES], reverse=True)
            self.assertEqual([r for d in ends for r in m.derive(panel["source"], d, cases)], panel["derived_rows"])
        self.assertEqual(len(raw), 68)
        self.assertEqual(len(set(map(m.o.sha, raw))), 68)

    def test_no_resurrection(self):
        self.assertEqual(len(self.raw), 5)
        self.assertEqual(self.check_vector(), self.x)
        self.assertTrue(self.x["expected_ambiguous"])
        self.assertIsNone(self.x["expected_value"])
        self.assertTrue(all(r["value"] == 9906000 for r in self.raw))
        self.raw.pop()
        with self.assertRaisesRegex(ValueError, "latest_set"):
            self.check_vector()

    def test_newer_vintage(self):
        self.raw.append(dict(self.raw[-1], filed="2026-12-22"))
        with self.assertRaisesRegex(ValueError, "latest_set"):
            self.check_vector()

    def test_tied_vintage(self):
        self.raw.append(dict(self.raw[-1], accession=self.raw[0]["accession"]))
        with self.assertRaisesRegex(ValueError, "latest_set"):
            self.check_vector()

    def test_unjustified_precision(self):
        self.w["occurrences"][0]["decimals"] = "0"
        with self.assertRaisesRegex(ValueError, "precision_disagreement"):
            self.check_vector()

    def test_no_rounded_denominator(self):
        for key, hidden in (("2026-09-30", True), ("2025-09-30", False)):
            x = self.cases[m.SHARES, key]
            self.assertEqual(x["precision_evidence"][0]["hidden"], hidden)
            self.assertEqual(x["precision_evidence"][0]["decimals"], "-3")
            self.assertIsNone(x["expected_value"])
        self.assertEqual(len(self.c["derived_rows"]), 6)
        for r in self.c["derived_rows"]:
            self.assertIsNone(r["value"])
            self.assertEqual(r["missing_reason"], m.HELD)
            self.assertFalse(r["valuation_eligible"])

    def test_no_leak(self):
        self.x["expected_value"] = 9906000
        with self.assertRaisesRegex(ValueError, "leak"):
            m.derive(self.c["source"], self.end, self.cases)

    def test_cover_separate(self):
        cover = self.cases["cover_shares", "2026-12-16"]
        self.assertEqual(cover["expected_value"], 10178645)
        self.cases[m.SHARES, self.end] = cover
        with self.assertRaisesRegex(ValueError, "unaligned"):
            m.derive(self.c["source"], self.end, self.cases)

    def test_weighted_average(self):
        self.raw[-1]["tag"] = "WeightedAverageNumberOfDilutedSharesOutstanding"
        with self.assertRaisesRegex(ValueError, "share_concept"):
            self.check_vector()

    def test_alternate_equity(self):
        for end, preferred, alternate in (("2026-10-31", 7806, -176), ("2025-10-31", 6741, -226)):
            x = index(self.a)["equity", end]
            self.assertEqual(x["expected_value"], preferred*10**6)
            self.assertEqual(x["excluded_for_role"][0]["value"], alternate*10**6)
            self.assertFalse(x["expected_ambiguous"])

    def test_values(self):
        for row, (n, d) in zip(self.a["derived_rows"],
                [(7806,281849415), (1847,281849415), (2081,281849415),
                 (6741,283054377), (1789,283054377), (2247,283054377)], strict=True):
            self.assertAlmostEqual(float(row["value"]), n*1e6/d, places=12)
            self.assertFalse(row["valuation_eligible"])

    def test_wrong_currency(self):
        self.raw[-1]["unit"] = "USD"
        with self.assertRaisesRegex(ValueError, "unit"):
            self.check_vector()

    def test_cross_issuer(self):
        self.cases["equity", self.end] = index(self.a)["equity", "2025-10-31"]
        with self.assertRaisesRegex(ValueError, "unaligned"):
            m.derive(self.c["source"], self.end, self.cases)


def probe(candidate, extractor):
    """Optional diagnostic against the pinned pre-fix #420. No SQL, writes or fallback."""
    import ast
    import datetime
    from types import SimpleNamespace
    from unittest.mock import patch

    def pinned(path, sha):
        data = Path(path).read_bytes()
        m.need(m.o.digest(data) == sha, "unexpected_probe_input")
        return ast.parse(data)

    tags = pinned(extractor, "f299ba4f15eb669c234f3d49491b7ebca2172b988c355edd5d32e118e1717979")
    tags.body = [n for n in tags.body if 19 <= n.lineno <= 69]
    scope = dict(dt=datetime)
    exec(compile(tags, extractor, "exec"), scope)
    db = pinned(candidate, "9b4f8d4a8a78e230b1cd7e4ae8af32339e5f1bb274ea6bc96197956d3e5989c5")
    db.body = [n for n in db.body if n.lineno in (463, 464) or
               isinstance(n, ast.FunctionDef) and n.name == "history"]
    exec(compile(db, candidate, "exec"), scope)
    mismatch = []
    total = 0
    with patch.dict(sys.modules, {"ingest_sp1500_fundamentals": SimpleNamespace(TAGS=scope["TAGS"])}):
        for cik in (m.bs.A, m.bs.C):
            for x in read(cik)["instant_cases"]:
                f = x["raw_preferred"]
                raw = [f]+x["excluded_for_role"]+x["earlier_raw"]
                ambiguous = set()

                def execute(sql, args):
                    m.need(args == [cik, f["metric"], f["unit"], x["asof"], x["asof"], x["period_end"]],
                           "unexpected_query")
                    return sorted(raw, key=lambda r: (r["filed"], r["accession"]), reverse=True)

                rows = scope["history"](SimpleNamespace(execute=execute), cik, f["metric"],
                                        "instant", x["asof"], period_end=x["period_end"], ambiguous=ambiguous)
                expected = ([], {x["period_end"]}) if x["expected_ambiguous"] else ([f], set())
                total += 1
                if (rows, ambiguous) != expected:
                    mismatch.append([cik, x["role"], x["period_end"], [r["value"] for r in rows]])
    print(json.dumps(dict(total=total, mismatches=mismatch)))
    return bool(mismatch)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--probe"]:
        sys.exit(probe(*sys.argv[2:]))
    unittest.main()
