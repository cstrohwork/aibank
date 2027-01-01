"""Restricted US Scope119. Offline only. INPUT_DIRECTORY NEW_OUTPUT_JSON."""
from datetime import date
import hashlib
import importlib.util
from pathlib import Path
import sys
import time


def implementation():
    path = Path(__file__).with_name("us_schema_scope118.py")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != "c13474faa3666b8aa4cf219fbb59d67c99ab318568d9eda5bb7c3cbd3b18ff29":
        raise ValueError("scope118 drift")
    mod = importlib.util.module_from_spec(importlib.util.spec_from_file_location("schema", path))
    exec(compile(data, str(path), "exec"), vars(mod))
    return mod


schema = implementation()
prev, prior, period = schema.prev, schema.prior, schema.period
base, require = schema.base, schema.require
MAIN = "5c79f8a18e838011302e76faeb3e7f811e2411a2"
BASE = "26bd9095572764fda9f1ba8ce62b927625c2dede"
VERSION = "cs227.us.119.1"
PIN = "04b7c5f1112bcf169bab6f450ef0df2839f6c4fbb9675fd665b0f3518bf818fe"
OFFSET = {"0000001750": (6, 1), "0000004457": (4, 2), "0000008947": (3, 2),
          "0000014693": (5, 2), "0000016918": (3, 2), "0000033002": (3, 2),
          "0000034903": (1, 1), "0000039020": (5, 2), "0000052827": (1, 1),
          "0000055242": (7, 1), "0001952073": (7, 1), "0002030781": (2, 3),
          "0002063196": (2, 3), "0002143673": (5, 1)}
ANNUAL_LAST = {"0000043920": 10, "0000046619": 11, "0000063296": 10, "0001872789": 10}
DEC = "2025-12-27 2024-12-28 2023-12-30 2022-12-31 2021-12-25 2020-12-26 2019-12-28"
OCT = "2026-10-25 2025-10-26 2024-10-27 2023-10-29 2022-10-30 2021-10-31 2020-10-25"
JAN = "2026-01-30 2025-01-31 2024-02-02 2023-02-03 2022-01-28 2021-01-29 2020-01-31"
WEEKS = {
    "0000002488": (3, DEC), "0000021535": (3, DEC),
    "0000006951": (3, OCT), "0000048465": (3, OCT),
    "0000029534": (3, JAN), "0000060667": (3, JAN),
    "0000014707": (3, schema.cohort116.JAN),
    "0000006281": (3, "2026-10-31 2025-11-01 2024-11-02 2023-10-28 2022-10-29 2021-10-30 2020-10-31"),
    "0000006845": (2, "2026-02-28 2025-03-01 2024-03-02 2023-02-25 2022-02-26 2021-02-27 2020-02-29"),
    "0000008858": (1, "2026-06-27 2025-06-28 2024-06-29 2023-07-01 2022-07-02 2021-07-03 2020-06-27"),
    "0000023217": (1, "2026-05-31 2025-05-25 2024-05-26 2023-05-28 2022-05-29 2021-05-30 2020-05-31"),
    "0000056978": (3, "2026-10-03 2025-10-04 2024-09-28 2023-09-30 2022-10-01 2021-10-02 2020-10-03"),
    "0000057131": (2, "2026-04-25 2025-04-26 2024-04-27 2023-04-29 2022-04-30 2021-04-24 2020-04-25"),
}
NO_QUARTER = {"0002086771"}
NO_FY = NO_QUARTER | {"0002086587", "0002105398", "0002114044", "0002127043", "0002132873"}
TRAILING = set(ANNUAL_LAST) | {"0000006281", "0000006951", "0000048465", "0000056978"}
IRREGULAR = {"0000008063", "0000014930", "0000021344"}
TRANSITION = "0002082247"
NO_PRIOR = "0002154631"


def windows(cik):
    p, last = prior.windows(cik)
    if cik in IRREGULAR:
        # December FY, non-calendar quarters. Never infer a comparable TTM.
        for i, ends in enumerate(("04-04 07-04 10-03", "03-29 06-28 09-27")):
            start = date(2026-i, 1, 1)
            for q, md in enumerate(ends.split(), 1):
                end = date.fromisoformat(f"{2026-i}-{md}") - int(cik == "0000021344")*period.DAY
                p[f"q{q}_{i}"] = start.isoformat(), end.isoformat()
                start = end+period.DAY
        for j in range(1, 4):
            del p[f"q{j}_2"]
    if cik == "0000008858":
        p["q1_0"] = "2026-06-28", "2026-10-03"
    if cik == "0000023217":
        p["q4_1"] = "2026-02-23", "2026-05-31"
    if cik == TRANSITION:
        # One-month stub precedes July-September. Never use it as a quarter.
        return {"fy0": ("2025-06-01", "2026-05-31"), "fy1": ("2024-06-01", "2025-05-31"),
                "q3_0": ("2026-07-01", "2026-09-30"), "q3_1": ("2025-07-01", "2025-09-30")}, 3
    if cik == "0002127043":
        return {"fy0": (None, None), "q3_0": ("2026-06-29", "2026-09-27"),
                "q3_1": ("2025-06-30", "2025-09-28"), "q2_0": ("2026-03-30", "2026-06-28")}, 3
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

        if self.cik == TRANSITION:
            self.periods.update(q2_0=(None, None), fy3=(None, None), fy5=(None, None))

    def calculate(self, name, k):
        if self.cik == TRANSITION and (k.startswith("ttm") or k in {"q2_0", "fy3", "fy5"}):
            return base.point(reason="fiscal_transition")
        if self.cik in IRREGULAR and k.startswith("ttm"):
            return base.point(reason="irregular_bridge")
        if k.startswith("q") and self.periods[k][0] and base.days(*self.periods[k]) == 98:
            return base.point(reason="fourteen_week_quarter")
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
            elif self.cik in NO_FY | IRREGULAR | {TRANSITION}:
                bounds = None, end
            else:
                start = date.fromisoformat(self.periods[f"q{self.last}_{i+1}"][1])+period.DAY
                year = self.periods[f"fy{i}"]
                length = base.days(start.isoformat(), end)
                require(self.periods[f"q1_{i+1}"][0] == year[0] and
                        date.fromisoformat(year[1])+period.DAY == date.fromisoformat(self.periods[f"q1_{i}"][0])
                        and (length == 371 if i == 0 and self.cik in {"0000008858", "0000023217"} else 364 <= length <= 366), "fiscal continuity")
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



def screen(root, cik, pins):
    if cik != NO_PRIOR:
        return prior.screen(root, cik, pins)
    require(not any(cik+"/"+name in pins for name in ("inc.gz", "view.json")), "predecessor changed")
    docs = [base.load(root, key, pins[key]) for key in (cik+"/old.gz", cik+"/new.gz")]
    require(all(doc["cik"] == cik and not any(doc["fields"].values()) for doc in docs), "source changed")
    return dict(cik=cik, source_rows={"inc": None, "old": 0, "new": 0}, errors=[],
                reason="missing_incumbent_projection_and_empty_facts", value=None, admitted=0, exportable=False)


def build(root):
    with base.patch.object(prior, "PIN", PIN):
        proof = prior.inventory(root)
    pins = {key: v[2] for key, v in proof.items()}
    cohort = sorted({k.split("/")[0] for k in pins if k.startswith("0")})
    require(len(cohort) == 103 and len(proof) == 414 and not set(cohort) & period.PILOTS.keys(), "scope")
    held = [h for c in cohort if (h := screen(root, c, pins))]
    valid = sorted(set(cohort) - {v["cik"] for v in held})
    require(len(valid) == 91, "quarantine")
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
                   "Hold 14-week quarters, one-month comparators and irregular bridges. Reject 53-week bases and 53-week trailing intervals.",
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
        batch["fact_keys"] = schema.key_receipt(root, batch, pins)
        batch["frame_changes"] = schema.cohort116.frame_changes(batch)
    result.update(fact_pk=schema.KEY, git_proof=proof, proof_sha256=PIN, pilot_annual_quarterly=pilots, quarantined=held,
                  denominator=dict(screened=len(cohort), calculated=len(valid), rejected=len(held),
                                   rank_first=394, rank_last=496))
    return result


if __name__ == "__main__":
    start = time.perf_counter()
    raw = base.reader().encode(build(Path(sys.argv[1])))
    with Path(sys.argv[2]).open("xb") as out:
        out.write(raw)
    print(base.digest(raw), len(raw), round(time.perf_counter()-start, 5))
