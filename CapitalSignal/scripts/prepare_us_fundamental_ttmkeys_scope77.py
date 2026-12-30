"""Review-only TTM key and original filing dependencies for #84.

The coarse business key deliberately catches different windows, versions and
vintages at one fiscal end. Never overwrite, sum, or release overlapping rows.
"""
import argparse
import gzip
import hashlib
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "validation"
PARENT = "5d4f1840513a89a38330b28fc2182922b880a96e"
MAIN = "bc71b3c8415371b88df1fe282bdbd19b1ab77024"
ARCHIVE = "a6befe973248102ef6a2bde4387dc21c71014d85"
PINS = {
    "2026-12-28-us-russell-review-cursor-131-226-receipt.json": "bdb8eacbab64d0f968102a1c865f1f1e13519de9",
    "2026-12-28-us-russell-review-cursor-19-66-receipt.json": "d74dfe1bbbeea6385ae1f7ae38a18d8504e68a7c",
    "2026-12-28-us-russell-review-cursor-227-354-13.json": "2103f980c05af2189904970dbe2982427d2c1c91",
    "2026-12-28-us-russell-review-cursor-227-354-receipt.json": "2908f33f7b920277fbb7cc40196dbf253037894b",
    "2026-12-28-us-russell-review-cursor-67-130-03.json": "491c913e70be06ba8acc46da3b76291dcec560b5",
    "2026-12-28-us-russell-review-cursor-67-130-receipt.json": "55da9742867291779e07af96c183dc63fa1a95ab",
    "2026-12-28-us-russell-review-cursor-metrics-receipt.json": "9044ce232c045992c332838d2e8b9af2d69e9d09",
    "2026-12-29-us-cash-scope63-0000008063.json": "cb9ae61b662c6e2d02586ce264705771995d2f80",
    "2026-12-29-us-cash-scope63-0001034760.json": "cfb6f8f1462a86a85d4578a5f4c77ec957d8966d",
    "2026-12-29-us-cash-scope63-0001041024.json": "bae498139251d7a9c8da421cfc042579e87e7c09",
    "2026-12-29-us-cash-scope63-0001706946.json": "9dee1736695c8f3df0e4457834ab7880f7270c06",
    "2026-12-29-us-cash-scope63-0001769628.json": "83b95d52f132730bdbd2ee2da12b6577eeafcfa3",
    "2026-12-29-us-cash-scope63-0001899287.json": "38369b5f6cbb4888a714cbf823700ecf8d26c0c7",
    "2026-12-29-us-russell-review-cursor-355-563-receipt.json": "d0991c00d55379e80dc320c3de2fdb233d50f94d",
    "2026-12-30-us-ttmcash-scope76.json": "b8c7de7b2600f18bf579086443a7aca99cddec70",
    "2026-12-30-us-ttmincome-scope71.json": "5eebe9adc9dfc62cf572bfa71cd1283e5882cea9"
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()


def verified(path, pin):
    raw = path.read_bytes()
    header = f"blob {len(raw)}\0".encode()
    require(hashlib.sha1(header + raw).hexdigest() == pin, f"drift {path}")
    return raw


def key(r):
    require(r["period_type"] == "ttm" and r["currency"] == "USD", "basis")
    metric = r["metric"]
    # Broader FCF names trigger review, never an assertion of equivalence.
    return r["cik"], r["period_end"], "cfo_less_cash_ppe" if metric == "free_cash_flow" else metric


def distinct(index, k, value):
    require(k not in index, f"collision {k}")
    index[k] = value


def cursor(data, cohort):
    roster, prior = {}, {}
    for name, doc in data.items():
        if not name.endswith("-receipt.json"):
            continue
        for batch in doc["cohorts"]:
            for cik in batch["ciks"]:
                distinct(roster, cik, batch["path"])
                if cik not in cohort:
                    continue
                panel = data[batch["path"]]
                matches = [r for r in panel["rows"] if r["cik"] == cik and r["period_type"] == "ttm"]
                require(len(matches) == 9, "cursor coverage")
                for r in matches:
                    distinct(prior, key(r), dict(path=batch["path"], row_sha256=digest(encode(r)),
                                                 metric=r["metric"], status=r["status"], value=r["value"],
                                                 as_of=r["as_of"]))
    require(len(roster) == 563, "cursor denominator")
    return prior


def dependencies(cash, income, comparisons):
    cik = cash["cik"]
    source = cash["source"]
    require(source == income["source"] == comparisons["source"] and
            cash["cache_pin"]["sha256"] == income["cache_sha256"] == comparisons["cache_sha256"]
            and source["cik"] == cik == income["cik"] == comparisons["cik"], "issuer identity")
    filings, links = {}, {}

    def register(fact):
        if not fact:
            return set()
        acc = fact.get("accn") or fact["accession"]
        meta = dict(cik=cik, accession=acc, form=fact["form"], filed=fact["filed"])
        require(fact.get("cik", cik) == cik and meta["filed"] <= "2026-12-23"
                and meta["form"] in ("10-Q", "10-K") and filings.setdefault(acc, meta) == meta,
                "filing metadata")
        return {acc}

    for o in cash["observations"]:
        distinct(links, o["observation_id"], register(o["cache_tuple"]))
    for o in income["observations"]:
        refs = set().union(*(register(v) for v in o["legs"].values()))
        distinct(links, o["observation_id"], refs)

    def union(ids):
        return set().union(*(links[k] for k in ids))

    # Resolve prior FCF after its CFO and PP&E components, independent of row order.
    for o in sorted(comparisons["observations"], key=lambda x: x["role"] == "cfo_less_cash_ppe"):
        evidence = o["evidence"]
        if isinstance(evidence, dict):
            refs = union(evidence["scope63"].values())
            for series in evidence["history"].values():
                for fact in series:
                    refs.update(register(fact))
        else:
            refs = union(evidence)
        distinct(links, o["observation_id"], refs)
    return filings, union


def check_archive(meta, entry, source):
    latest = meta["accession"] == source["accession"]
    if entry is None:
        require(not latest, "missing current")
        return "absent_from_retained_ledger"
    require(all(entry[k] == meta[k] for k in ("cik", "accession", "form"))
            and entry["filing_date"] == meta["filed"], "archive identity")
    if latest:
        require(entry["status"] == "archived" and entry["sha256"] == source["raw_sha256"]
                and entry["raw_bytes"] == source["raw_bytes"], "current source mismatch")
        return "current_parent_digest_matched"
    return "earlier_" + entry["status"] + "_pending_original_review"


def build(ledger):
    raw = verified(ledger, ARCHIVE)
    archive = json.loads(gzip.decompress(raw))
    data, hashes = {}, {}
    for name, pin in PINS.items():
        blob = verified(ROOT / name, pin)
        data[name] = json.loads(blob)
        hashes[name] = digest(blob)
    income, cash, comparisons = {}, {}, {}
    for name, doc in data.items():
        if "scope63" in name:
            distinct(cash, doc["cik"], doc)
        elif "scope71" in name or "scope76" in name:
            require(doc["as_of"] == "2026-12-23", "cutoff")
            for i in doc["issuers"]:
                distinct(income if "scope71" in name else comparisons, i["cik"], i)
    require(len(cash) == 6 and cash.keys() == income.keys() == comparisons.keys(), "cohort")
    prior = cursor(data, cash)
    rows, required, impacts = {}, {}, Counter()
    for cik, panel in cash.items():
        source = panel["source"]
        filings, resolve = dependencies(panel, income[cik], comparisons[cik])
        for acc, meta in filings.items():
            status = check_archive(meta, archive.get(acc), source)
            distinct(required, acc, dict(meta, status=status))
        for pr, group in ((609, panel), (627, income[cik]), (635, comparisons[cik])):
            for r in group["metrics"]:
                if r["period_type"] != "ttm":
                    require(pr == 609, "unexpected period")
                    continue
                require(r["cik"] == cik and r["source_accession"] == source["accession"]
                        and r["source_filing_date"] == source["official_filing_date"]
                        and not r["canonical_admitted"] and not r["canonical_eligible"]
                        and r["independent_review"] == "pending", "row identity or eligibility")
                refs = sorted(resolve(r["operand_ids"]))
                numeric = r["value"] is not None
                require(numeric != bool(r["missing_reason"]), "null reason")
                if numeric:
                    require(Decimal(r["value"]).is_finite() and r["days"] == 365
                            and source["accession"] in refs and len(refs) >= 3, "numeric evidence")
                    impacts.update(refs)
                k = key(r)
                distinct(rows, k, dict(key=k, parent_pr=pr, row_sha256=digest(encode(r)),
                                       accessions=refs, prior_cursor=prior.get(k),
                                       reason=r["missing_reason"], canonical_eligible=False,
                                       missing_originals=[a for a in refs if required[a]["status"] ==
                                                          "absent_from_retained_ledger"],
                                       release_value=None, release_hold=r["missing_reason"] or
                                       "original_review_and_release_checks_pending"))
    for acc, meta in required.items():
        meta["numeric_dependencies"] = impacts[acc]
    overlap = rows.keys() & prior.keys()
    require(len(rows) == 324, "TTM denominator")
    return dict(version="cs227-ttmkeys-77.1.0", parent=PARENT, ledger_revision=MAIN,
                ledger_git=ARCHIVE, ledger_sha256=digest(raw), ledger_count=len(archive),
                inputs_sha256=hashes, slots=len(rows), numeric=sum(not r["reason"] for r in rows.values()),
                cursor_issuers=563, cursor_slots=len(prior), overlap=len(overlap),
                overlap_numeric=sum(not rows[k]["reason"] for k in overlap),
                cursor_only=[dict(key=k, **prior[k]) for k in sorted(prior.keys()-rows.keys())],
                filings=required, rows=list(rows.values()), canonical_admitted=0, independent_review="pending",
                limits="Review index only. Join by parent PR and SHA256 of sorted compact JSON row plus LF. "
                       "CIK/end/metric collision on USD TTM includes FCF aliases. No cross-vintage overwrite. "
                       "Held rows list only observed evidence. Ledger presence does not authenticate earlier originals. "
                       "Deduplication outside these parents and Russell cursor, sealed and hosted checks pending.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.ledger)
    with args.output.open("xb") as out:
        out.write(encode(result))
