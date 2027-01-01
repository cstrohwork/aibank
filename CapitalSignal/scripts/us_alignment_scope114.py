"""Private #227 offline batch. Run with batch114 and a fresh packet filename."""
from datetime import date, timedelta
import hashlib
import importlib.util
from pathlib import Path
import sys
import time


def load_periods():
    p = Path(__file__).with_name("us_period_scope113.py")
    data = p.read_bytes()
    if hashlib.sha256(data).hexdigest() != "ccf192c980f419087ffc94300dfb61aa4fa9d59acbd3fe68314c706ead08999f":
        raise ValueError("period implementation drift")
    mod = importlib.util.module_from_spec(importlib.util.spec_from_file_location("periods", p))
    exec(compile(data, str(p), "exec"), vars(mod))
    return mod


period = load_periods()
base = period.base
require = base.require
MAIN = "d50f86304363a9fe304bbdb661ce9cdf7d70c9fe"
BASE = "db558d9e4953615e87c7878db6922e2294ee9fdb"
VERSION = "cs227.us.114.1"
PIN = "9a39a45d4456faee839f81fac87f01a78ff93fafb96f4cf34764005f705043b5"
DAY = timedelta(days=1)
OFFSET = {"0000711377": (6, 1), "0000866729": (6, 2),
          "0000797721": (4, 2), "0000874866": (4, 2)}
ANNUAL_LAST = {"0000737758": 11, "0000807863": 10, "0000883241": 11}
IRREGULAR = {"0000851968", "0000891014"}
WEEKS = {
    # Quarter of latest observation, FY ending dates in reverse order.
    "0000107687": (1, "2026-08-29 2025-08-30 2024-08-31 2023-08-26 2022-08-27 2021-08-28 2020-08-29"),
    "0000889331": (3, "2025-12-27 2024-12-28 2023-12-30 2022-12-31 2022-01-01 2020-12-26 2019-12-28"),
    "0000788329": (4, "2026-10-02 2025-10-03 2024-09-27 2023-09-29 2022-09-30 2021-10-01 2020-10-02"),
    "0000897723": (3, "2026-10-03 2025-09-27 2024-09-28 2023-09-30 2022-10-01 2021-10-02 2020-10-03"),
    "0000091388": (3, "2025-12-28 2024-12-29 2023-12-31"),
}
FY_TRAILING = set(ANNUAL_LAST) | {"0000788329", "0000897723"}
ORDINARY = period.windows


def windows(cik):
    if cik in IRREGULAR:
        p, q = ORDINARY(period.ZEBRA)
        if cik == "0000891014":
            for key, bounds in list(p.items()):
                if key.startswith("q"):
                    start, end = map(date.fromisoformat, bounds)
                    p[key] = ((start if key.startswith("q1") else start+DAY).isoformat(), (end+DAY).isoformat())
        return p, q
    if cik in ANNUAL_LAST:
        p = {}
        for i in range(6):
            start = date(2025-i, ANNUAL_LAST[cik], 1)
            p[f"fy{i}"] = start.isoformat(), (period.shift(start, 12)-DAY).isoformat()
            if i < 2:
                for j in range(3):
                    p[f"q{j+1}_{i}"] = (period.shift(start, j*3).isoformat(),
                                        (period.shift(start, j*3+3)-DAY).isoformat())
        if cik == "0000737758":
            p.update(q3_0=("2026-05-02", "2026-07-31"), q2_0=("2026-01-31", "2026-05-01"),
                     q1_0=("2025-11-01", "2026-01-30"), q3_1=("2025-05-03", "2025-08-01"),
                     q2_1=("2025-02-01", "2025-05-02"), q1_1=("2024-11-01", "2025-01-31"))
        return p, 3
    if cik not in WEEKS:
        return ORDINARY(cik)
    q, anchors = WEEKS[cik]
    ends = list(map(date.fromisoformat, anchors.split()))
    p = {f"fy{i}": ((ends[i+1]+DAY).isoformat(), ends[i].isoformat()) for i in range(len(ends)-1)}
    for i in range(2 if cik in FY_TRAILING or cik == "0000091388" else 3):
        stop = ends[i+1 if cik in FY_TRAILING else i]
        for j in range(1, (3 if q == 1 and i == 1 else q)+1):
            end = ends[i] if j == 4 else stop+91*j*DAY
            p[f"q{j}_{i}"] = (stop+(91*(j-1)+1)*DAY).isoformat(), end.isoformat()
    if q == 1:
        p["q4_1"] = (ends[0]-90*DAY).isoformat(), ends[0].isoformat()
    return p, q


class Aligned(period.Fiscal):
    def __init__(self, scope, db, facts, current):
        super().__init__(scope, db, facts, current)
        self.week = self.cik in FY_TRAILING
        require(self.week == (self.periods["fy0"][1] >= self.periods[self.anchor][1]), "FY order")

    def calculate(self, name, k):
        if k in ("fy3", "fy5") and self.cik == "0000091388":
            return base.point(reason="unconfirmed_fiscal_calendar")
        if k.startswith("ttm") and (self.cik in IRREGULAR or self.cik == "0000091388" and k == "ttm1"):
            return base.point(reason="irregular_week_bridge")
        if self.last == 4 and k in ("q4_0", "q4_1"):
            # This issuer's discrete Q4 comes from an annual filing. Do not substitute it.
            return base.point(reason="annual_filing_quarter_veto")
        return super().calculate(name, k)

    def build(self):
        if self.cik == "0000091388":
            self.periods.update(fy3=(None, None), fy5=(None, None))
        for i in (0, 1):
            if self.week:
                bounds = self.periods[f"fy{i}"]
            elif self.cik in IRREGULAR or self.cik == "0000091388" and i == 1:
                bounds = None, self.periods[f"q3_{i}"][1]
            else:
                start = date.fromisoformat(self.periods[f"q{self.last}_{i+1}"][1])+DAY
                end = self.periods[f"q{self.last}_{i}"][1]
                require(self.periods[f"fy{i}"][0] == self.periods[f"q1_{i+1}"][0]
                        and date.fromisoformat(self.periods[f"fy{i}"][1])+DAY ==
                        date.fromisoformat(self.periods[f"q1_{i}"][0]), "fiscal boundary")
                require(364 <= base.days(start.isoformat(), end) <= 366, "trailing duration")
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
        require(len(rows) == len({tuple(x["key"]) for x in rows}) == 108, "metric count")
        return rows


def inventory(root):
    proof = base.load(root, "pins.json", PIN)
    for path, (blob, size, digest) in proof.items():
        raw = (root/path).read_bytes()
        require(len(raw) == size and base.digest(raw) == digest and
                hashlib.sha1(b"blob %d\0" % size + raw).hexdigest() == blob, path)
    return proof


def screen(root, cik, pins):
    errors, totals = [], {}
    for source in ("inc", "old", "new"):
        path = f"{cik}/{source}.gz"
        doc = base.load(root, path, pins[path])
        require(doc["cik"] == cik, "identity")
        totals[source] = sum(map(len, doc["fields"].values()))
        for field, series in doc["fields"].items():
            for i, p in enumerate(series, 1):
                if p["end"] > p["filed"]:
                    errors.append(dict(snapshot=source, metric=field, ordinal=i, observation=p,
                                       source_url=doc["source_url"], reason="period_after_filing"))
    if errors:
        return dict(cik=cik, errors=errors, source_rows=totals, value=None, exportable=False,
                    reason="issuer_quarantined_period_after_filing", admitted=0)


def build(root):
    proof = inventory(root)
    pins = {path: v[2] for path, v in proof.items()}
    cohort = sorted({path.split("/")[0] for path in pins if path.startswith("0")})
    require(len(cohort) == 32 and len(proof) == 132 and not set(cohort) & period.PILOTS.keys(), "scope")
    held = [v for cik in cohort if (v := screen(root, cik, pins))]
    valid = [c for c in cohort if c not in {v["cik"] for v in held}]
    require(len(valid) == 29, "quarantine drift")
    pilots = {}
    for cik, target in period.PILOTS.items():
        path = "pilots/"+cik+".json"
        v = base.load(root, path, pins[path])
        actual = [sum(bool(r["observation"]) for group in v["views"][f]["normalized"]["statements"].values()
                      for r in group) for f in ("annual", "quarterly")]
        require(v["issuer"]["cik"] == cik and v["generation"]["source_revision"] == base.INC
                and actual == target, "pilot")
        pilots[cik] = actual
    catalog = dict(base.CATALOG, fiscal="Reject unmatched calendar bases and fiscal 53-week endpoints.",
                   ttm="Newest FY when at least as recent as quarter, else FY minus year-ago YTD plus "
                       "current YTD. Tie 6M and 9M to discrete quarters. Never subtract EPS.",
                   qoq="Prior discrete quarter as base. Q1 requires FY minus tied 9M to derive Q4. "
                       "No additive EPS. Hold discrete Q4 from annual filing.")
    with base.patch.multiple(period, OFFSET=OFFSET, windows=windows, VERSION=VERSION), base.patch.multiple(
            base, PINS=pins, COHORT=valid, VERSION=VERSION, MAIN=MAIN, BASE=BASE,
            CATALOG=catalog, Calculation=Aligned):
        packet = base.build(root)
    packet.update(git_proof=proof, proof_sha256=PIN, pilot_annual_quarterly=pilots,
                  quarantined=held, denominator=dict(screened=len(cohort), calculated=len(valid),
                                                     rejected=len(held), rank_first=26, rank_last=57))
    return packet


if __name__ == "__main__":
    start = time.perf_counter()
    raw = base.reader().encode(build(Path(sys.argv[1])))
    with Path(sys.argv[2]).open("xb") as f:
        f.write(raw)
    print(base.digest(raw), len(raw), round(time.perf_counter()-start, 5))
