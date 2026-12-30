"""#227 duration handoff. No database creation, transport changes or publication.

Compare pinned #420 on the #607/#609/#611 cache with the *committed* incumbent.
The returned baseline documents blockers. It is never an approval. check_bundle
can also check the same two periods in an already decoded successor for #84.
"""
import argparse
import json
import tempfile
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import prepare_us_fundamental_posthold_scope68 as post
import prepare_us_fundamental_q3_scope62 as income
import prepare_us_fundamental_cash_scope63 as cash
import prepare_us_fundamental_earnings_scope64 as earnings
from prepare_us_fundamental_selector_scope67 import (
    CACHE, CUTOFF, FILED, KEY, QUERY, VALIDATION, fact, fingerprint, require, sealed, sha,
)

MAIN = "b5b3aa8ced83c9ce55265667bd7908aca8b0feb9"
PARENT = "5089ad5c959435bbe8b9bcf2370b485b79d95be9"
INCUMBENT = "d1eea06d0e255407a36da7f26e393197603a8141e35d9032b16cd5cc5d5d0697"
PINS = {
    income: "13f10963cccd5827c7ff8dd4ec38bd39e87434cf43a078b72f0936aa3e4b4f54",
    cash: "91d5a9f9e544bdde50b7d4d34f22de674b87fa93c01b66ce1b071b48b7362bb7",
    earnings: "6f0151c208f8434a16ee74b5d0a8c06c40d0f59aba001c363e88d4927a627f1d",
}
DERIVED = ("gross_margin", "operating_margin", "net_margin", "free_cash_flow",
           "ttm_net_income", "ttm_revenue", "ttm_operating_income")
CONFLICT = "conflicting_original_occurrences"
OLDER = "prior_filing_only_no_same_filing_diluted_comparison"
BLOCK = {("0001899287", "net_income"), ("0001899287", "net_margin"),
         ("0001041024", "operating_cash_flow")}


def replay(cache, shards):
    """Reparse retained originals and recalculate all rows, including explicit holds."""
    data = {c: [] for c in income.SOURCES}
    with tempfile.TemporaryDirectory() as temp:
        for module, digest in PINS.items():
            output = Path(temp) / module.VERSION
            module.build(cache, shards, output)
            name = module.PREFIX + "receipt.json"
            raw = (VALIDATION / name).read_bytes()
            require(sha(raw) == digest and (output / name).read_bytes() == raw, "receipt drift")
            for pin in json.loads(raw)["panels"]:
                body = (VALIDATION / pin["path"]).read_bytes()
                require(len(body) == pin["bytes"] and sha(body) == pin["sha256"]
                        and (output / pin["path"]).read_bytes() == body, "panel drift")
                panel = json.loads(body)
                data[panel["cik"]].append((pin, panel))
    require(len(data) == 6 and all(len(p) == 3 for p in data.values()), "issuer denominator")
    return data


def incumbent(folder, cik):
    raw = (folder / "manifest.json").read_bytes()
    require(sha(raw) == INCUMBENT, "incumbent manifest")
    manifest = json.loads(raw)
    entry, = [r for r in manifest["issuers"] if r["cik"] == cik]
    body = (folder / entry["file"]).read_bytes()
    require(len(body) == entry["bytes"] and sha(body) == entry["sha256"], "incumbent bundle")
    bundle = json.loads(body)
    require(bundle["generation"] == manifest["generation"] and
            bundle["as_of"] == manifest["as_of"] == CUTOFF, "incumbent generation")
    return bundle, entry["sha256"]


def key(point):
    return [point[k] for k in KEY]


def evidence(cache, panels, db):
    observations = [o for _, p in panels for o in p["observations"]]
    metrics = [r for _, p in panels for r in p["metrics"]]
    index = {o["observation_id"]: o for o in observations}
    require(len(index) == len(observations) == 40 and len(metrics) == 48, "panel denominator")
    conflicts = []
    counts = Counter()
    for oid, o in index.items():
        role, item = o["role"], o["cache_tuple"]
        if not item:
            require(o["missing_reason"], "missing status")
            counts["missing"] += 1
            continue
        point = fact(cache, role, item)
        require(item in cache["fields"][role] and point["filed"] <= FILED
                and point["cik"] == o["cik"], "cache operand")
        if db is not None:
            args = (o["cik"], role, item["unit"], CUTOFF, CUTOFF, item["end"])
            require(point in [dict(r) for r in db.execute(QUERY, args)], "SQL operand")
        if o["missing_reason"]:
            occ = o.get("occurrences") or o["original_fact_witness"]["occurrences"]
            values = [[r["fact_id"], r.get("value", r.get("numeric_value")), r["decimals"]] for r in occ]
            require("conflict" in o["missing_reason"] and len({float(r[1]) for r in values}) > 1,
                    "conflict evidence")
            conflicts.append(dict(key=key(point), observation_id=oid, occurrences=values,
                                  missing_reason=o["missing_reason"]))
            counts["conflict"] += 1
        elif o.get("leg") in ("annual", "control"):
            counts["normalized_only"] += 1
        else:
            counts["original_exact"] += 1
    reasons = Counter()
    for r in metrics:
        inputs = [index[i] for i in r["operand_ids"]]
        require(all(i["cik"] == r["cik"] for i in inputs)
                and not r["canonical_eligible"] and not r["canonical_admitted"]
                and (r["value"] is None) == bool(r["missing_reason"]), "metric contract")
        if any(i["missing_reason"] for i in inputs):
            require(r["value"] is None, "held operand used")
        reasons[r["missing_reason"] or "numeric"] += 1
    return observations, conflicts, counts, reasons


def observations_by_role(view):
    return {r["metric"]: r["observation"] for rows in view["statements"].values() for r in rows}


def classify(o, observed, cache):
    """Compare the actual selected input, not only the resulting numeric value."""
    item = o["cache_tuple"]
    if not item:
        if observed is None:
            return "absent"
        require((o["cik"], o["role"], o["period_end"]) ==
                ("0001041024", "eps_diluted", "2025-09-30"), "unexpected fallback")
        prior, = observed["inputs"]
        require(prior["accession"] == "0001628280-25-051290" and prior["filed"] == "2025-11-12"
                and prior["value"] == observed["value"] == -0.05 and prior["unit"] == "USD/shares"
                and prior["start_date"] == o["period_start"] and prior["end_date"] == o["period_end"],
                "prior EPS")
        return OLDER
    point = fact(cache, o["role"], item)
    require(observed and observed["inputs"][0] == point and observed["unit"] == point["unit"]
            and observed["end_date"] == o["period_end"], "source selection")
    if "leg" in o:
        a, b = observed["inputs"]
        require(observed["method"] == "cumulative_difference" and
                all(a[k] == b[k] for k in ("cik", "metric", "start_date", "taxonomy", "tag", "unit"))
                and b["filed"] <= a["filed"] and observed["value"] == a["value"] - b["value"]
                and date.fromisoformat(b["end_date"]) + timedelta(days=1) ==
                date.fromisoformat(observed["start_date"]), "cash bridge")
    else:
        require(observed["method"] == "reported" and observed["inputs"] == [point]
                and observed["start_date"] == point["start_date"]
                and observed["value"] == point["value"], "reported")
    return CONFLICT if o["missing_reason"] else "aligned_input"


def evaluate(native, source, cache, observations, asof):
    cik = cache["cik"]
    result, statuses = {}, Counter()
    for comparative in (False, True):
        start, end, _ = income.interval(cik, "quarterly", comparative)
        view = native.normalized_statements(source, cik, "quarterly", asof, end)
        summary = native.metrics(source, cik, "quarterly", asof, end, normalized_view=view)
        lines = observations_by_role(view)
        rows = {}
        for o in observations:
            if o["period_end"] != end or not (o.get("period_type") == "quarterly" or
                                              o.get("leg") in ("current", "comparative")):
                continue
            role = o["role"]
            point = lines[role]
            status = classify(o, point, cache)
            require(not point or point["start_date"] == start, "misaligned quarter")
            statuses[status] += 1
            if role in summary["observations"]:
                require(summary["observations"][role] == point, "summary")
            group = "cash_flow" if "leg" in o else "income_statement"
            rows[role] = (group, point, status)
        require(len(rows) == 10, "quarter roles")
        for name in DERIVED:
            calc = summary["derived"][name]
            held = (cik, name) in BLOCK and not comparative
            if calc:
                require(calc["period_end"] == end and all(i["filed"] <= asof for i in calc["inputs"]),
                        "derived cutoff")
                if name == "net_margin":
                    require(calc["inputs"] == lines["net_income"]["inputs"] + lines["revenue"]["inputs"]
                            and calc["value"] == lines["net_income"]["value"] / lines["revenue"]["value"],
                            "net margin")
            rows[name] = ("derived", calc, CONFLICT if held else "native_control")
        result[end] = rows
    return result, statuses


def comparable(result, asof):
    # TTM carries the query date even when the four source quarters are identical.
    data = {}
    for end, rows in result.items():
        data[end] = {}
        for name, (group, point, status) in rows.items():
            if name.startswith("ttm_") and point:
                require(point["as_of"] == asof, "TTM as-of")
                point = {k: v for k, v in point.items() if k != "as_of"}
            data[end][name] = (group, point, status)
    return data


def compact_source(p):
    return [p[k] for k in ("accession", "filed", "form", "taxonomy", "tag",
                           "start_date", "end_date", "value", "unit")] + [None]


def check_cell(cell, point, group, sources):
    if point is None:
        require(cell is None, "expected null")
        return
    method = "derived: " + point["formula"] if group == "derived" else point["method"]
    require(cell and cell[:4] == [point["value"], point["unit"], point["start_date"], method]
            and len(cell) == 5, "history value or basis")
    require(all(type(i) is int and 0 <= i < len(sources) for i in cell[4]) and
            [sources[i] for i in cell[4]] == [compact_source(p) for p in point["inputs"]],
            "history source")


def check_bundle(bundle, cik, expected, *, successor):
    """Check decoded quarterly data only. No serving, generation or release approval.

    A same-cutoff successor must suppress conflicts, preserve the actual prior
    vintage (never reuse as same-filing EPS), and fill all expected duration gaps.
    """
    require(bundle["issuer"]["cik"] == cik and bundle["as_of"] == CUTOFF, "bundle identity")
    v = bundle["views"]["quarterly"]
    h, summary = v["statement_history"], v["summary"]
    latest = max(expected)
    require(latest == v["normalized"]["period_end"] == summary["period_end"]
            and v["normalized"]["cik"] == summary["cik"] == cik
            and v["normalized"]["as_of"] == summary["as_of"] == CUTOFF, "view identity")
    lines = observations_by_role(v["normalized"])
    delta, checks = [], Counter()
    for end, rows in expected.items():
        require(h["periods"].count(end) == 1, "history period")
        idx = h["periods"].index(end)
        for name, (group, native, status) in rows.items():
            table = h["derived"] if group == "derived" else h["statements"][group]
            cell = table[name][idx]
            exposed = status == CONFLICT
            require(exposed == ((cik, name) in BLOCK and end == latest), "hold scope")
            missing = cell is None and native is not None
            if successor:
                point = None if exposed else native
            else:
                point = None if missing else native
                require(not exposed or cell is not None, "baseline changed")
            check_cell(cell, point, group, h["sources"])
            if end == latest:
                if group == "derived":
                    require(summary["derived"][name] == point, "derived leakage")
                else:
                    line, = [r for r in v["normalized"]["statements"][group] if r["metric"] == name]
                    require(lines[name] == line["observation"] == point and
                            line["status"] == ("available" if point else "unavailable"), "normalized leakage")
                    if name in ("net_income", "eps_diluted", "revenue", "gross_profit", "operating_income",
                                "operating_cash_flow", "capital_expenditure"):
                        require(summary["observations"][name] == point, "summary leakage")
                        raw = point["inputs"][0] if point and point["method"] == "reported" else None
                        require(summary["facts"][name] == raw, "fact leakage")
            code = ("conflict_suppressed" if successor else "conflict_exposed") if exposed else (
                "older_vintage_only" if status == OLDER else
                "incumbent_gap" if missing else "matching_null" if native is None else "matching_value")
            checks[code] += 1
            if code not in ("matching_value", "matching_null"):
                delta.append(dict(period_end=end, metric=name, group=group, status=code,
                                  selected=native, same_filing_eligible=False))
    return checks, delta


def decoded_checks(folder, generation, cik, result, conflicts):
    """For #84 after its own transport verification. Input is six <CIK>.json files."""
    raw = (folder / (cik + ".json")).read_bytes()
    bundle = json.loads(raw)
    require(bundle["generation"]["sha256"] == generation, "decoded generation")
    counts, _ = check_bundle(bundle, cik, result, successor=True)
    # Reject remaining references, even if a conflicting cell was only hidden.
    sources = bundle["views"]["quarterly"]["statement_history"]["sources"]
    for hold in conflicts:
        point = dict(zip(KEY, hold["key"], strict=True))
        require(compact_source(point) not in sources, "conflicting history source")
    return dict(bundle_sha256=sha(raw), checks=counts)


def build(selector, shards, cache_dir=CACHE, projection=CACHE.parent / "read_projection",
          manifest=None, trusted=None, decoded=None, candidate_sha256=None):
    require((decoded is None and candidate_sha256 is None) or
            (decoded is not None and candidate_sha256 and len(candidate_sha256) == 64 and
             all(c in "0123456789abcdef" for c in candidate_sha256)), "decoded pin")
    native, _ = post.load(selector)
    panels = replay(cache_dir, shards)
    observations, metrics, selections, cells = (Counter() for _ in range(4))
    records = []
    with sealed(native, manifest, trusted) as (db, generation):
        for cik, batch in sorted(panels.items()):
            cache, digest = native.read(cache_dir / (cik + ".json.gz"))
            require(cache["cik"] == cik and all(p["cache_pin"]["sha256"] == digest
                    and p["cache_source"] == cache["source_url"] for _, p in batch), "cache identity")
            if db is not None:
                row = db.execute("SELECT sha256 FROM source_file WHERE cik=? AND kind='companyfacts'",
                                 (cik,)).fetchone()
                require(row and row[0] == digest, "SQL cache")
            facts, conflicts, counts, reasons = evidence(cache, batch, db)
            observations.update(counts)
            metrics.update(reasons)
            source = post.Rows(cache)
            result, stats = evaluate(native, source, cache, facts, CUTOFF)
            for asof in (FILED, CUTOFF):
                at_date, totals = ((result, stats) if asof == CUTOFF else
                                   evaluate(native, source, cache, facts, asof))
                require(totals == stats and comparable(at_date, asof) == comparable(result, CUTOFF),
                        "vintage")
                if db is not None:
                    require(evaluate(native, db, cache, facts, asof) == (at_date, totals), "SQL parity")
            selections.update(stats)
            bundle, bundle_sha = incumbent(projection, cik)
            checks, delta = check_bundle(bundle, cik, result, successor=False)
            cells.update(checks)
            successor = (decoded_checks(decoded, candidate_sha256, cik, result, conflicts)
                         if decoded is not None else None)
            records.append(dict(cik=cik, decoded_successor=successor, ticker=bundle["issuer"]["ticker"], cache_sha256=digest,
                                incumbent_bundle_sha256=bundle_sha, source=batch[0][1]["source"],
                                panels=[pin for pin, _ in batch], conflicts=conflicts,
                                native_review_sha256=fingerprint(result), history_checks=checks,
                                differences=delta))
    require(observations == {"original_exact": 175, "normalized_only": 44, "missing": 18,
                             "conflict": 3} and metrics.total() == 288 and metrics["numeric"] == 174,
            "input denominator")
    require(selections == {"aligned_input": 108, "absent": 9, CONFLICT: 2, OLDER: 1}
            and cells.total() == 204 and cells["conflict_exposed"] == 3 and
            cells["older_vintage_only"] == 1 and cells["incumbent_gap"] == 16, "selection denominator")
    return dict(schema_version=1, version="cs227-duration-69.1.0", parent=PARENT, main=MAIN,
                lease=[8209773536, 8209773791, 8209774013], selector_commit=post.REV,
                selector_sha256=post.PIN, archive_sha256=income.SHARD, selector_dates=[FILED, CUTOFF],
                receipts={m.PREFIX + "receipt.json": d for m, d in PINS.items()},
                incumbent_manifest_sha256=INCUMBENT, generation=generation,
                decoded_candidate_sha256=candidate_sha256,
                execution="cache_incumbent_and_sealed_sql" if generation else "cache_and_committed_incumbent",
                scope="Six retained US issuers, two Q3 periods. 120 statement and 84 derived cells. "
                      "Cash alignment checks the YTD input and arithmetic, not the prior leg original. "
                      "TTM controls compare projection lineage only. No host proof or new coverage.",
                source_observations=observations, panel_metrics=metrics, native_statement_inputs=selections,
                history_checks=cells, key_fields=KEY, issuers=records, disposition="hold_duration_conflicts",
                canonical_admitted=0, production_rows=0, independent_review="pending")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selector", type=Path, required=True)
    parser.add_argument("--shards", type=Path, required=True)
    parser.add_argument("--cache", type=Path, default=CACHE)
    parser.add_argument("--projection", type=Path, default=CACHE.parent / "read_projection")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--manifest-sha256")
    parser.add_argument("--decoded", type=Path, help="six separately verified successor <CIK>.json files")
    parser.add_argument("--candidate-sha256", help="expected generation of decoded successor")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    receipt = build(args.selector, args.shards, args.cache, args.projection,
                    args.manifest, args.manifest_sha256, args.decoded, args.candidate_sha256)
    with args.output.open("x") as out:
        json.dump(receipt, out, sort_keys=True, indent=2, allow_nan=False)
        out.write("\n")
    print(sha(args.output.read_bytes()), receipt["disposition"], receipt["history_checks"])
