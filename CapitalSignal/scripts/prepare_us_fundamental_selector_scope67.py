"""#227 / #84 exact instant exclusions. Read-only, no ingestion, publication or SQL creation.

Default replay feeds the pinned native history() selector cache rows, not SQL.
For a sealed #84 generation also provide --manifest and its trusted --manifest-sha256.
Use --selector for a separately checked-out, pinned #420 security_fundamentals_db.py.
An exposed conflict is evidence for review, never a successful admission gate.
"""
import argparse
import hashlib
import importlib.util
import json
import sqlite3
import sys
from collections import Counter
from contextlib import closing, contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import ingest_sp1500_fundamentals as catalog

VERSION = "cs227-selector-67.1.0"
DEFAULT = ROOT / "scripts/security_fundamentals_db.py"
VALIDATION = ROOT / "CapitalSignal/validation"
CACHE = ROOT / "CapitalSignal/data/fundamentals/companyfacts"
MAIN = "249b7ef4a5ac5def393548b997edb5986d21345a"
CANDIDATE = "f251ba2cc2fa05cb8eda106e136586ff14142c10"
SELECTORS = {
    "e1c9be80a0562f1683fdc5345f03a0e97c8364effd3b42b3415b9595e525ef76": MAIN,
    "ce3dc5f27eca65316a5ea5d8f7e227c8725ce8ccedd4a2cdf4def338b6385ee0": CANDIDATE,
}
CATALOG = "f299ba4f15eb669c234f3d49491b7ebca2172b988c355edd5d32e118e1717979"
RECEIPTS = {
    "2026-12-29-us-liquidity-scope65-receipt.json":
        "2b1bafe12fc92bd387912fbbf25b1fdda2b647a980d8ea76659e2bed131d2649",
    "2026-12-29-us-balance-scope66-receipt.json":
        "8313dbc99aa4f71e31500df856ff05a7b1b5a2940270a4aec49809e8bbe27439",
}
FILED = "2026-11-12"
CUTOFF = "2026-12-23"
EXCLUSIONS = "c38cdd4b50aab36190e6bfea8fc56f4d804f4ff6dedaa9f6a50133eaa4254e3d"
KEY = ("cik", "metric", "taxonomy", "tag", "unit", "start_date", "end_date",
       "filed", "accession", "form", "value")
QUERY = ("SELECT * FROM fact WHERE cik=? AND metric=? AND unit=? AND filed<=? AND end_date<=?"
         " AND end_date=? ORDER BY end_date DESC,filed DESC,accession DESC")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(value):
    return sha(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())


def selector(path):
    raw = path.read_bytes()
    digest = sha(raw)
    require(digest in SELECTORS and sha(Path(catalog.__file__).read_bytes()) == CATALOG, "selector pin")
    module = importlib.util.module_from_spec(importlib.util.spec_from_file_location("native84", path))
    # Execute the checked bytes, without using a possibly stale .pyc.
    exec(compile(raw, str(path), "exec"), module.__dict__)
    return module, digest


def panels():
    for name, digest in RECEIPTS.items():
        raw = (VALIDATION / name).read_bytes()
        require(sha(raw) == digest, "receipt pin")
        for pin in json.loads(raw)["panels"]:
            body = (VALIDATION / pin["path"]).read_bytes()
            require(sha(body) == pin["sha256"] and len(body) == pin["bytes"], "panel pin")
            yield pin, json.loads(body)


def fact(cache, role, item):
    return dict(cik=cache["cik"], metric=role, taxonomy=item["taxonomy"], tag=item["tag"],
                unit=item["unit"], start_date=item.get("start") or "", end_date=item["end"],
                filed=item["filed"], accession=item["accn"], form=item["form"],
                fiscal_year=item.get("fy"), fiscal_period=item.get("fp"), frame=item.get("frame") or "",
                value=item["val"], source_url=cache["source_url"])


class CacheRows:
    """Only the exact-date history query. Keep competing tags, frames and vintages."""
    def __init__(self, cache):
        self.cache = cache

    def execute(self, sql, args):
        require(sql == QUERY, "unexpected selector query")
        cik, role, unit, asof, cutoff, end = args
        require(cik == self.cache["cik"] and unit == "USD" and asof == cutoff, "query scope")
        rows = [fact(self.cache, role, p) for p in self.cache["fields"].get(role, [])
                if p["unit"] == unit and p["filed"] <= asof and p["end"] == end <= cutoff]
        return sorted(rows, key=lambda p: (p["filed"], p["accession"]), reverse=True)


@contextmanager
def sealed(native, manifest, trusted):
    """Read only an already sealed #84 generation. Never open current.json or a writable file."""
    if manifest is None:
        require(trusted is None, "missing manifest")
        yield None, None
        return
    raw = manifest.read_bytes()
    require(sha(raw) == trusted, "manifest pin")
    meta = json.loads(raw)
    digest = meta["sha256"]
    require(len(digest) == 64 and all(c in "0123456789abcdef" for c in digest), "digest")
    name = "fundamentals-" + digest + ".sqlite"
    require(meta["database"] == name and manifest.name == name + ".json", "sealed name")
    path = manifest.with_name(name)
    require(not path.is_symlink() and path.is_file() and path.stat().st_size == meta["bytes"]
            and native.file_sha256(path) == digest, "snapshot pin")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        contract = db.execute("SELECT normalization_version,source_revision FROM snapshot_contract "
                              "WHERE singleton=1").fetchone()
        require(contract and tuple(contract) == (native.NORMALIZATION_VERSION, meta["source_revision"])
                and meta["normalization_version"] == native.NORMALIZATION_VERSION, "snapshot contract")
        yield db, dict(sha256=digest, manifest_sha256=trusted, source_revision=meta["source_revision"])
    require(native.file_sha256(path) == digest, "generation changed")


def proposed_holds(exclusions):
    """Build #420-format lookup data only. Never register holds on the release module."""
    require(fingerprint(exclusions) == EXCLUSIONS, "exclusion pin")
    return {tuple(item["key"]): item["reason"] for item in exclusions}


def select(native, source, obs, asof=FILED):
    ambiguous = set()
    rows = native.history(source, obs["cik"], obs["role"], "instant", asof, 2,
                          obs["period_end"], ambiguous)
    require(not ambiguous and len(rows) <= 1, "ambiguous or suppressed selection")
    return rows[0] if rows else None


def reconcile(obs, cache, selected):
    expected = obs["cache_tuple"]
    if expected is None:
        require(selected is None and obs["missing_reason"] == "cash_only_no_cached_cash_equivalents_tuple",
                "cash-only substitution")
        return "absent_cash_equivalents"
    require(selected == fact(cache, obs["role"], expected) and expected["filed"] == FILED,
            "selector tuple mismatch")
    if obs["missing_reason"]:
        require(obs["missing_reason"] == "original_cache_conflict", "unrecognized hold")
        return "exposed_conflict"
    return "source_exact"


def dependencies(panel, states):
    counts = Counter()
    affected = []
    for row in panel["metrics"]:
        inputs = {states[key] for key in row["operand_ids"]}
        reason = row["missing_reason"]
        require(bool(inputs) and bool(reason) == (row["value"] is None)
                and not row["canonical_eligible"] and not row["canonical_admitted"], "metric gate")
        if "exposed_conflict" in inputs:
            require(reason == "original_cache_conflict", "conflict leaked")
            affected.append([row["metric"], row["period_end"]])
        elif "absent_cash_equivalents" in inputs:
            require(reason == "cash_only_no_cached_cash_equivalents_tuple", "cash leaked")
        else:
            require(reason in (None, "negative_base"), "formula hold")
        counts[reason or "numeric"] += 1
    return counts, affected


def build(cache_dir, selector_path=DEFAULT, manifest=None, trusted=None):
    native, digest = selector(selector_path)
    totals, metrics, records, exclusions = Counter(), Counter(), [], []
    with sealed(native, manifest, trusted) as (db, generation):
        for pin, panel in panels():
            cik = panel["cik"]
            cache, checksum = native.read(cache_dir / (cik + ".json.gz"))
            require(cache["cik"] == cik and checksum == panel["cache_pin"]["sha256"]
                    and cache["source_url"] == panel["cache_source"], "cache pin")
            if db is not None:
                row = db.execute("SELECT sha256 FROM source_file WHERE cik=? AND kind='companyfacts'",
                                 (cik,)).fetchone()
                require(row and row[0] == checksum, "snapshot cache mismatch")
            states, selections = {}, []
            for obs in panel["observations"]:
                oid = obs["observation_id"]
                require(oid not in states and obs["cik"] == cik, "identity")
                chosen = select(native, CacheRows(cache), obs)
                require(select(native, CacheRows(cache), obs, CUTOFF) == chosen, "later vintage drift")
                if db is not None:
                    for asof in (FILED, CUTOFF):
                        require(select(native, db, obs, asof) == chosen, "SQL selection drift")
                state = reconcile(obs, cache, chosen)
                states[oid] = state
                selections.append([oid, state, chosen])
                if state == "exposed_conflict":
                    exclusions.append(dict(key=[chosen[k] for k in KEY], observation_id=oid,
                                           reason=obs["missing_reason"], panel_sha256=pin["sha256"]))
            counts, affected = dependencies(panel, states)
            require(len(states) == 12 and sum(counts.values()) == 14, "panel denominator")
            totals.update(states.values())
            metrics.update(counts)
            records.append(dict(cik=cik, panel=pin["path"], panel_sha256=pin["sha256"],
                                cache_sha256=checksum, selections_sha256=fingerprint(selections),
                                observations=Counter(states.values()), metrics=counts, blocked_by_conflict=affected))
    require(len({r["cik"] for r in records}) == 13 and len(proposed_holds(exclusions)) == 4,
            "exclusion denominator")
    return dict(schema_version=1, version=VERSION, asof=[FILED, CUTOFF], selector_commit=SELECTORS[digest],
                selector_sha256=digest, catalog_sha256=CATALOG, receipts=RECEIPTS, generation=generation,
                execution="cache_plus_sealed_sql" if generation else "cache_rows_only",
                parent="dbcf3fbe3977b75c1d5f07f80b8b8f458739f965", lease=[8207295777, 8207296021, 8207296234],
                observations=totals, metrics=metrics, panels=records, exclusion_key=KEY, exclusions=exclusions,
                action="Hold the selected instant after ranking. Block fallback and dependent outputs. "
                       "Keep prior as-of dates and unrelated accessions intact. Independent review required.",
                admission_gate="blocked_exposed_conflicts", canonical_admitted=0, production_rows=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=CACHE)
    parser.add_argument("--selector", type=Path, default=DEFAULT)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--manifest-sha256")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = build(args.cache, args.selector, args.manifest, args.manifest_sha256)
    with args.output.open("x") as stream:
        json.dump(report, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    print(sha(args.output.read_bytes()), report["observations"], report["metrics"])
