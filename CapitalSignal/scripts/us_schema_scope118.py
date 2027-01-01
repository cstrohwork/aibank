"""Private Scope118 US cache handoff. No acquisition or database."""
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
MAIN = "1b865c0c733f5fb33cf6d07fc3f8fd24e2c2eb80"
BASE = "c5fc1eeb1370cf794838debd14c5417e07959204"
VERSION = "cs227.us.118.1"
PIN = "d62d2e19b27897d00c83b4657e56406ffbc7baf085cd16512fc5195cbe96b73e"
OFFSET = {"0001037540": (1, 2), "0001717307": (1, 2), "0001092796": (5, 2),
          "0001577526": (5, 2), "0001707753": (5, 2), "0001577670": (1, 1),
          "0001584207": (1, 1), "0001591588": (7, 1), "0001820953": (7, 1),
          **{k: (2, 3) for k in ("0001505952", "0001524566", "0001583708", "0001639723", "0001653482")}}
ANNUAL_LAST = {"0001177648": 10, "0001406587": 10, "0001644378": 10,
               "0001728688": 10, "0001772016": 10, "0001772177": 9}
WEEKS = {
    **{k: (3, cohort116.JAN) for k in ("0001318008", "0001642896", "0001826470")},
    "0001576942": (1, "2026-08-01 2025-08-02 2024-08-03 2023-07-29 2022-07-30 2021-07-31 2020-08-01"),
    "0001589526": (3, "2026-10-03 2025-09-27 2024-09-28 2023-09-30 2022-10-01 2021-10-02 2020-10-03"),
    "0001606366": (3, "2025-12-31 2024-12-25 2023-12-27 2022-12-28 2021-12-29 2020-12-30 2019-12-25"),
    "0001650729": (3, "2025-12-28 2024-12-29 2023-12-31 2023-01-01 2022-01-02 2021-01-03 2019-12-29"),
}
EMPTY = {"0001612042", "0001639920", "0001712807", "0001825570", "0001827401"}
NO_QUARTER = EMPTY | {"0001375877", "0001653242"}
NO_FY = EMPTY | {"0001657677"}
TRAILING = set(ANNUAL_LAST) | {"0001589526"} | (NO_QUARTER - EMPTY)
KEY = "cik metric taxonomy tag unit start_date end_date filed accession form frame value".split()


def windows(cik):
    p, last = prior.windows(cik)
    if cik == "0001549595":
        p = {k: (period.shift(date.fromisoformat(a), -1).isoformat(),
                 (period.shift(date.fromisoformat(b)+period.DAY, -1)-period.DAY).isoformat())
             for k, (a, b) in p.items()}
    if cik in NO_FY:
        p = {**{k: v for k, v in p.items() if k.startswith("q")}, "fy0": (None, None)}
    if cik in NO_QUARTER:
        # Preserve the selector's null anchors, including the comparator slots.
        p = {**{k: v for k, v in p.items() if k.startswith("fy")},
             "q3_0": (None, None), "q3_1": (None, None), "q2_0": (None, None)}
    return p, last


class Calendar(prev.Windows):
    def __init__(self, scope, db, facts, current):
        super().__init__(scope, db, facts, current)
        self.week = self.cik in TRAILING
        if self.cik in NO_QUARTER:
            require(current["quarterly"]["coverage"]["available"] == 0, "quarter coverage")
            for row in self.lines:
                if row["period"] == self.anchor:
                    require(row["review_value"] is None and not row["input_ids"], "quarter leakage")
                    row["reason"] = "missing_quarter_anchor"
        elif self.cik not in NO_FY:
            require(self.week == (self.periods["fy0"][1] >= self.periods[self.anchor][1]), "FY order")

    def calculate(self, name, k):
        if self.cik in NO_QUARTER and k.startswith("q"):
            return base.point(reason="missing_quarter_anchor")
        if k.startswith("ttm") and self.periods[k][0] and base.days(*self.periods[k]) == 371:
            return base.point(reason="53_week_bridge")
        return super().calculate(name, k)

    def build(self):
        for i in (0, 1):
            end = self.periods[f"q{self.last}_{i}"][1]
            if self.week:
                bounds = self.periods[f"fy{i}"]
                require(end is None or end <= bounds[1], "FY trailing anchor")
            elif self.cik in NO_FY:
                bounds = None, end
            else:
                start = date.fromisoformat(self.periods[f"q{self.last}_{i+1}"][1])+period.DAY
                year = self.periods[f"fy{i}"]
                length = base.days(start.isoformat(), end)
                require(self.periods[f"q1_{i+1}"][0] == year[0] and
                        date.fromisoformat(year[1])+period.DAY == date.fromisoformat(self.periods[f"q1_{i}"][0])
                        and (length == 371 if (self.cik, i) == ("0001606366", 0) else 364 <= length <= 366), "fiscal continuity")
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



def key_receipt(root, batch, pins):
    # Follow SQLite REAL affinity and the selector's blank defaults. Detect
    # conflicts even when differing FY/FP metadata produces distinct full tuples.
    import math
    import json
    results = {}
    for name in ("inc", "old", "new"):
        key = batch["cik"] + "/" + name + ".gz"
        doc = base.load(root, key, pins[key])
        keys = set()
        for metric, series in doc["fields"].items():
            for p in series:
                amount = float(p["val"])
                require(math.isfinite(amount) and amount == p["val"], "lossy REAL")
                row = (doc["cik"], metric, p["taxonomy"], p["tag"], p["unit"], p.get("start") or "",
                       p["end"], p["filed"], p["accn"], p["form"], p.get("frame") or "", amount)
                require(None not in row and row not in keys, "fact key collision")
                keys.add(row)
        raw = json.dumps(sorted(keys), separators=(",", ":"), allow_nan=False).encode()
        results[name] = dict(rows=len(keys), sha256=base.digest(raw))
    require(results["old"] == results["new"], "cache key drift")
    require([x["rows"] for x in results.values()] == batch["snapshot_counts"], "key coverage")
    return results


def build(root):
    with base.patch.object(prior, "PIN", PIN):
        proof = prior.inventory(root)
    pins = {key: v[2] for key, v in proof.items()}
    cohort = sorted({k.split("/")[0] for k in pins if k.startswith("0")})
    require(len(cohort) == 128 and len(proof) == 516 and not set(cohort) & period.PILOTS.keys(), "scope")
    held = [h for c in cohort if (h := prior.screen(root, c, pins))]
    valid = sorted(set(cohort) - {v["cik"] for v in held})
    require(len(valid) == 120, "quarantine")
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
            prev, NO_FY=NO_FY), base.patch.multiple(
            period, OFFSET=OFFSET, windows=windows, VERSION=VERSION), base.patch.multiple(
            base, PINS=pins, COHORT=valid, VERSION=VERSION, MAIN=MAIN, BASE=BASE, reader=prev.reader,
            CATALOG=catalog, Calculation=Calendar):
        result = base.build(root)
    for batch in result["issuers"]:
        batch["fact_keys"] = key_receipt(root, batch, pins)
        batch["frame_changes"] = cohort116.frame_changes(batch)
    result.update(fact_pk=KEY, git_proof=proof, proof_sha256=PIN, pilot_annual_quarterly=pilots, quarantined=held,
                  denominator=dict(screened=len(cohort), calculated=len(valid), rejected=len(held),
                                   rank_first=266, rank_last=393))
    return result


if __name__ == "__main__":
    start = time.perf_counter()
    raw = base.reader().encode(build(Path(sys.argv[1])))
    with Path(sys.argv[2]).open("xb") as out:
        out.write(raw)
    print(base.digest(raw), len(raw), round(time.perf_counter()-start, 5))
