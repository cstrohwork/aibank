"""#227 duration gap disposition for #84. No writes to SQL or transport.

Default: original/cache vs committed incidence. Optional: additionally require
sealed SQL and independently pinned, already decoded CIK.json files together.
Parity with native output does not override economic holds.
"""
import argparse
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

import prepare_us_fundamental_bridgeparity_scope72 as parity
from prepare_us_fundamental_bridgeparity_scope72 import (
    CACHE, CUTOFF, VALIDATION, fingerprint, history, post, require, sha,
)

q = parity.t.q
PARENT = "13c7624cd0bd365433899952a42cdd213ff9b96b"
RECEIPT = "6fbeed8bf8b3625bc151f7af3e0472cb8725f40f585571511bb39251890a731c"
GEN = ("sha256", "source_revision", "normalization_version", "published_at",
       "cache_issuer_denominator", "counts", "scope")


def unique(items):
    obj = dict(items)
    require(len(obj) == len(items), "duplicate key")
    return obj


def strict(raw):
    obj = json.loads(raw, object_pairs_hook=unique)
    json.dumps(obj, allow_nan=False)
    return obj


def bind(raw, digest, generation, cache, ticker):
    require(sha(raw) == digest, "decoded digest")
    b = strict(raw)
    require(fingerprint(b["generation"]) == fingerprint(generation), "generation metadata")
    issuer = b["issuer"]
    for k, v in dict(cik=cache["cik"], name=cache["entity_name"], ticker=ticker,
                     retrieved_at=cache["retrieved_at"], companyfacts_url=cache["source_url"]).items():
        require(issuer[k] == v, "stale issuer " + k)
    return b


def expected(native, cache, record):
    # #70 already verifies that only the three intended suppressions changed.
    source, cik = post.Rows(cache), cache["cik"]
    q.selected(native, source, record, CUTOFF)
    changes = {(d["period_end"], d["metric"]): d for d in record["differences"]}
    out = {}
    for year in (2025, 2026):
        end = parity.t.boundary(cik, year)
        v, m = parity.view(native, source, cik, CUTOFF, end)
        lines = history.observations_by_role(v)
        rows = out[end] = {}
        for role in (*q.cash.TAGS, *q.income.ROLES, "net_income", "eps_basic", "eps_diluted",
                     *history.DERIVED):
            group = ("derived" if role in history.DERIVED else
                     "cash_flow" if role in q.cash.TAGS else "income_statement")
            point = m["derived"][role] if group == "derived" else lines[role]
            d = changes.get((end, role), {})
            status = "control"
            if d.get("status") == "conflict_exposed":
                require(point is None, "native hold")
                # #69 check_bundle expects the exposure marker, even on successor.
                status = history.CONFLICT
            if d.get("status") == "older_vintage_only":
                status = history.OLDER
            rows[role] = (group, point, status)
        require(len(rows) == 17, "role denominator")
    return out


def decoded_check(bundle, record, controls):
    counts, _ = history.check_bundle(bundle, record["cik"], controls, successor=True)
    sources = bundle["views"]["quarterly"]["statement_history"]["sources"]
    for hold in record["conflicts"]:
        point = dict(zip(history.KEY, hold["key"], strict=True))
        require(history.compact_source(point) not in sources, "dangling conflict")
    require(counts.total() == 34, "decoded denominator")
    return counts


def classify(cache, batch, bridge, controls):
    exact = {}
    metrics = []
    for _, p in batch:
        metrics.extend(p["metrics"])
        for o in p["observations"]:
            if not o["missing_reason"] and o.get("leg") not in ("annual", "control"):
                key = fingerprint(history.fact(cache, o["role"], o["cache_tuple"]))
                exact[key] = o["observation_id"]
    gaps, impacted = [], set()
    for end, role in bridge["native_only_gaps"]:
        group, point, _ = controls[end][role]
        row = dict(period_end=end, metric=role, unit=point["unit"], native_value=point["value"],
                   native_sha256=fingerprint(point), canonical_admitted=False, canonical_eligible=False)
        if group == "cash_flow":
            obs, = [x for x in bridge["observations"] if x["role"] == role and x["period_end"] == end]
            require(point["inputs"] == [obs["nine_month"], obs["h1"]] and
                    exact[fingerprint(obs["nine_month"])] == obs["nine_month_id"], "cash source")
            require(obs["h1_basis"] == "normalized_only", "H1 status")
            reason = obs["missing_reason"] or "h1_original_unverified"
            refs = [obs["observation_id"]]
            earlier = [obs[k] for k in ("h1", "control_h1", "control_nine_month") if k in obs]
            row.update(earlier_controls=earlier, prior_vintage_value=obs.get("control_q3"),
                       current_9m_original=obs["nine_month_id"])
        else:
            require(role in ("eps_basic", "gross_profit", "gross_margin"), "unexpected role")
            refs = [exact[fingerprint(i)] for i in point["inputs"]]
            if role == "gross_margin":
                margin, = [m for m in metrics if m["metric"] == role and m["period_type"] == "quarterly"
                           and m["period_end"] == end]
                a, b = [i["value"] for i in point["inputs"]]
                ratio, err = q.income.y.ratio(Decimal(a), Decimal(b))
                require(not err and margin["operand_ids"] == refs and
                        Decimal(margin["value"]) == ratio and point["value"] == a / b,
                        "gross margin")
            reason = None
        # Revenue is a denominator, not itself an incumbent gap.
        impacted.add(refs[0])
        row.update(operand_ids=refs, missing_reason=reason, value=None if reason else str(point["value"]),
                   status="held" if reason else "original_backed_for_review")
        if role == "gross_margin":
            row["value"] = margin["value"]
        gaps.append(row)
    related = [m for m in metrics + bridge["metrics"] if m["period_type"] == "quarterly"
               and "_yoy" in m["metric"] and impacted.intersection(m["operand_ids"])]
    require(len({m["metric"] for m in related}) == len(related), "duplicate growth")
    require(all(not m["canonical_eligible"] and not m["canonical_admitted"] and
                (m["value"] is None) == bool(m["missing_reason"]) for m in related), "growth status")
    return gaps, related


def build(selector, shards, cache_dir=CACHE, projection=CACHE.parent / "read_projection",
          manifest=None, trusted=None, revision=None, decoded=None, pins=None, pins_sha256=None):
    options = (manifest, trusted, revision, decoded, pins, pins_sha256)
    require(all(x is None for x in options) or all(options), "joint seal and decoded pins required")
    base, cash, _ = map(parity.pinned, parity.PINS)
    receipt = (VALIDATION / "2026-12-30-us-bridgeparity-scope72.json").read_bytes()
    require(sha(receipt) == RECEIPT, "scope72 pin")
    gen = None
    if manifest:
        raw, hashes = manifest.read_bytes(), pins.read_bytes()
        require(sha(raw) == trusted and sha(hashes) == pins_sha256, "trusted metadata")
        meta, digests = strict(raw), strict(hashes)
        require(meta["source_revision"] == revision and digests.keys() == base.keys(), "revision or CIKs")
        gen = {k: meta[k] for k in GEN}
    # Compare the complete SQL/cache multiset and both dates before using cache
    # controls as decoded expectations. Same immutable manifest digest throughout.
    result = parity.build(selector, shards, cache_dir, manifest, trusted, revision)
    if gen:
        require(result["generation"]["sha256"] == gen["sha256"], "seal binding")
    baseline = dict(result, generation=None, sql_status="not_run")
    require(baseline == strict(receipt), "inventory drift")
    native = q.producer(selector)
    issuers, counts, reasons = [], Counter(), Counter()
    for cik, r in base.items():
        cache, digest = native.read(cache_dir / (cik + ".json.gz"))
        require(digest == r["cache_sha256"] and cache["cik"] == cik, "cache drift")
        incumbent, old_sha = history.incumbent(projection, cik)
        require(old_sha == r["incumbent_bundle_sha256"], "incumbent drift")
        controls = expected(native, cache, r)
        batch = []
        for pin in r["panels"]:
            raw = (VALIDATION / pin["path"]).read_bytes()
            require(sha(raw) == pin["sha256"], "panel pin")
            batch.append((pin, strict(raw)))
        gaps, growth = classify(cache, batch, cash[cik], controls)
        for g in gaps:
            h = incumbent["views"]["quarterly"]["statement_history"]
            group = controls[g["period_end"]][g["metric"]][0]
            table = h["derived"] if group == "derived" else h["statements"][group]
            require(table[g["metric"]][h["periods"].index(g["period_end"])] is None, "not a gap")
            reasons[g["missing_reason"] or "original_backed"] += 1
        old = incumbent["issuer"]["retrieved_at"]
        # Negative controls only. Do not catch exceptions from the actual candidate.
        try:
            decoded_check(incumbent, r, controls)
            mismatch = None
        except ValueError as err:
            mismatch = str(err)
        require(mismatch == {"RMTI": "expected null", "CRWV": "history value or basis",
                             "AMPX": "history value or basis"}.get(r["ticker"]), "incumbent control")
        counts.update(incumbent_cell_rejections=int(bool(mismatch)),
                      incumbent_cell_or_retrieval_rejections=int(bool(mismatch) or old != cache["retrieved_at"]))
        checks = None
        if gen:
            raw = (decoded / (cik + ".json")).read_bytes()
            checks = decoded_check(bind(raw, digests[cik], gen, cache, r["ticker"]), r, controls)
        counts.update(gaps=len(gaps), growth=len(growth), held_growth=sum(m["value"] is None for m in growth),
                      retrieval_changes=int(old != cache["retrieved_at"]), decoded_cells=checks.total() if checks else 0)
        issuers.append(dict(cik=cik, ticker=r["ticker"], cache_sha256=digest, incumbent_sha256=old_sha,
                            incumbent_first_cell_error=mismatch,
                            incumbent_retrieved=old, cache_retrieved=cache["retrieved_at"],
                            source=r["source"], gaps=gaps, related_growth=growth, decoded_checks=checks))
    require(reasons == {"original_backed": 8, "h1_original_unverified": 6, q.DRIFT: 2}
            and counts["retrieval_changes"] == 3 and counts["gaps"] == 16
            and counts["growth"] == 14 and counts["held_growth"] == 7, "gap denominator")
    return dict(version="cs227-gaplineage-73.1.0", parent=PARENT, inventory_sha256=RECEIPT,
                selector_commit=q.REV, selector_sha256=q.PIN, as_of=CUTOFF, issuers=issuers,
                generation=result["generation"], decoded_pins_sha256=pins_sha256,
                sql_status=result["sql_status"], counts=counts, gap_reasons=reasons,
                disposition="hold_pending_original_and_independent_review", canonical_admitted=0,
                notes="Native values are diagnostics. Gap operand IDs resolve in #607/#611/#625. "
                      "Related growth is nonadditive. SQL/decoded parity cannot clear vintage or original holds.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("selector", "shards", "output", "manifest", "decoded", "pins"):
        p.add_argument("--"+arg, type=Path, required=arg in ("selector", "shards", "output"))
    p.add_argument("--manifest-sha256", dest="trusted")
    p.add_argument("--source-revision", dest="revision")
    p.add_argument("--pins-sha256")
    args = vars(p.parse_args())
    out = args.pop("output")
    data = build(**args)
    with out.open("x") as f:
        json.dump(data, f, allow_nan=False, separators=(",", ":"), sort_keys=True)
        f.write("\n")
    print(sha(out.read_bytes()), data["counts"], data["gap_reasons"])
