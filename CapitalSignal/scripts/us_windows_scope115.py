"""Restricted US windows for the #84 selector, including quarterly-only issuers.
Run with an extracted batch115 directory and a new output path. No database or network.
"""
from datetime import date
import hashlib
import importlib.util
from pathlib import Path
import sys
import time


def implementation():
    p = Path(__file__).with_name("us_alignment_scope114.py")
    data = p.read_bytes()
    if hashlib.sha256(data).hexdigest() != "57a54d8e40d13d7f3f56e0e87d3d840c8d00bdfc2fd709b4f51beeac674c087b":
        raise ValueError("scope114 drift")
    mod = importlib.util.module_from_spec(importlib.util.spec_from_file_location("alignment", p))
    exec(compile(data, str(p), "exec"), vars(mod))
    return mod


prior = implementation()
period = prior.period
base = prior.base
require = base.require
MAIN = "31c0e3ee1d43a2e28b031448c1ff04a48aee821e"
BASE = "413cf31d676903977274e314e031072f36a64521"
VERSION = "cs227.us.115.1"
PIN = "108adb758f98ce20995bfc9adb4ed9e3ed32482192fac119423debf58e1312fc"
NO_FY = {"0002065636", "0002078008", "0002083632", "0002104052", "0002104204"}
CHANGE = "0002011641"
IRREGULAR = "0000913142"
OFFSET = {"0000012659": (7, 1), "0000900075": (8, 1),
          "0000918646": (4, 2), "0001676238": (2, 3)}
ANNUAL_LAST = {"0000006955": 9, "0001041803": 9}
WEEKS = {
    "0001546417": (3, "2025-12-28 2024-12-29 2023-12-31 2022-12-25 2021-12-26 2020-12-27 2019-12-29"),
    "0001681622": (3, "2026-10-02 2025-10-03 2024-09-27 2023-09-29 2022-09-30 2021-10-01 2020-10-02"),
}
ORIGINAL = base.reader
FILED_QUERY = ("SELECT max(period_end) FROM filed_statement WHERE cik=? AND period_type=? "
               "AND filed<=? AND period_end<=?")


def reader():
    # The two pinned filed_statement trees contain the four pilots only.
    # Let main select its own unavailable view, with all 40 reasons intact.
    scope = ORIGINAL()

    class NoFiledRows(scope.Facts):
        def execute(self, sql, args):
            if sql == FILED_QUERY:
                require(scope.CIK not in period.PILOTS and scope.CIK not in db_pilots
                        and args[0] == scope.CIK and args[1] in ("annual", "quarterly")
                        and args[2] == args[3] <= base.ASOF, "filed lookup")
                return self
            return super().execute(sql, args)

        def fetchone(self):
            return (None,)

    db_pilots = set()

    def normalized(db, facts, freq, cutoff):
        db_pilots.update(db.FILED_BALANCE_PILOTS)
        require(scope.CIK not in period.PILOTS and scope.CIK not in db_pilots, "filed pilot")
        return db.normalized_statements(facts, scope.CIK, freq, cutoff)

    scope.Facts = NoFiledRows
    scope.normalized = normalized
    return scope


def windows(cik):
    p, q = prior.windows(cik)
    if cik in NO_FY:
        p = {k: v for k, v in p.items() if k.startswith("q")}
        p["fy0"] = None, None
    elif cik == CHANGE:
        p = {k: v for k, v in p.items() if k.startswith("q")}
        p["fy0"] = "2024-08-01", "2025-07-31"
    elif cik == IRREGULAR:
        p.update(q1_0=("2026-01-01", "2026-03-29"), q2_0=("2026-03-30", "2026-06-28"),
                 q3_0=("2026-06-29", "2026-09-27"), q1_1=("2025-01-01", "2025-03-30"),
                 q2_1=("2025-03-31", "2025-06-29"), q3_1=("2025-06-30", "2025-09-28"))
        for j in range(1, 4):
            del p[f"q{j}_2"]
    elif cik == "0001681622":
        # Extra week occurred in fiscal Q1. Never slide prior Q3 by a week.
        p.update(q1_1=("2024-09-28", "2025-01-03"), q2_1=("2025-01-04", "2025-04-04"),
                 q3_1=("2025-04-05", "2025-07-04"))
    return p, q


class Windows(period.Fiscal):
    def __init__(self, scope, db, facts, current):
        super().__init__(scope, db, facts, current)
        self.week = self.cik in ANNUAL_LAST or self.cik == "0001681622"
        if self.cik in NO_FY:
            require(current["annual"]["period_end"] is None and current["annual"]["coverage"]["available"] == 0,
                    "annual coverage changed")
            for row in self.lines:
                if row["period"] == "fy0":
                    require(row["review_value"] is None and not row["input_ids"], "annual leakage")
                    row["reason"] = "missing_annual_anchor"
        if self.cik in NO_FY or self.cik == CHANGE:
            for k in ("fy1", "fy3", "fy5"):
                self.periods[k] = None, None

    def calculate(self, name, k):
        if self.cik in NO_FY and k.startswith(("fy", "ttm")):
            return base.point(reason="missing_annual_anchor")
        if self.cik == CHANGE and (k.startswith("ttm") or k in ("fy1", "fy3", "fy5", "q3_1")):
            return base.point(reason="fiscal_year_transition")
        if self.cik == IRREGULAR and k.startswith("ttm"):
            return base.point(reason="irregular_week_bridge")
        return super().calculate(name, k)

    def build(self):
        for i in (0, 1):
            end = self.periods[f"q{self.last}_{i}"][1]
            if self.week:
                bounds = self.periods[f"fy{i}"]
                require(end <= bounds[1], "FY trailing anchor")
            elif self.cik in NO_FY or self.cik in (CHANGE, IRREGULAR):
                bounds = None, end
            else:
                start = date.fromisoformat(self.periods[f"q{self.last}_{i+1}"][1])+period.DAY
                year = self.periods[f"fy{i}"]
                require(self.periods[f"q1_{i+1}"][0] == year[0] and
                        date.fromisoformat(year[1])+period.DAY == date.fromisoformat(self.periods[f"q1_{i}"][0])
                        and 364 <= base.days(start.isoformat(), end) <= 366, "fiscal continuity")
                bounds = start.isoformat(), end
            self.periods[f"ttm{i}"] = bounds
        rows = []
        for name in (*base.BASES, "free_cash_flow", *base.RATIOS):
            for now, prev in (("fy0", "fy1"), (self.anchor, f"q{self.last}_1"), ("ttm0", "ttm1")):
                self.emit(rows, name, now, "actual")
                self.emit(rows, name, now, "yoy", prev)
            self.emit(rows, name, self.anchor, "qoq", "q4_1" if self.last == 1 else f"q{self.last-1}_0")
            if name not in base.RATIOS:
                for years in (1, 3, 5):
                    self.emit(rows, name, "fy0", f"cagr_{years}y", f"fy{years}", years)
        require(len(rows) == len({tuple(r["key"]) for r in rows}) == 108, "metric coverage")
        return rows


def build(root):
    with base.patch.object(prior, "PIN", PIN):
        proof = prior.inventory(root)
    pins = {key: v[2] for key, v in proof.items()}
    cohort = sorted({k.split("/")[0] for k in pins if k.startswith("0")})
    require(len(cohort) == 48 and len(proof) == 196 and not set(cohort) & period.PILOTS.keys(), "scope")
    held = [h for c in cohort if (h := prior.screen(root, c, pins))]
    valid = sorted(set(cohort) - {v["cik"] for v in held})
    require(len(valid) == 43 and NO_FY <= set(valid), "quarantine")
    pilots = {}
    for cik, target in period.PILOTS.items():
        path = "pilots/"+cik+".json"
        v = base.load(root, path, pins[path])
        actual = [sum(bool(r["observation"]) for group in v["views"][f]["normalized"]["statements"].values()
                      for r in group) for f in ("annual", "quarterly")]
        require(v["issuer"]["cik"] == cik and v["generation"]["source_revision"] == base.INC
                and actual == target, "pilot")
        pilots[cik] = actual
    catalog = dict(base.CATALOG, fiscal="No annual anchor means no FY, CAGR or trailing value. "
                   "Hold transition comparisons and irregular bridges. Reject 53-week bases.",
                   ttm="Latest FY when newer, otherwise FY minus prior YTD plus current YTD. "
                       "Tie six and nine months to quarters. Never subtract EPS.",
                   qoq="Prior discrete quarter as base. Q1 requires FY less tied 9M. No EPS subtraction.")
    with base.patch.multiple(prior, ANNUAL_LAST=ANNUAL_LAST, WEEKS=WEEKS,
                             FY_TRAILING=set(ANNUAL_LAST) | {"0001681622"}), base.patch.multiple(
            period, OFFSET=OFFSET, windows=windows, VERSION=VERSION), base.patch.multiple(
            base, PINS=pins, COHORT=valid, VERSION=VERSION, MAIN=MAIN, BASE=BASE, reader=reader,
            CATALOG=catalog, Calculation=Windows):
        result = base.build(root)
    result.update(git_proof=proof, proof_sha256=PIN, pilot_annual_quarterly=pilots, quarantined=held,
                  denominator=dict(screened=len(cohort), calculated=len(valid), rejected=len(held),
                                   rank_first=58, rank_last=105))
    return result


if __name__ == "__main__":
    start = time.perf_counter()
    raw = base.reader().encode(build(Path(sys.argv[1])))
    with Path(sys.argv[2]).open("xb") as out:
        out.write(raw)
    print(base.digest(raw), len(raw), round(time.perf_counter()-start, 5))
