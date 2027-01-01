"""Scope120. Offline calculation, no SQL engine or acquisition. INPUT_DIR NEW_JSON."""
from datetime import date
import hashlib
import importlib.util
from pathlib import Path
import sys
import time


def implementation():
    path = Path(__file__).with_name("us_anchor_scope119.py")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != "52ad9f4c73e4be178049ac73bbfd25cd1b8d9e1e8a02eefa8cd0e346dc52d4d2":
        raise ValueError("scope119 drift")
    module = importlib.util.module_from_spec(importlib.util.spec_from_file_location("anchors", path))
    exec(compile(data, str(path), "exec"), vars(module))
    return module


anchors = implementation()
schema, prior, period, prev = anchors.schema, anchors.prior, anchors.period, anchors.prev
base, require = schema.base, schema.require
MAIN = "3a959962ebe870df0385a269e71b0af9f32876bb"
BASE = "4e60c0ab2d0472704bffbc8cd97eb220eed09299"
VERSION = "cs227.us.120.1"
PIN = "84d4b30f645cd159816f899393234ba1a2ab13b05dcb70095b0ef6d96b19c819"
OFFSET = {"0000065984": (1, 1), "0000067347": (4, 2), "0000078749": (4, 2),
          "0000091419": (5, 2), "0000102037": (4, 2), "0000107140": (5, 2),
          "0000107263": (1, 2), "0000317788": (4, 2)}
ANNUAL_LAST = {"0000070145": 10, "0000072331": 11, "0000080420": 10,
               "0000105132": 9, "0000357294": 11}
MARCH = "2026-03-28 2025-03-29 2024-03-30 2023-04-01 2022-04-02 2021-04-03 2020-03-28"
WEEKS = {
    "0000065270": (2, "2026-05-02 2025-05-03 2024-04-27 2023-04-29 2022-04-30 2021-05-01 2020-05-02"),
    "0000066382": (1, "2026-05-30 2025-05-31 2024-06-01 2023-06-03 2022-05-28 2021-05-29 2020-05-30"),
    "0000067215": (3, "2026-01-31 2025-01-25 2024-01-27 2023-01-28 2022-01-29 2021-01-30 2020-01-25"),
    "0000067887": schema.WEEKS["0001589526"], "0000100493": schema.WEEKS["0001589526"],
    "0000077476": (3, anchors.DEC), "0000200406": schema.WEEKS["0001650729"],
    "0000278166": (2, MARCH), "0000313143": (2, MARCH),
}
TRAILING = set(ANNUAL_LAST) | {"0000067887", "0000100493"}
Q4 = "0000080420"
GAP = "0000088948"
# Q3 ends, newest first. Keep the two anchor years and their own Q1 starts.
MIXED = {
    "0000073309": ("2026-10-03", "2025-10-04"),
    "0000078003": ("2026-09-27", "2025-09-28"),
    "0000080172": ("2026-10-04", "2025-09-28"),
    "0000088121": ("2026-10-03", "2025-09-27"),
    "0000097210": ("2026-09-27", "2025-09-28"),
    "0000097745": ("2026-09-26", "2025-09-27"),
    "0000103730": ("2026-10-03", "2025-09-27"),
}


def windows(cik):
    p, last = prior.windows(cik)
    if cik == GAP:
        # No eligible March 2026 annual anchor. A proxy period cannot bridge it.
        p = {f"fy{i}": (f"{2025-i}-04-01", f"{2026-i}-03-31") for i in range(6)}
        p.update(q1_0=("2026-04-01", "2026-06-27"), q2_0=("2026-06-28", "2026-09-26"),
                 q1_1=("2025-04-01", "2025-06-28"), q2_1=("2025-06-29", "2025-09-27"))
        return p, 2
    if cik == Q4:
        for i in (0, 1):
            p[f"q4_{i}"] = f"{2026-i}-07-01", f"{2026-i}-09-30"
        return p, 4
    if cik == "0000067887":
        p.update(q1_0=("2025-09-28", "2026-01-03"), q2_0=("2026-01-04", "2026-03-28"))
    if cik == "0000077476":
        for i in range(3):
            start = date.fromisoformat(p[f"q1_{i}"][0])
            for q in range(1, 4):
                stop = start + 84*period.DAY
                p[f"q{q}_{i}"] = start.isoformat(), (stop-period.DAY).isoformat()
                start = stop
    if cik in MIXED:
        for i, anchor in enumerate(MIXED[cik]):
            stop = date.fromisoformat(anchor)+period.DAY
            for q in (3, 2, 1):
                start = stop-91*period.DAY if q > 1 else date(2026-i, 1, 1)
                p[f"q{q}_{i}"] = start.isoformat(), (stop-period.DAY).isoformat()
                stop = start
        for q in range(1, 4):
            del p[f"q{q}_2"]
    return p, last


class Calendar(period.Fiscal):
    def __init__(self, scope, db, facts, current):
        super().__init__(scope, db, facts, current)
        self.week = self.cik in TRAILING
        require(self.week == (self.periods["fy0"][1] >= self.periods[self.anchor][1]), "FY order")

    def calculate(self, name, k):
        if self.cik == Q4 and k.startswith("q4"):
            return base.point(reason="annual_filing_quarter")
        if k.startswith("ttm"):
            if self.cik == GAP:
                return base.point(reason="missing_intervening_fy")
            if self.cik in MIXED:
                return base.point(reason="irregular_bridge")
            if base.days(*self.periods[k]) == 371:
                return base.point(reason="53_week_bridge")
        return super().calculate(name, k)

    def emit(self, rows, name, k, calc, prior=None, years=1):
        super().emit(rows, name, k, calc, prior, years)
        if prior and k.startswith("q"):
            days = [base.days(*self.periods[key]) for key in (k, prior)]
            if abs(days[0]-days[1]) > 3:
                rows[-1].update(review_value=None, reason="unequal_quarter_duration", status="held")

    def build(self):
        for i in (0, 1):
            end = self.periods[f"q{self.last}_{i}"][1]
            if self.week:
                bounds = self.periods[f"fy{i}"]
                require(end is None or end <= bounds[1], "FY trailing anchor")
            elif self.cik in set(MIXED) | {GAP}:
                bounds = None, end
            else:
                start = date.fromisoformat(self.periods[f"q{self.last}_{i+1}"][1])+period.DAY
                year = self.periods[f"fy{i}"]
                length = base.days(start.isoformat(), end)
                require(self.periods[f"q1_{i+1}"][0] == year[0] and
                        date.fromisoformat(year[1])+period.DAY == date.fromisoformat(self.periods[f"q1_{i}"][0])
                        and (length == 371 if (self.cik, i) in {("0000067215", 0), ("0000065270", 1)} else 364 <= length <= 366), "fiscal continuity")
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
    require(len(cohort) == 80 and len(proof) == 324 and not set(cohort) & period.PILOTS.keys(), "scope")
    held = [h for c in cohort if (h := prior.screen(root, c, pins))]
    valid = sorted(set(cohort) - {v["cik"] for v in held})
    require(len(valid) == 68, "quarantine")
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
                   "Hold comparisons differing by over three days, missing FY and irregular bridges. Reject 53-week bases and 53-week trailing intervals.",
                   ttm="Latest FY when newer, otherwise FY minus prior YTD plus current YTD. "
                       "Tie six and nine months to quarters. Never subtract EPS.",
                   qoq="Prior discrete quarter as base. Q1 requires FY less tied 9M. Hold unequal weeks and 10-K Q4. No EPS subtraction.")
    with base.patch.multiple(prior, ANNUAL_LAST=ANNUAL_LAST, WEEKS=WEEKS,
                             FY_TRAILING=TRAILING), base.patch.multiple(
            period, OFFSET=OFFSET, windows=windows, VERSION=VERSION), base.patch.multiple(
            base, PINS=pins, COHORT=valid, VERSION=VERSION, MAIN=MAIN, BASE=BASE, reader=prev.reader,
            CATALOG=catalog, Calculation=Calendar):
        result = base.build(root)
    for batch in result["issuers"]:
        batch["fact_keys"] = schema.key_receipt(root, batch, pins)
        batch["frame_changes"] = schema.cohort116.frame_changes(batch)
    result.update(fact_pk=schema.KEY, git_proof=proof, proof_sha256=PIN, pilot_annual_quarterly=pilots, quarantined=held,
                  denominator=dict(screened=len(cohort), calculated=len(valid), rejected=len(held),
                                   rank_first=498, rank_last=577))
    return result


if __name__ == "__main__":
    start = time.perf_counter()
    raw = base.reader().encode(build(Path(sys.argv[1])))
    with Path(sys.argv[2]).open("xb") as out:
        out.write(raw)
    print(base.digest(raw), len(raw), round(time.perf_counter()-start, 5))
