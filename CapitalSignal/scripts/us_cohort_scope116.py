"""Cache-only US cohort. Supply extracted batch116 and a fresh output path."""
from datetime import date
import hashlib
import importlib.util
from pathlib import Path
import sys
import time


def implementation():
    path = Path(__file__).with_name("us_windows_scope115.py")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != "f0cf83156120ac095639c9ebba60fb5c0000f3fac918b0b0f9b5b59b1f023d0f":
        raise ValueError("scope115 drift")
    mod = importlib.util.module_from_spec(importlib.util.spec_from_file_location("windows", path))
    exec(compile(data, str(path), "exec"), vars(mod))
    return mod


prev = implementation()
prior, period, base, require = prev.prior, prev.period, prev.base, prev.require
MAIN = "a7c5e1deb8ecf002ac85bcb37a820a577c4519ff"
BASE = "b0ea6ba441684e57b30654a9aded45387d6684c1"
VERSION = "cs227.us.116.1"
PIN = "ec1bd13fb5f7cae00e2a465c6ce1f22857ce90bccb285e88893f909d25af0e8d"
OFFSET = {"0000029644": (8, 1), "0000056679": (5, 2), "0000072741": (1, 2),
          "0000100591": (2, 3), "0000110621": (6, 1), "0000716314": (4, 2),
          "0000723254": (6, 1), "0000723531": (6, 2), "0000724910": (4, 2)}
ANNUAL_LAST = {"0000022444": 9, "0000356309": 10, "0000711404": 11, "0000730263": 8}
JAN = "2026-01-31 2025-02-01 2024-02-03 2023-01-28 2022-01-29 2021-01-30 2020-02-01"
WEEKS = {
    "0000016160": (1, "2026-05-30 2025-05-31 2024-06-01 2023-06-03 2022-05-28 2021-05-29 2020-05-30"),
    "0000027419": (3, JAN), "0000039911": (3, JAN), "0000056873": (3, JAN), "0000075288": (3, JAN),
    "0000042888": (3, "2025-12-26 2024-12-27 2023-12-29 2022-12-30 2021-12-31 2020-12-25 2019-12-27"),
    "0000049754": (3, "2025-12-28 2024-12-29 2023-12-31"),
    "0000055135": (3, "2025-12-28 2024-12-29 2023-12-31 2023-01-01 2022-01-02 2021-01-03 2019-12-29"),
    "0000069891": (2, "2026-05-02 2025-05-03 2024-04-27 2023-04-29 2022-04-30 2021-05-01 2020-05-02"),
    "0000090896": (2, "2026-03-28 2025-03-29 2024-03-30 2023-04-01 2022-04-02 2021-04-03"),
    "0000105418": (3, "2025-12-27 2024-12-28 2023-12-30 2022-12-31 2021-12-25 2020-12-26 2019-12-28"),
    "0000315189": (3, "2026-11-01 2025-11-02 2024-10-27 2023-10-29 2022-10-30 2021-10-31 2020-11-01"),
}
TRAILING = set(ANNUAL_LAST) | {"0000315189"}
IRREGULAR = "0000076605"


def windows(cik):
    if cik == "0000096223":
        # November FY and Aug Q3. Its trailing year begins in the prior calendar year.
        p, q = prior.ORDINARY(cik)
        return {k: tuple(period.shift(date.fromisoformat(d), -1).isoformat() if i == 0
                         else (period.shift(date.fromisoformat(d)+period.DAY, -1)-period.DAY).isoformat()
                         for i, d in enumerate(bounds)) for k, bounds in p.items()}, q
    if cik == IRREGULAR:
        return prev.windows(cik)
    p, q = prior.windows(cik)
    if cik == "0000056873":
        # This fiscal calendar uses 16, 12 and 12 weeks, not three 13-week quarters.
        for i in range(3):
            start = date.fromisoformat(p[f"q1_{i}"][0])
            for n, weeks in enumerate((16, 12, 12), 1):
                stop = start + weeks*7*period.DAY
                p[f"q{n}_{i}"] = start.isoformat(), (stop-period.DAY).isoformat()
                start = stop
    if cik == "0000315189":
        p.update(q1_1=("2024-10-28", "2025-01-26"), q2_1=("2025-01-27", "2025-04-27"),
                 q3_1=("2025-04-28", "2025-07-27"))
    return p, q


class Cohort(period.Fiscal):
    def __init__(self, scope, db, facts, current):
        super().__init__(scope, db, facts, current)
        self.week = self.cik in TRAILING
        require(self.week == (self.periods["fy0"][1] >= self.periods[self.anchor][1]), "annual order")
        for key in ("fy3", "fy5"):
            self.periods.setdefault(key, (None, None))

    def calculate(self, name, k):
        if k in ("fy3", "fy5") and not self.periods[k][0]:
            return base.point(reason="unconfirmed_fiscal_calendar")
        if self.cik == "0000049754" and k in ("fy1", "q3_1", "ttm0", "ttm1"):
            return base.point(reason="competing_fiscal_anchors")
        if self.cik == IRREGULAR and k.startswith("ttm"):
            return base.point(reason="irregular_week_bridge")
        if self.cik == "0000069891" and k == "ttm1":
            return base.point(reason="53_week_base")
        return super().calculate(name, k)

    def build(self):
        for i in (0, 1):
            end = self.periods[f"q{self.last}_{i}"][1]
            if self.week:
                bounds = self.periods[f"fy{i}"]
                require(end <= bounds[1], "FY trailing anchor")
            elif self.cik in ("0000049754", IRREGULAR):
                bounds = None, end
            else:
                start = date.fromisoformat(self.periods[f"q{self.last}_{i+1}"][1])+period.DAY
                year = self.periods[f"fy{i}"]
                length = base.days(start.isoformat(), end)
                require(self.periods[f"q1_{i+1}"][0] == year[0] and
                        date.fromisoformat(year[1])+period.DAY == date.fromisoformat(self.periods[f"q1_{i}"][0])
                        and (364 <= length <= 366 or
                             (self.cik == "0000069891" and i == 1 and length == 371)), "fiscal continuity")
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


def frame_changes(issuer):
    """Link the two full source keys when only the optional SEC frame disappeared.
    The #84 set comparison still includes both records for reversible inspection.
    """
    matches = []
    for old_id, old in issuer["prior_only"].items():
        current = dict(old, frame="")
        candidates = [ref for ref, row in issuer["next_only"].items() if row == current]
        require(old["frame"] and len(candidates) == 1, "unexplained incumbent removal")
        matches.append(dict(inc=old_id, new=candidates[0], prior_frame=old["frame"]))
    require(len({r["new"] for r in matches}) == len(matches), "frame collision")
    return matches


def build(root):
    with base.patch.object(prior, "PIN", PIN):
        proof = prior.inventory(root)
    pins = {key: v[2] for key, v in proof.items()}
    cohort = sorted({k.split("/")[0] for k in pins if k.startswith("0")})
    require(len(cohort) == 64 and len(proof) == 260 and not set(cohort) & period.PILOTS.keys(), "scope")
    held = [h for c in cohort if (h := prior.screen(root, c, pins))]
    valid = sorted(set(cohort) - {v["cik"] for v in held})
    require(len(valid) == 58, "quarantine")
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
                   "Hold transition comparisons and irregular bridges. Reject 53-week bases.",
                   ttm="Latest FY when newer, otherwise FY minus prior YTD plus current YTD. "
                       "Tie six and nine months to quarters. Never subtract EPS.",
                   qoq="Prior discrete quarter as base. Q1 requires FY less tied 9M. No EPS subtraction.")
    with base.patch.multiple(prior, ANNUAL_LAST=ANNUAL_LAST, WEEKS=WEEKS,
                             FY_TRAILING=TRAILING), base.patch.multiple(
            prev, IRREGULAR=IRREGULAR), base.patch.multiple(
            period, OFFSET=OFFSET, windows=windows, VERSION=VERSION), base.patch.multiple(
            base, PINS=pins, COHORT=valid, VERSION=VERSION, MAIN=MAIN, BASE=BASE, reader=prev.reader,
            CATALOG=catalog, Calculation=Cohort):
        result = base.build(root)
    for batch in result["issuers"]:
        batch["frame_changes"] = frame_changes(batch)
    result.update(git_proof=proof, proof_sha256=PIN, pilot_annual_quarterly=pilots, quarantined=held,
                  denominator=dict(screened=len(cohort), calculated=len(valid), rejected=len(held),
                                   rank_first=106, rank_last=169))
    return result


if __name__ == "__main__":
    start = time.perf_counter()
    raw = base.reader().encode(build(Path(sys.argv[1])))
    with Path(sys.argv[2]).open("xb") as out:
        out.write(raw)
    print(base.digest(raw), len(raw), round(time.perf_counter()-start, 5))
