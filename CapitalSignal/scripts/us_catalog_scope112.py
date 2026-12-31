"""Restricted US companyfacts handoff. Usage: python3 us_catalog_scope112.py ROOT NEW_OUTPUT
ROOT contains CIK/{inc.gz,old.gz,new.gz,view.json}, market.json and two
pinned main scripts as in Scope111. No DB, network, pipeline or server.
"""
from collections import Counter
from datetime import date, timedelta
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

MAIN = "e0b5a03b33b1d3424e910cf8c3793f46b9264db7"
INC = "a2b617cdfd686b9ca6730324fb89acb01d715962"
BASE = "13ffd9816df89f0ab0a6b3b55803210a07e130bb"
VERSION = "cs227.us.112.1"
PINS = {
    "0000007084/inc.gz": "394fc9659fdd26bbb9118b1f9cee4fd3915da5c703231914634b72160603630c",
    "0000007084/new.gz": "2a3e65dbdcc89ec3e25393f16402e63de17a1b0ce639c8fe596bdab915add633",
    "0000007084/old.gz": "7280a90fc93b8bf1faac078b563583e7f5b391bfb958bb20857c1de504a4da53",
    "0000007084/view.json": "9b85d7f080aadaf7c19ec13a33653e8f067399d36e43f89b50acaa80202b61cf",
    "0000022356/inc.gz": "67cc2880a5a9099a4607eb0d3707d4511dec739188893dc45a797c55e1df6d4c",
    "0000022356/new.gz": "852cfcc78d4e8332caa7d840f4444025bdbe7327f38da77b5489dd5b06962f82",
    "0000022356/old.gz": "a645ef3fddacb36429c9e3a0ec8b611faf26f6480dd28522e6f679a2a3e77ee3",
    "0000022356/view.json": "f6b1a83a749e1c10cb39da4e3435a5f6bc77f7e23bf788147514c886712c835d",
    "0000314203/inc.gz": "72e0624b0748004896274d8c92a0cba0537e36f02280bb2088f0c8fdf5a6de89",
    "0000314203/new.gz": "ec6b5050eecb0c8c1098446229c2ddddca3b4ac5efd1437868f9ac37b3ecfea6",
    "0000314203/old.gz": "bfd73bbc35c647fc647c4a7b122e335a3899d36c2b202e61670f9c67b4992966",
    "0000314203/view.json": "a9c6585cc238b8709c5a23c8148e8cd7a6ef00de94f2da534260cd30ec1b6062",
    "0000717954/inc.gz": "0898c6f901c1611866dcb9f1d14fda798a4d868ad9d074ac39560236074f8af3",
    "0000717954/new.gz": "7c3ca41fbe7414902d98752e7940a9ab28b04ce09f91a87cb2dda322770b690c",
    "0000717954/old.gz": "48bd458eac5307694fae1bde89ed10c85ff3d4849d5c9a1714f5961a377ce3bb",
    "0000717954/view.json": "66694c7c3a3ef4592acca4ffced54e3ef04cf8bb99d47e0b7d62287b5b8d0725",
    "0000766421/inc.gz": "2d0342a4f60febd10cebfa0d45da8b158e5842a7b44f62c8df477798f965ba2a",
    "0000766421/new.gz": "9bd382642d064de56a9f45ff8d0ec38a2c1c366d5718eadf2b2c20e425756ae9",
    "0000766421/old.gz": "2172c4c7d562dd7d115ef9ae9558305a88c18a267c4bf0d313b990fb651c05e1",
    "0000766421/view.json": "721de3e5eb57d2d539a1cee5d5be68af0f9a80732371e0de91bf51ec1a6004c1",
    "0000832428/inc.gz": "fb7eb29aaa290cd8b7862d9a26f3e129320f15e2e995f214be4370dd39051fed",
    "0000832428/new.gz": "dad882ee9d6c73b11175b847e4a12dab2000559f6b38191146be252f36b0cfa7",
    "0000832428/old.gz": "333efb012a3d1d611e4c11c6ebafe4d348a0b6aac66a11d5a0aa9ac227bfb19b",
    "0000832428/view.json": "ec2df6dac181f372ceacd33d7abf3afa2c807c4e3f75998269229fadd3b39bbb",
    "0000883984/inc.gz": "c015ea2c24d36b21edc62467907b835c82f4de300275c583c0e1ad042a4bedef",
    "0000883984/new.gz": "ea2e11dd17707545a342b78b0464333bbd544692d2179d273ce9f77c1e116599",
    "0000883984/old.gz": "804d87b9fc2a09a6ed9dbb80c8eb9605cc0143919dcfcf6dabe230c74a899761",
    "0000883984/view.json": "c3c426e0b90b386c9daca447ed104dbb18a74d960afe0557428a524331f25380",
    "0000887733/inc.gz": "5aefcddedfed3194e04739ab815ee9af92615817aac28126cce0c39117907dd8",
    "0000887733/new.gz": "e0f2ac670890cdc32e4e8018726ba1de82446613932d65b9b173e27d3b0203c0",
    "0000887733/old.gz": "af9420dd1e221da8c1ebe800c29d98a8cc45007f8c5cd16b7f9138130391f5e4",
    "0000887733/view.json": "43b3cc203cc68e9eec394d5fa025e343ea552ff7021edb7353d60a907cc51581"
}
COHORT = sorted({name.split("/")[0] for name in PINS})
WEEK = {"0000717954", "0000887733"}
ASOF = "2026-12-30"
OPERATING = "operating_cash_flow"
CAPEX = "capital_expenditure"
CASH = (OPERATING, CAPEX)
BASES = ("revenue", "gross_profit", "operating_income", "net_income", "eps_diluted", *CASH)
RATIOS = {"gross_margin": "gross_profit", "operating_margin": "operating_income",
          "net_margin": "net_income", "fcf_margin": "free_cash_flow"}
CATALOG = {
    "actual": "Main normalized annual or discrete quarter. Strict duration and form checks.",
    "free_cash_flow": "CFO minus nonnegative PP&E payments in USD.",
    "margin": "Same-period numerator over positive revenue. Change in percentage points.",
    "yoy": "Current / year-ago - 1", "qoq": "Current / preceding discrete quarter - 1",
    "cagr": "(current / base) ** (1 / years) - 1, years in 1,3,5. Positive endpoints.",
    "ttm": "Latest FY when newer than Q3, otherwise FY minus prior 9M plus current 9M. "
           "Require matching concepts and Q1+Q2+Q3 ties. Never add EPS.",
    "scope": "Hold competing revenue amounts across tags. NetIncomeLoss only for parent NI. "
             "Hold conflicting comparative vintages, proxy durations and mismatched direct forms.",
    "precision": "Native USD and USD/share inputs. Round metric outputs to 12 decimals.",
}


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def reader():
    # One isolated module per issuer. No cross-issuer mutation of #703 imports.
    path = Path(__file__).with_name("us_nke_normalized_scope111.py")
    code = path.read_bytes()
    require(digest(code) == "bd90ef6d8ec684731364d51f059a8009b97b7bac2982aa325ecd3a2ffebcfa9e",
            "Scope111 drift")
    spec = importlib.util.spec_from_file_location("scope111", path)
    module = importlib.util.module_from_spec(spec)
    exec(compile(code, str(path), "exec"), vars(module))
    return module


def load(root, path, pin):
    data = (root / path).read_bytes()
    require(digest(data) == pin, path)
    if path.endswith(".py"):
        return data
    return json.loads(gzip.decompress(data) if path.endswith(".gz") else data)


def days(start, end):
    return (date.fromisoformat(end) - date.fromisoformat(start)).days + 1


def calendar(cik, annual, quarter):
    # Only two fixed 52/53-week calendars. Anchor to the reported annual
    # windows and reject 53-week comparisons rather than rescale them.
    if cik in WEEK:
        fy = {"0000717954": ["2026-08-29", "2025-08-30", "2024-08-31", "2023-08-26",
                             "2022-08-27", "2021-08-28", "2020-08-29"],
              "0000887733": ["2026-09-26", "2025-09-27", "2024-09-28", "2023-09-30",
                             "2022-09-24", "2021-09-25", "2020-09-26"]}[cik]
    else:
        fy = [f"{y}-12-31" for y in range(2025, 2018, -1)]
    periods = {}
    for i in range(6):
        periods[f"fy{i}"] = ((date.fromisoformat(fy[i+1])+timedelta(days=1)).isoformat(), fy[i])
    for i in range(3):
        if cik in WEEK:
            start = date.fromisoformat(periods[f"fy{i}"][0])
        else:
            start = date(2026-i, 1, 1)
        for q in range(1, 4):
            end = (start + timedelta(days=90) if cik in WEEK else
                   date(start.year, q*3+1, 1)-timedelta(days=1))
            periods[f"q{q}_{i}"] = (start.isoformat(), end.isoformat())
            start = end + timedelta(days=1)
    require(fy[0] == annual and periods["q3_0"][1] == quarter, "unexpected fiscal anchor")
    return periods


def point(value=None, refs=(), reason=None):
    return (None if reason else value, list(dict.fromkeys(refs)), reason)


def combine(inputs, calc):
    refs = [r for _, ids, _ in inputs for r in ids]
    reason = next((why for _, _, why in inputs if why), None)
    if reason:
        return point(None, refs, reason)
    value, reason = calc(*(v for v, _, _ in inputs))
    return point(value, refs, reason)


class Calculation:
    def __init__(self, scope, db, facts, current):
        self.facts = facts
        self.periods = calendar(scope.CIK, current["annual"]["period_end"],
                                current["quarterly"]["period_end"])
        self.week = scope.CIK in WEEK
        self.cik = scope.CIK
        self.tables = {}
        self.windows = {}
        self.lines = []
        self.conflicts = {}
        for k, (start, end) in self.periods.items():
            freq = "annual" if k.startswith("fy") else "quarterly"
            view = db.normalized_statements(facts, self.cik, freq, ASOF, end)
            self.tables[k] = {m: r["observation"] for (_, m), r in scope.flattened(view).items()}
            if k in ("fy0", "q3_0"):
                require(view["statements"] == current[freq]["statements"], "anchor selection")
                for metric, obs in self.tables[k].items():
                    ids = [facts.ref(x) for x in obs["inputs"]] if obs else []
                    reason = self.check(obs, metric, start, end, freq)
                    self.lines.append(dict(metric=metric, period=k, input_ids=ids, reason=reason,
                                           status="held" if reason else "source_review",
                                           review_value=None if reason else obs["value"],
                                           value=None, exportable=False))

    def check(self, obs, name, start, end, freq):
        if not obs:
            return "no_eligible_observation"
        if (obs["start_date"] and obs["start_date"] != start) or obs["end_date"] != end:
            return "duration_mismatch"
        for p in obs["inputs"]:
            form = p["form"].removesuffix("/A")
            if form not in ("10-K", "10-Q"):
                return "non_statement_form"
            if obs["start_date"] and form != ("10-K" if freq == "annual" else "10-Q"):
                return "duration_form_mismatch"
            if p["taxonomy"] != "us-gaap":
                return "taxonomy_review"
            reason = self.conflict(p)
            if reason:
                return reason
        if name == CAPEX and obs["value"] < 0:
            return "negative_capex"
        return None

    def conflict(self, p):
        # #84's preferred revenue tag may represent only customer contracts.
        # Never silently promote the preferred or the largest amount.
        others = [q for q in self.facts.rows[p["metric"]]
                  if all(q[k] == p[k] for k in ("start_date", "end_date", "taxonomy", "unit"))
                  and (p["metric"] == "revenue" or p["tag"] == q["tag"])
                  and q["value"] != p["value"]]
        if others:
            why = ("revenue_scope_conflict" if any(q["tag"] != p["tag"] for q in others)
                   else "comparative_vintage_conflict")
            self.conflicts[self.facts.ref(p)] = dict(reason=why,
                                                     alternatives=[self.facts.ref(q) for q in others])
            return why
        return None

    def direct(self, name, k):
        start, end = self.periods[k]
        obs = self.tables[k][name]
        refs = [self.facts.ref(p) for p in obs["inputs"]] if obs else []
        reason = self.check(obs, name, start, end, "annual" if k.startswith("fy") else "quarterly")
        if not reason and obs["unit"] != ("USD/shares" if name == "eps_diluted" else "USD"):
            reason = "unit_mismatch"
        if not reason and k.startswith("fy") and days(start, end) == 371:
            reason = "53_week_base"
        return point(obs and obs["value"], refs, reason)

    def nine(self, name, i):
        start, end = self.periods[f"q1_{i}"][0], self.periods[f"q3_{i}"][1]
        pieces = [self.direct(name, f"q{q}_{i}") for q in range(1, 4)]
        rows = [p for p in self.facts.rows[name] if p["start_date"] == start and
                p["end_date"] == end and p["unit"] == "USD" and p["taxonomy"] == "us-gaap"
                and (name != "net_income" or p["tag"] == "NetIncomeLoss")
                and p["form"] in ("10-Q", "10-Q/A")]
        refs = [self.facts.ref(p) for p in rows]
        if not rows:
            return point(None, refs, "missing_9m")
        last = max(p["filed"] for p in rows)
        top = [p for p in rows if p["filed"] == last]
        if len(top) != 1 or self.conflict(top[0]):
            return point(None, refs, "ambiguous_9m")
        p = top[0]
        return combine([point(p["value"], [self.facts.ref(p)]), *pieces],
                       lambda y, a, b, c: (y, None if y == a+b+c else "quarter_tie_failure"))

    def consistent(self, result):
        v, refs, why = result
        basis = {}
        for ref in refs:
            p = self.facts.by_id[ref]
            key = p["taxonomy"], p["tag"], p["unit"]
            if basis.setdefault(p["metric"], key) != key:
                why = why or "concept_change"
        return point(v, refs, why)

    def level(self, name, k):
        token = name + "/" + k
        if token not in self.windows:
            self.windows[token] = self.consistent(self.calculate(name, k))
        return self.windows[token]

    def calculate(self, name, k):
        if name in RATIOS:
            return combine([self.level(RATIOS[name], k), self.level("revenue", k)],
                           lambda x, y: (x/y, None) if y > 0 else (None, "nonpositive_revenue"))
        if name == "free_cash_flow":
            return combine([self.level(OPERATING, k), self.level(CAPEX, k)],
                           lambda x, y: (x-y, None) if y >= 0 else (None, "negative_capex"))
        if not k.startswith("ttm"):
            return self.direct(name, k)
        i = int(k[-1])
        fy = self.direct(name, f"fy{i}")
        if self.week:
            return fy
        if name == "eps_diluted":
            return point(None, (), "nonadditive_per_share")
        return combine([fy, self.nine(name, i+1), self.nine(name, i)],
                       lambda year, prior, current: (year-prior+current, None))

    def emit(self, rows, name, k, calc, prior=None, years=1):
        def growth(a, b):
            if name in RATIOS:
                return 100*(a-b), None
            if a*b < 0:
                return None, "sign_change"
            if b == 0:
                return None, "zero_base"
            if min(a, b) < 0:
                return None, "negative_basis"
            if calc.startswith("cagr") and a == 0:
                return None, "zero_cagr_endpoint"
            return (a/b)**(1/years)-1, None

        x = self.level(name, k)
        if prior:
            x = self.consistent(combine([x, self.level(name, prior)], growth))
        value, refs, reason = x
        kind = {"fy0": "annual", "q3_0": "quarterly", "ttm0": "ttm"}[k]
        start, end = self.periods[k]
        unit = ("percentage_points" if prior and name in RATIOS else
                "ratio" if prior or name in RATIOS else "USD/shares" if name == "eps_diluted" else "USD")
        rows.append(dict(key=[self.cik, kind, end, name, calc, ASOF, VERSION], cik=self.cik,
                         period_type=kind, start_date=start, period_end=end, end_date=end,
                         metric=name, calculation=calc, as_of=ASOF, formula_version=VERSION,
                         input_ids=refs, windows=[k, prior] if prior else [k],
                         currency="USD", unit=unit, status="held" if reason else "source_review",
                         review_value=None if reason else round(value, 12), reason=reason,
                         value=None, exportable=False))

    def build(self):
        rows = []
        for i in (0, 1):
            self.periods[f"ttm{i}"] = (self.periods[f"fy{i}"] if self.week else
                                     (f"{2025-i}-10-01", f"{2026-i}-09-30"))
        for name in (*BASES, "free_cash_flow", *RATIOS):
            for now, prior in (("fy0", "fy1"), ("q3_0", "q3_1"), ("ttm0", "ttm1")):
                self.emit(rows, name, now, "actual")
                self.emit(rows, name, now, "yoy", prior)
            self.emit(rows, name, "q3_0", "qoq", "q2_0")
            if name not in RATIOS:
                for n in (1, 3, 5):
                    self.emit(rows, name, "fy0", f"cagr_{n}y", f"fy{n}", n)
        require(len(rows) == len({tuple(r["key"]) for r in rows}) == 108, "metric denominator")
        return rows


def issuer(scope, db, root, market, cik):
    scope.CIK = cik
    def fetch(name):
        path = cik + "/" + name
        return load(root, path, PINS[path])

    view = fetch("view.json")
    require(view["generation"]["source_revision"] == INC and view["issuer"]["cik"] == cik, "generation")
    require(not any(r["cik"] == cik for r in market["observations"]), "new market input")
    caches = [fetch(k + ".gz") for k in ("inc", "old", "new")]
    require(caches[1]["fields"] == caches[2]["fields"], "fact refresh")
    before, prior, current = [scope.Facts(d) for d in caches]
    require(prior.lookup == current.lookup, "projection drift")
    snapshots = {}
    for key, facts, cutoff in (("inc", before, view["as_of"]), ("new", current, ASOF)):
        snapshots[key] = {freq: scope.normalized(db, facts, freq, cutoff)
                          for freq in ("annual", "quarterly")}
    for freq, v in snapshots["inc"].items():
        require(v == view["views"][freq]["normalized"] and not view["views"][freq]["filed"],
                "incumbent or filed drift")
    delta = scope.delta(before, current)
    calc = Calculation(scope, db, current, snapshots["new"])
    rows = calc.build()
    refs = {ref for row in rows + calc.lines for ref in row["input_ids"]}
    for selected, record in calc.conflicts.items():
        refs.add(selected)
        refs.update(record["alternatives"])
    require(all((m["review_value"] is None) == bool(m["reason"]) for m in rows + calc.lines),
            "reason missing")
    changes = {k: [caches[i][k] for i in (1, 2)] for k in caches[1]
               if caches[1][k] != caches[2].get(k)}
    holdings_independent = ["missing_authorized_price", "split_basis_unverified"]
    shares = [p for p in current.rows.get("shares_outstanding", [])
              if p["taxonomy"] == "dei" and p["tag"] == "EntityCommonStockSharesOutstanding"
              and p["unit"] == "shares" and p["value"] > 0]
    if not shares:
        holdings_independent.append("no_positive_dei_observation")
    market_holds = [dict(metric=m, reasons=holdings_independent +
                         (["unverified_ev_components"] if m.startswith("ev_") else []),
                         value=None, exportable=False)
                    for m in ("price_to_sales", "price_to_earnings", "price_to_book", "price_to_fcf",
                              "ev_to_sales", "ev_to_ebitda", "ev_to_ebit", "earnings_yield",
                              "fcf_yield", "dividend_yield", "peg")]
    forward = [dict(layer=m, vintage=None, value=None, exportable=False,
                    reason="no_calibrated_model" if m == "proprietary_scenario" else "no_authorized_vintage")
               for m in ("issued_guidance", "authorized_consensus", "proprietary_scenario")]
    return dict(cik=cik, metadata=[{k: v for k, v in d.items() if k != "fields"} for d in caches],
                generation=view["generation"], snapshot_counts=[len(x.lookup) for x in (before, prior, current)],
                current_vs_prior_metadata=changes, incumbent_delta=delta,
                prior_only={k: before.by_id[k] for k in delta["prior_only"]},
                next_only={k: current.by_id[k] for k in delta["next_only"]},
                normalized=snapshots, statements=calc.lines, periods=calc.periods,
                conflicts=calc.conflicts, evidence={ref: current.by_id[ref] for ref in refs}, metrics=rows,
                actual_dei_candidates=shares, market_holds=market_holds, forward=forward)


def build(root):
    s = reader()
    extra = {k: s.PINS[k] for k in ("db.py", "ingest_sp1500_fundamentals.py", "market.json")}
    inputs = {k: load(root, k, pin) for k, pin in extra.items()}
    ingest = s.pinned_module(inputs, "ingest_sp1500_fundamentals")
    with patch.dict(sys.modules, {ingest.__name__: ingest}):
        db = s.pinned_module(inputs, "db")
        batches = [issuer(reader(), db, root, inputs["market.json"], cik) for cik in COHORT]
    counts = {k: Counter(r["reason"] or "source_review" for b in batches for r in b[k])
              for k in ("statements", "metrics")}
    return dict(version=VERSION, main=MAIN, base=BASE, prior=s.PRIOR, incumbent=INC,
                as_of=ASOF, catalog=CATALOG, pins={**PINS, **extra}, columns=s.COLUMNS,
                source_order=["inc", "old", "new"], ordinal_basis="one-based per field within snapshot",
                counts=counts, issuers=batches, approved=False, admitted=0, exportable=False,
                gate="pending independent SQL, identity, comparability and release review")


if __name__ == "__main__":
    start = time.perf_counter()
    out = build(Path(sys.argv[1]))
    raw = reader().encode(out)
    with Path(sys.argv[2]).open("xb") as stream:
        stream.write(raw)
    print(out["counts"], digest(raw), len(raw), round(time.perf_counter()-start, 5))
