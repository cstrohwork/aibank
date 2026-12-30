"""#227 successor replay for #84. No writes to SQL or production.

Use --selector with the pinned #420 producer. Supply both --manifest and
--manifest-sha256 for a separately authenticated, already sealed generation.
Without these, only the cache row adapter runs. No hosted or QA acceptance.
"""
import argparse
import json
from collections import Counter
from decimal import Decimal, localcontext
from pathlib import Path
from types import ModuleType

import prepare_us_fundamental_selector_scope67 as base
from prepare_us_fundamental_selector_scope67 import require, sha, fingerprint

REV = "0470920e1f7d448835dc3d8bea8bf23904d4b069"
PIN = "35fbbd2fb2a3e5422ec315373b50ed8e4bd728e7b7a0fa08e7fb9c07c486091c"
PARENT = "210bc203c734d20d52062615e1db956548ab8fc6"
RECEIPT = "c8e69a44bef58c3f37c3c482ca9b34aed5985f73ef77f421c8fed6255e08615f"
CONFLICT = "original_cache_conflict"
ABSENT = "cash_only_no_cached_cash_equivalents_tuple"
DATES = (base.FILED, base.CUTOFF)
RATIOS = {"cash_ratio": ("cash_and_equivalents", "current_liabilities"),
          "current_ratio": ("current_assets", "current_liabilities"),
          "liabilities_to_assets": ("liabilities", "assets")}


def load(path):
    raw = path.read_bytes()
    require(sha(raw) == PIN and sha(Path(base.catalog.__file__).read_bytes()) == base.CATALOG,
            "producer or catalog pin")
    native = ModuleType("posthold84")
    native.__file__ = str(path)
    exec(compile(raw, str(path), "exec"), native.__dict__)
    receipt = (base.VALIDATION / "2026-12-29-us-selector-scope67-420.json").read_bytes()
    require(sha(receipt) == RECEIPT, "baseline pin")
    exclusions = json.loads(receipt)["exclusions"]
    base.proposed_holds(exclusions)
    holds = {item["observation_id"]: tuple(item["key"]) for item in exclusions}
    installed = {key for key, reason in native._REVIEWED_INSTANT_SCOPE_HOLDS.items()
                 if reason == "reviewed_" + CONFLICT}
    require(installed == set(holds.values()) and len(holds) == 4, "installed holds")
    return native, holds


# Only queries issued by the pinned normalized_statements and metrics functions
# for these non-pilot issuers. No filed-statement or market data emulation.
NET = base.QUERY.replace(" ORDER BY", " AND taxonomy='us-gaap' AND tag='NetIncomeLoss' ORDER BY")
FLOW = ("SELECT * FROM fact WHERE cik=? AND metric=? AND unit=? AND filed<=? "
        "AND end_date BETWEEN ? AND ? AND start_date<>? AND form IN (?, ?, ?, ?) "
        "ORDER BY filed DESC, accession DESC")
SPLIT = ("SELECT * FROM fact WHERE cik=? AND metric IN (?,?,?) AND unit=? "
         "AND filed<=? AND end_date BETWEEN ? AND ? AND start_date<>? AND form IN (?,?,?,?)")
TRAIL = ("SELECT * FROM fact WHERE cik=? AND metric=? AND unit='USD' "
         "AND filed<=? AND end_date BETWEEN ? AND ? AND start_date<>'' "
         "AND taxonomy='us-gaap' AND form IN ('10-K','10-K/A','10-Q','10-Q/A')")


class Rows:
    def __init__(self, cache):
        self.cik = cache["cik"]
        self.rows = {role: [base.fact(cache, role, item) for item in items]
                     for role, items in cache["fields"].items()}

    def execute(self, sql, args):
        require(args[0] == self.cik, "issuer")
        if sql in (base.QUERY, NET):
            _, role, unit, asof, cutoff, end = args
            require(end <= cutoff == asof, "cutoff")
            rows = [p for p in self.rows.get(role, ()) if p["unit"] == unit
                    and p["filed"] <= asof and p["end_date"] == end
                    and (sql != NET or (p["taxonomy"], p["tag"]) == ("us-gaap", "NetIncomeLoss"))]
        else:
            require(sql in (FLOW, SPLIT, TRAIL), "unrecognized query")
            if sql == TRAIL:
                _, role, asof, start, end = args
                roles, unit, empty = [role], "USD", ""
                forms = ("10-K", "10-K/A", "10-Q", "10-Q/A")
            else:
                _, *roles, unit, asof, start, end, empty, a, b, c, d = args
                forms = (a, b, c, d)
            rows = [p for role in roles for p in self.rows.get(role, ())
                    if p["unit"] == unit and p["filed"] <= asof and start <= p["end_date"] <= end
                    and p["start_date"] != empty and p["form"] in forms
                    and (sql != TRAIL or p["taxonomy"] == "us-gaap")]
        return sorted(rows, key=lambda p: (p["filed"], p["accession"]), reverse=True)


def check_instant(native, source, obs, cache, holds, asof):
    role, end, cik = obs["role"], obs["period_end"], obs["cik"]
    args = (cik, role, "USD", asof, asof, end)
    raw = [dict(r) for r in source.execute(base.QUERY, args)]
    reference = base.CacheRows(cache).execute(base.QUERY, args)
    # Never accept mere ambiguity as proof of a correctly retained hold.
    # Compare all raw vintages and frames, including superseded comparatives.
    def identities(rows):
        return Counter(tuple(sorted(r.items())) for r in rows)
    require(identities(raw) == identities(reference), "raw vintage mismatch")
    ambiguous = set()
    actual = native.history(source, cik, role, "instant", asof, 2, end, ambiguous)
    reason = obs["missing_reason"]
    require(reason in (CONFLICT, ABSENT, None), "unknown hold")
    expected = None if reason == ABSENT else base.fact(cache, role, obs["cache_tuple"])
    if reason == CONFLICT:
        key = holds[obs["observation_id"]]
        require(tuple(expected[k] for k in base.KEY) == key, "hold identity")
        require(expected in raw, "held raw tuple missing")
        require(not actual and ambiguous == {end}, "conflict or fallback leaked")
        if end == "2025-12-31":
            before = base.select(native, source, obs, "2026-11-11")
            prior = base.select(native, base.CacheRows(cache), obs, "2026-11-11")
            require(before == prior and prior and prior["filed"] == "2026-08-12", "prior vintage")
        return None
    require(not ambiguous and actual == ([] if expected is None else [expected]), "selection drift")
    return expected


def check_view(native, source, cik, asof, end, expected):
    frequency = "annual" if end == "2025-12-31" else "quarterly"
    view = native.normalized_statements(source, cik, frequency, asof, end)
    summary = native.metrics(source, cik, frequency, asof, end, normalized_view=view)
    lines = {r["metric"]: r for r in view["statements"]["balance_sheet"]}
    for role, fact in expected.items():
        line = lines[role]
        require(summary["facts"][role] == fact, "summary fact")
        if fact is None:
            require(line["status"] == "unavailable" and line["observation"] is None, "fallback")
        else:
            reported = dict(method="reported", inputs=[fact], start_date="", end_date=end,
                            unit="USD", value=fact["value"])
            require(line["status"] == "available" and line["observation"] == reported, "normalized")
    results = {}
    for name, (num, den) in RATIOS.items():
        a, b = expected[num], expected[den]
        ratio = summary["derived"][name]
        if not a or not b or a["value"] < 0 or b["value"] <= 0:
            require(ratio is None, "dependent ratio leak")
        else:
            require(ratio and ratio["inputs"] == [a, b] and ratio["period_end"] == end
                    and ratio["value"] == a["value"] / b["value"], "ratio mismatch")
        results[name] = None if ratio is None else ratio["value"]
    if not expected["cash_and_equivalents"]:
        require(summary["derived"]["reported_long_term_debt_less_cash"] is None, "net debt leak")
    return results


def recompute(row, operands):
    inputs = [operands[key] for key in row["operand_ids"]]
    for fact, reason in inputs:
        if reason:
            require(fact is None, "held input available")
            return None, reason
        require(fact["accession"] == row["source_accession"] and fact["unit"] == row["currency"]
                and fact["filed"] == row["source_filing_date"] == base.FILED, "lineage")
    values = [Decimal(str(f["value"])) for f, _ in inputs]
    name = row["metric"]
    if name == "working_capital":
        return values[0] - values[1], None
    if len(values) == 4:
        a, b = values[0] - values[1], values[2] - values[3]
        if name == "working_capital_change_since_fy":
            return a - b, None
    else:
        a, b = values
    growth = name.endswith("_growth_since_fy")
    require(growth or name in ("cash_to_current_liabilities", "current_ratio"), "formula")
    if not b:
        return None, "zero_base"
    if growth and a * b < 0:
        return None, "sign_change"
    if b < 0:
        return None, "negative_base"
    with localcontext() as ctx:
        ctx.prec = 50
        return a / b - int(growth), None


def evaluate(native, source, panel, cache, holds, asof):
    operands, periods, ratios = {}, {}, {}
    for obs in panel["observations"]:
        fact = check_instant(native, source, obs, cache, holds, asof)
        operands[obs["observation_id"]] = fact, obs["missing_reason"]
        periods.setdefault(obs["period_end"], {})[obs["role"]] = fact
    require(len(operands) == 12 and len(periods) == 2, "observation denominator")
    for end, expected in periods.items():
        require(len(expected) == 6, "roles")
        ratios[end] = check_view(native, source, panel["cik"], asof, end, expected)
    for row in panel["metrics"]:
        value, reason = recompute(row, operands)
        require(reason == row["missing_reason"] and not row["canonical_eligible"]
                and not row["canonical_admitted"] and
                (row["value"] is None if reason else value == Decimal(row["value"])), "metric drift")
    return ratios


def build(path, cache_dir=base.CACHE, manifest=None, trusted=None):
    native, holds = load(path)
    records, slots, metrics, ratios = [], Counter(), Counter(), Counter()
    with base.sealed(native, manifest, trusted) as (db, generation):
        for pin, panel in base.panels():
            cik = panel["cik"]
            cache, digest = native.read(cache_dir / (cik + ".json.gz"))
            require(cik == cache["cik"] and digest == panel["cache_pin"]["sha256"]
                    and cache["source_url"] == panel["cache_source"], "cache pin")
            if db is not None:
                row = db.execute("SELECT sha256 FROM source_file WHERE cik=? AND kind='companyfacts'",
                                 (cik,)).fetchone()
                require(row and row[0] == digest, "SQL cache mismatch")
            source = Rows(cache)
            results = [evaluate(native, source, panel, cache, holds, date) for date in DATES]
            require(results[0] == results[1], "date drift")
            if db is not None:
                for date in DATES:
                    require(evaluate(native, db, panel, cache, holds, date) == results[0], "SQL parity")
            reasons = {(o["period_end"], o["role"]): o["missing_reason"]
                       for o in panel["observations"]}
            held = []
            for end, block in results[0].items():
                for name, value in block.items():
                    reason = next((reasons[end, role] for role in RATIOS[name] if reasons[end, role]), None)
                    require((value is None) == bool(reason), "unexplained ratio")
                    if reason:
                        held.append(dict(period_end=end, metric=name, missing_reason=reason))
                    ratios[reason or "numeric"] += 1
            slots.update(o["missing_reason"] or "exact" for o in panel["observations"])
            metrics.update(r["missing_reason"] or "numeric" for r in panel["metrics"])
            records.append(dict(cik=cik, cache_sha256=digest, panel=pin["path"], panel_sha256=pin["sha256"],
                                metric_rows_sha256=fingerprint(panel["metrics"]),
                                native_ratio_checks=results[0], native_holds=held))
    require(len({r["cik"] for r in records}) == 13 and slots == {"exact": 148, CONFLICT: 4, ABSENT: 4}
            and metrics == {"numeric": 170, CONFLICT: 5, ABSENT: 6, "negative_base": 1}
            and ratios == {"numeric": 70, CONFLICT: 4, ABSENT: 4}, "denominator")
    return dict(schema_version=1, version="cs227-posthold-68.1.0", parent=PARENT,
                lease=[8208545064, 8208545301, 8208545534], selector_commit=REV, selector_sha256=PIN,
                baseline_sha256=RECEIPT, catalog_sha256=base.CATALOG, asof=list(DATES),
                generation=generation, execution="cache_and_sealed_sql" if generation else "cache_only",
                observations=slots, metrics=metrics, native_ratio_checks=ratios, panels=records,
                independent_review="pending", canonical_admitted=0, production_rows=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selector", type=Path, required=True)
    parser.add_argument("--cache", type=Path, default=base.CACHE)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--manifest-sha256")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.selector, args.cache, args.manifest, args.manifest_sha256)
    with args.output.open("x") as out:
        json.dump(result, out, sort_keys=True, indent=2, allow_nan=False)
        out.write("\n")
    print(sha(args.output.read_bytes()), result["execution"], result["native_ratio_checks"])
