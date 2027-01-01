"""Private Scope117 US cache handoff. No acquisition or database."""
from datetime import date
import hashlib
import importlib.util
from pathlib import Path
import sys
import time


def implementation():
    path = Path(__file__).with_name("us_cohort_scope116.py")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != "3c14b205efbd42c12b6befdf6610671135979280145fb8e009272021501cc238":
        raise ValueError("scope116 drift")
    mod = importlib.util.module_from_spec(importlib.util.spec_from_file_location("cohort", path))
    exec(compile(data, str(path), "exec"), vars(mod))
    return mod


cohort116 = implementation()
prev, prior, period = cohort116.prev, cohort116.prior, cohort116.period
base, require = cohort116.base, cohort116.require
MAIN = "d404790742e9a82faea8798686d72a71a44f9fcd"
BASE = "4a2eaab1370e3b9ff736d36c46d6ea8ef3b3d72f"
VERSION = "cs227.us.117.1"
PIN = "7140642b1d9c6d809e165484f6d1c1ee8bec5bfa8bdc06b0d477653013550644"
OFFSET = {"0000763532": (7, 1), "0000769397": (2, 3), "0000812011": (8, 1),
          "0000821002": (2, 3), "0000889971": (7, 1), "0000906107": (1, 2),
          "0000910521": (4, 2), "0000924805": (4, 2), "0000927653": (4, 2),
          "0000946581": (4, 2), "0001004980": (1, 2)}
Q4 = "0000907471"
NO_FY = "0000899715"
EXTRA = "0001002047"
SHORT = "0000866787"
ANNUAL_LAST = {"0000771497": 11, "0000857005": 10, "0000884614": 10,
               "0000886206": 9, Q4: 10}
DEC = "2025-12-28 2024-12-29 2023-12-31 2022-12-25 2021-12-26 2020-12-27 2019-12-29"
WEEKS = {
    "0000764401": (3, "2026-10-03 2025-09-27 2024-09-28 2023-09-30 2022-10-01 2021-10-02 2020-10-03"),
    "0000768899": (3, DEC), "0000802481": (3, DEC),
    "0000794367": (3, cohort116.JAN), "0000832988": (3, cohort116.JAN),
    "0000885245": (3, cohort116.JAN), "0000885639": (3, cohort116.JAN),
    "0000829224": (3, "2026-09-27 2025-09-28 2024-09-29 2023-10-01 2022-10-02 2021-10-03 2020-09-27"),
    "0000864749": (3, "2026-01-02 2025-01-03 2023-12-29 2022-12-30 2021-12-31 2021-01-01 2020-01-03"),
    SHORT: (1, "2026-08-29 2025-08-30 2024-08-31 2023-08-26 2022-08-27 2021-08-28 2020-08-29"),
    "0000936395": (3, "2026-10-31 2025-11-01 2024-11-02 2023-10-28 2022-10-29 2021-10-30 2020-10-31"),
    EXTRA: (2, "2026-04-24 2025-04-25 2024-04-26 2023-04-28 2022-04-29 2021-04-30"),
    "0001003078": (3, "2026-08-29 2025-08-30 2024-08-31 2023-09-02 2022-09-03 2021-08-28 2020-08-29"),
    "0001013488": (3, "2025-12-30 2024-12-31 2024-01-02 2023-01-03 2021-12-28 2020-12-29 2019-12-31"),
}
LONG = {("0000864749", 1), (EXTRA, 0)}
TRAILING = set(ANNUAL_LAST) | {"0000764401", "0000829224", "0000936395", "0001003078"}


def windows(cik):
    p, last = prior.windows(cik)
    if cik == NO_FY:
        return {**{k: v for k, v in p.items() if k.startswith("q")}, "fy0": (None, None)}, last
    if cik == Q4:
        for i in (0, 1):
            p[f"q4_{i}"] = f"{2026-i}-07-01", f"{2026-i}-09-30"
        return p, 4
    if cik == "0000876167":
        # November fiscal year-end. Shift exclusive ends to avoid clipping February.
        p = {k: (period.shift(date.fromisoformat(a), -1).isoformat(),
                 (period.shift(date.fromisoformat(b)+period.DAY, -1)-period.DAY).isoformat())
             for k, (a, b) in p.items()}
    if cik == SHORT:
        for i in range(3):
            start = date.fromisoformat(p[f"q1_{i}"][0])
            for q in range(1, 4 if i == 1 else 2):
                stop = start + 84*period.DAY
                p[f"q{q}_{i}"] = start.isoformat(), (stop-period.DAY).isoformat()
                start = stop
        p["q4_1"] = "2025-05-11", "2025-08-30"
    if cik == EXTRA:
        p.update(q1_0=("2026-04-25", "2026-07-31"), q2_0=("2026-08-01", "2026-10-30"))
    return p, last


class Calendar(prev.Windows):
    def __init__(self, scope, db, facts, current):
        super().__init__(scope, db, facts, current)
        self.week = self.cik in TRAILING
        if self.cik != NO_FY:
            require(self.week == (self.periods["fy0"][1] >= self.periods[self.anchor][1]), "FY order")
        if self.cik == EXTRA:
            self.periods["fy5"] = None, None

    def calculate(self, name, k):
        if k.startswith("ttm") and self.periods[k][0] and base.days(*self.periods[k]) == 371:
            return base.point(reason="53_week_bridge")
        if self.cik == EXTRA and k == "fy5":
            return base.point(reason="unconfirmed_fiscal_calendar")
        if self.cik == Q4 and k.startswith("q4"):
            return base.point(reason="annual_filing_quarter")
        if self.cik == SHORT and k == "q4_1":
            return base.point(reason="unequal_quarter_length")
        return super().calculate(name, k)

    def emit(self, rows, name, k, calc, prior=None, years=1):
        super().emit(rows, name, k, calc, prior, years)
        if self.cik == EXTRA and calc == "qoq":
            rows[-1].update(value=None, review_value=None, reason="unequal_quarter_length", status="held")


    def build(self):
        for i in (0, 1):
            end = self.periods[f"q{self.last}_{i}"][1]
            if self.week:
                bounds = self.periods[f"fy{i}"]
                require(end <= bounds[1], "FY trailing anchor")
            elif self.cik == NO_FY:
                bounds = None, end
            else:
                start = date.fromisoformat(self.periods[f"q{self.last}_{i+1}"][1])+period.DAY
                year = self.periods[f"fy{i}"]
                length = base.days(start.isoformat(), end)
                require(self.periods[f"q1_{i+1}"][0] == year[0] and
                        date.fromisoformat(year[1])+period.DAY == date.fromisoformat(self.periods[f"q1_{i}"][0])
                        and (length == 371 if (self.cik, i) in LONG else 364 <= length <= 366), "fiscal continuity")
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
    require(len(cohort) == 96 and len(proof) == 388 and not set(cohort) & period.PILOTS.keys(), "scope")
    held = [h for c in cohort if (h := prior.screen(root, c, pins))]
    valid = sorted(set(cohort) - {v["cik"] for v in held})
    require(len(valid) == 81, "quarantine")
    pilots = {}
    for cik, target in period.PILOTS.items():
        path = "pilots/"+cik+".json"
        v = base.load(root, path, pins[path])
        actual = [sum(bool(r["observation"]) for group in v["views"][f]["normalized"]["statements"].values()
                      for r in group) for f in ("annual", "quarterly")]
        require(v["issuer"]["cik"] == cik and v["generation"]["source_revision"] == base.INC
                and actual == target, "pilot")
        pilots[cik] = actual
    catalog = dict(base.CATALOG, fiscal="Hold unconfirmed calendars and competing anchors. "
                   "Hold irregular bridges. Reject 53-week bases and 53-week trailing intervals.",
                   ttm="Latest FY when newer, otherwise FY minus prior YTD plus current YTD. "
                       "Tie six and nine months to quarters. Never subtract EPS.",
                   qoq="Prior discrete quarter as base. Q1 requires FY less tied 9M. Hold unequal weeks and 10-K Q4. No EPS subtraction.")
    with base.patch.multiple(prior, ANNUAL_LAST=ANNUAL_LAST, WEEKS=WEEKS,
                             FY_TRAILING=TRAILING), base.patch.multiple(
            prev, NO_FY={NO_FY}), base.patch.multiple(
            period, OFFSET=OFFSET, windows=windows, VERSION=VERSION), base.patch.multiple(
            base, PINS=pins, COHORT=valid, VERSION=VERSION, MAIN=MAIN, BASE=BASE, reader=prev.reader,
            CATALOG=catalog, Calculation=Calendar):
        result = base.build(root)
    for batch in result["issuers"]:
        batch["frame_changes"] = cohort116.frame_changes(batch)
    result.update(git_proof=proof, proof_sha256=PIN, pilot_annual_quarterly=pilots, quarantined=held,
                  denominator=dict(screened=len(cohort), calculated=len(valid), rejected=len(held),
                                   rank_first=170, rank_last=265))
    return result


if __name__ == "__main__":
    start = time.perf_counter()
    raw = base.reader().encode(build(Path(sys.argv[1])))
    with Path(sys.argv[2]).open("xb") as out:
        out.write(raw)
    print(base.digest(raw), len(raw), round(time.perf_counter()-start, 5))
