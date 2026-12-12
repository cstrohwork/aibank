#!/usr/bin/env python3
"""Load and reconcile a shadow candidate against a pinned SEC archive checkpoint."""
import argparse
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, localcontext
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
from tempfile import NamedTemporaryFile
from time import perf_counter

from duckdb import ConstraintException, ConversionException

from ownership_store import (
    INVALID_MATCHED_FUND_LEI, FilingDateEvidence, assert_totals, candidate_digest, check_filing_date,
    cik_id, cusip_valid, filing_totals, fund_identity, load_filing, load_issuer_observations, open_store, position_rows,
)


ROOT = "CapitalSignal/data/history/"
FORMS = {"13F-HR": "13f", "13F-HR/A": "13f", "NPORT-P": "funds", "NPORT-P/A": "funds"}


def audited_date_evidence(raw, digest, ref, quarter):
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("filing-date audit checksum differs")
    report = json.loads(raw)
    if (
        report["source_commit"] != ref or report["quarter"] != quarter
        or report["unresolved_selected"] or report["errors"]
    ):
        raise ValueError("filing-date audit does not match the checkpoint or has unresolved selections")
    verified = {}
    for row in report["findings"]:
        if row["classification"] != "official_filing_date_matches_catalogue":
            continue
        accession = row["accession"]
        if accession in verified or not all(re.fullmatch(r"[0-9a-f]{64}", row[key])
                                            for key in ("raw_sha256", "release_sha256", "normalized_sha256")):
            raise ValueError("invalid or duplicate filing-date evidence")
        verified[accession] = row
    if len(verified) != report["results"].get("official_filing_date_matches_catalogue", 0):
        raise ValueError("filing-date audit totals differ from its evidence")
    return verified


def inventory(catalogue, archive, start, end, *, dates=None, source_commit=None, audit_digest=None):
    expected = {row["accession"]: row for row in catalogue}
    dates = dates or {}
    counts = Counter()
    candidates = []
    for accession in sorted(expected.keys() | archive.keys()):
        catalogued, archived = expected.get(accession), archive.get(accession)
        sources = [row for row in (catalogued, archived) if row is not None]
        if not any(row["form"] in FORMS and start <= row["filing_date"] < end for row in sources):
            continue
        if not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accession):
            raise ValueError("invalid accession in source checkpoint")
        counts["discovered"] += 1
        if catalogued is not None:
            counts["in_catalogue"] += 1
        else:
            counts["archive_state_only"] += 1
        conflict = len({(row["form"], row["filing_date"], row["cik"]) for row in sources}) != 1
        proof = dates.get(accession)
        if conflict and proof is None:
            counts["metadata_conflict"] += 1
            continue
        if not archived or archived.get("status") != "archived":
            counts["not_archived"] += 1
            continue
        form = archived["form"]
        path = f"normalized/{FORMS[form]}/{accession}.json.gz"
        paths = archived.get("normalized_files") or []
        if not paths:
            counts["no_normalized_document"] += 1
        elif paths != ["history/" + path]:
            counts["normalized_path_conflict"] += 1
        else:
            counts["normalized_document_listed"] += 1
            if proof is not None:
                if (
                    not conflict or not catalogued
                    or not start <= catalogued["filing_date"] < end
                    or (catalogued["form"], catalogued["cik"]) != (form, archived["cik"])
                    or (proof["form"], proof["archive_filing_date"], proof["acceptance_date"],
                        proof["official_filing_date"], proof["catalogue_filing_date"],
                        proof["raw_sha256"], proof["release_sha256"])
                    != (form, archived["filing_date"], archived["filing_date"],
                        catalogued["filing_date"], catalogued["filing_date"],
                        archived["sha256"], archived["release_asset_sha256"])
                ):
                    raise ValueError(f"filing-date evidence conflicts with checkpoint for {accession}")
                evidence = FilingDateEvidence(
                    date.fromisoformat(archived["filing_date"]), date.fromisoformat(catalogued["filing_date"]),
                    date.fromisoformat(proof["acceptance_date"]), proof["raw_sha256"], proof["release_sha256"],
                    source_commit, audit_digest,
                )
                archived = {**archived, "date_evidence": evidence, "audited_normalized": proof}
                counts["verified_filing_date_corrections"] += 1
            candidates.append((archived, ROOT + path))
    if counts["verified_filing_date_corrections"] != len(dates):
        raise ValueError("filing-date evidence includes unverifiable accessions")
    return counts, candidates


def expected_totals(raw, doc, firm):
    with localcontext() as ctx:
        ctx.prec = 50
        expected = Decimal(0)
        for position in doc["holdings"]:
            usd = position.get("value_usd" if firm else "reported_value_usd")
            if usd is None and firm and doc.get("legacy_value_thousands_field_contains") == "USD":
                usd = position["value_thousands"]
            expected += Decimal(str(usd))
    return hashlib.sha256(raw).hexdigest(), len(doc["holdings"]), expected


def reconcile(db, accession, form, raw, doc, *, insert, date_evidence=None):
    firm = FORMS[form] == "13f"
    expected = expected_totals(raw, doc, firm)
    if insert:
        changed = load_filing(db, doc, expected[0], date_evidence=date_evidence, source_totals=expected)
        return changed, expected[1]
    return False, assert_totals(expected, filing_totals(db, accession, "firm" if firm else "fund"))


def stored_totals(db):
    evidence = {}
    for family, table in (("firm", "firm_holdings"), ("fund", "fund_holdings")):
        rows = db.execute(f"""
            SELECT f.accession, f.normalized_sha256, count(h.source_row), coalesce(sum(h.value_usd), 0)
            FROM filings f LEFT JOIN {table} h USING (accession)
            WHERE f.family = ?
            GROUP BY f.accession, f.normalized_sha256
        """, [family]).fetchall()
        evidence.update((accession, (digest, count, value)) for accession, digest, count, value in rows)
    return evidence


def read_batch(process, ref, path):
    process.stdin.write(f"{ref}:{path}\n".encode())
    process.stdin.flush()
    fields = process.stdout.readline().split()
    if len(fields) == 2 and fields[1] == b"missing":
        raise FileNotFoundError(path)
    if len(fields) != 3 or fields[1] != b"blob":
        raise OSError("unexpected git blob response")
    size = int(fields[2])
    blob = process.stdout.read(size)
    if len(blob) != size or process.stdout.read(1) != b"\n":
        raise OSError("incomplete git blob response")
    return gzip.decompress(blob)


def decode_document(source, raw):
    doc = json.loads(raw, parse_float=Decimal)
    form = source["form"]
    identity = "manager_cik" if FORMS[form] == "13f" else "registrant_cik"
    if (doc["accession"], doc["form"], doc["filing_date"], doc[identity], doc["source"]) != (
        source["accession"], form, source["filing_date"], source["cik"], source["source"]
    ):
        raise ValueError("normalized document and checkpoint metadata disagree")
    return doc


def identity_quarantine(raw, digest, ref, quarter):
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("identity audit checksum differs")
    report = json.loads(raw)
    failures = report["failures"]
    if (
        report["schema_version"] != 2 or (report["source_commit"], report["quarter"]) != (ref, quarter)
        or not report["verify_only"] or report["sample_per_form"] is not None or not failures
        or report.get("identity_quarantine")
        or len(failures) != report["selected"] - report["results"].get("reconciled", 0)
    ):
        raise ValueError("identity quarantine requires a complete checkpoint audit with verified failures")
    accessions = set()
    for item in failures:
        accession = item["accession"]
        if (
            item["reason"] != INVALID_MATCHED_FUND_LEI or accession in accessions
            or not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accession)
        ):
            raise ValueError("unsupported or duplicate identity quarantine evidence")
        accessions.add(accession)
    return accessions


def quarantine_totals(process, ref, candidates, accessions):
    verified = {}
    for source, path in candidates:
        accession = source["accession"]
        if accession not in accessions or FORMS[source["form"]] != "funds":
            continue
        raw = read_batch(process, ref, path)
        doc = decode_document(source, raw)
        try:
            fund_identity(doc, cik_id(source["cik"]))
        except ValueError as error:
            if str(error) != INVALID_MATCHED_FUND_LEI:
                raise
            verified[accession] = expected_totals(raw, doc, False)
    if verified.keys() != accessions:
        raise ValueError("pinned normalized filings do not substantiate the requested quarantine")
    return verified


def stored_security_rows(db, security_ids):
    records = defaultdict(list)
    for family, table in (("firm", "firm_holdings"), ("fund", "fund_holdings")):
        for row in db.execute(f"""
            SELECT * FROM {table}
            WHERE security_id IN (SELECT unnest(?))
            ORDER BY accession, source_row
        """, [sorted(security_ids)]).fetchall():
            records[family, row[0]].append(row)
    return records


def verify_security_rows(doc, family, securities, persisted):
    expected = list(position_rows(doc, family, security_ids=securities))
    if expected != persisted:
        raise ValueError("position lines differ from the normalized source for selected CUSIPs")
    return expected


def audit(db, process, ref, candidates, insert, security_ids=()):
    checked = Counter()
    failures = []
    stored = None if insert else stored_totals(db)
    selected_rows = stored_security_rows(db, security_ids) if security_ids else {}
    security_counts = {"firm": Counter(), "fund": Counter()}
    for source, path in candidates:
        accession, form = source["accession"], source["form"]
        try:
            raw = read_batch(process, ref, path)
            doc = decode_document(source, raw)
            evidence = source.get("date_evidence")
            if evidence is not None:
                proof = source["audited_normalized"]
                if (hashlib.sha256(raw).hexdigest(), doc["report_date"], len(doc["holdings"])) != (
                    proof["normalized_sha256"], proof["reporting_period"], proof["normalized_rows"],
                ):
                    raise ValueError("normalized document differs from filing-date audit")
            if insert:
                changed, count = reconcile(db, accession, form, raw, doc, insert=True, date_evidence=evidence)
            else:
                changed = False
                if FORMS[form] == "funds":
                    fund_identity(doc, cik_id(source["cik"]))
                count = assert_totals(expected_totals(raw, doc, FORMS[form] == "13f"), stored.get(accession))
                if evidence is not None:
                    check_filing_date(db, accession, evidence)
                if security_ids:
                    family = "firm" if FORMS[form] == "13f" else "fund"
                    rows = verify_security_rows(doc, family, security_ids, selected_rows.get((family, accession), []))
                    security_counts[family].update(row[2][6:] for row in rows)
        except (ValueError, KeyError, ArithmeticError, EOFError, FileNotFoundError,
                gzip.BadGzipFile, ConstraintException, ConversionException) as exc:
            failures.append({"accession": accession, "reason": str(exc)})
        else:
            checked["reconciled"] += 1
            checked["inserted"] += int(changed)
            checked[FORMS[form] + "_rows"] += count
            if evidence is not None:
                checked["filing_date_corrections_reconciled"] += 1
    return checked, failures, security_counts


def next_batch(db, candidates, limit):
    # Previously committed rows are skipped only for bounded ingestion. A full
    # verify-only pass still checks each accession against the pinned source.
    loaded = {row[0] for row in db.execute("SELECT accession FROM filings").fetchall()}
    remaining = [candidate for candidate in candidates if candidate[0]["accession"] not in loaded]
    return remaining[:limit], len(candidates) - len(remaining), max(0, len(remaining) - limit)


def added_candidates(previous, current, changed_paths):
    def identities(candidates):
        return {
            source["accession"]: (source["form"], source["cik"], source["filing_date"], path)
            for source, path in candidates
        }

    before, after = identities(previous), identities(current)
    for accession, identity in before.items():
        if after.get(accession) != identity or identity[-1] in changed_paths:
            raise ValueError(f"previously eligible filing changed or disappeared: {accession}")
    return [item for item in current if item[0]["accession"] not in before]


def changed_normalized_paths(previous_ref, ref):
    diff = subprocess.check_output(
        ["git", "diff", "--no-renames", "--name-only", "-z", previous_ref, ref, "--", ROOT + "normalized/"],
        text=True,
    )
    return set(diff.split("\0"))


def verify_carried_evidence(previous, current, accessions, changed_paths):
    def source_keys(candidates):
        fields = ("form", "cik", "filing_date", "source", "sha256", "release_asset_sha256")
        return {
            source["accession"]: (path, *(source[key] for key in fields))
            for source, path in candidates if source["accession"] in accessions
        }

    before, after = source_keys(previous), source_keys(current)
    for accession in sorted(accessions):
        if accession not in before or before[accession] != after.get(accession) or before[accession][0] in changed_paths:
            raise ValueError(f"carried exception source changed or disappeared: {accession}")


def stratified_sample(candidates, limit, offset=0):
    """Select repeatable disjoint windows within each available form."""
    seen = Counter()
    sample = []
    for candidate in sorted(candidates, key=lambda item: hashlib.sha256(item[0]["accession"].encode()).digest()):
        form = candidate[0]["form"]
        if offset <= seen[form] < offset + limit:
            sample.append(candidate)
        seen[form] += 1
    return sample


def write_report(path, report):
    with NamedTemporaryFile("w", dir=path.parent, delete=False) as output:
        temporary = Path(output.name)
        json.dump(report, output, indent=2, sort_keys=True)
        output.write("\n")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--ref", required=True)
    parser.add_argument("--since-ref", help="audit only filings newly eligible since this source checkpoint")
    parser.add_argument("--quarter", required=True, metavar="YYYYQn")
    parser.add_argument("--sample-per-form", type=int)
    parser.add_argument("--sample-offset-per-form", type=int, default=0,
                        help="skip this many accessions per form in the deterministic sample order")
    parser.add_argument("--issuer-observations", type=Path)
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--verify-cusip", type=str.upper, action="append", default=[],
                        help="check all stored source lines for a CUSIP in the audited filing scope")
    parser.add_argument("--filing-date-audit", type=Path)
    parser.add_argument("--filing-date-audit-sha256")
    parser.add_argument("--identity-quarantine-audit", type=Path)
    parser.add_argument("--identity-quarantine-sha256")
    parser.add_argument("--evidence-ref", help="older source revision that proved still-unchanged filing exceptions")
    parser.add_argument("--max-new", type=int, metavar="N",
                        help="load at most N accessions not already in this candidate")
    args = parser.parse_args()
    if not re.fullmatch(r"[1-9][0-9]{3}Q[1-4]", args.quarter):
        parser.error("--quarter must be YYYYQ1 through YYYYQ4")
    if args.sample_per_form is not None and args.sample_per_form <= 0:
        parser.error("--sample-per-form must be positive")
    if args.sample_offset_per_form < 0 or (args.sample_offset_per_form and args.sample_per_form is None):
        parser.error("--sample-offset-per-form requires --sample-per-form and a nonnegative offset")
    if args.max_new is not None and (args.max_new < 1 or args.verify_only or args.sample_per_form):
        parser.error("--max-new requires a positive limit and cannot be combined with sample or verify-only")
    if args.verify_only and (not args.database.is_file() or args.issuer_observations):
        parser.error("--verify-only requires an existing database without issuer import")
    if args.verify_cusip and (
        not args.verify_only or any(not cusip_valid(cusip) or cusip == "000000000" for cusip in args.verify_cusip)
    ):
        parser.error("--verify-cusip requires --verify-only and valid CUSIPs")
    if bool(args.filing_date_audit) != bool(args.filing_date_audit_sha256):
        parser.error("provide both the filing-date audit and its SHA-256")
    if bool(args.identity_quarantine_audit) != bool(args.identity_quarantine_sha256):
        parser.error("provide both the identity audit and its SHA-256")
    if args.identity_quarantine_audit and (not args.verify_only or args.sample_per_form is not None):
        parser.error("identity quarantine requires a complete read-only candidate audit")
    if args.since_ref and (args.filing_date_audit or args.identity_quarantine_audit):
        parser.error("--since-ref audits new eligibility separately from full-checkpoint exceptions")
    if args.evidence_ref and (
        not args.verify_only or args.sample_per_form or not (args.filing_date_audit or args.identity_quarantine_audit)
    ):
        parser.error("--evidence-ref requires a complete read-only audit with pinned exception evidence")
    ref = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", args.ref + "^{commit}"], text=True
    ).strip()
    since = None
    if args.since_ref:
        since = subprocess.check_output(
            ["git", "rev-parse", "--verify", "--end-of-options", args.since_ref + "^{commit}"], text=True
        ).strip()
        if subprocess.run(["git", "merge-base", "--is-ancestor", since, ref], check=False).returncode:
            parser.error("--since-ref must be an ancestor of --ref")
    evidence_ref = ref
    if args.evidence_ref:
        evidence_ref = subprocess.check_output(
            ["git", "rev-parse", "--verify", "--end-of-options", args.evidence_ref + "^{commit}"], text=True
        ).strip()
        if subprocess.run(["git", "merge-base", "--is-ancestor", evidence_ref, ref], check=False).returncode:
            parser.error("--evidence-ref must be an ancestor of --ref")
    year, quarter = int(args.quarter[:4]), int(args.quarter[-1])
    start = f"{year}-{3 * quarter - 2:02}-01"
    end = f"{year}-{3 * quarter + 1:02}-01" if quarter < 4 else f"{year + 1}-01-01"
    dates = None
    if args.filing_date_audit:
        dates = audited_date_evidence(args.filing_date_audit.read_bytes(),
                                      args.filing_date_audit_sha256, evidence_ref, args.quarter)
    start_time = perf_counter()
    verified_database_sha256 = None
    quarantine = {}
    with subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as process:
        catalogue = json.loads(read_batch(process, ref, ROOT + f"catalogue/{args.quarter}.json.gz"))
        archive = json.loads(read_batch(process, ref, ROOT + "archive_state.json.gz"))
        counts, candidates = inventory(catalogue, archive, start, end, dates=dates,
                                       source_commit=evidence_ref, audit_digest=args.filing_date_audit_sha256)
        del catalogue, archive
        previous_counts = None
        if since:
            previous_catalogue = json.loads(read_batch(process, since, ROOT + f"catalogue/{args.quarter}.json.gz"))
            previous_archive = json.loads(read_batch(process, since, ROOT + "archive_state.json.gz"))
            previous_counts, previous = inventory(previous_catalogue, previous_archive, start, end)
            del previous_catalogue, previous_archive
            candidates = added_candidates(previous, candidates, changed_normalized_paths(since, ref))
        excluded = set()
        if args.identity_quarantine_audit:
            excluded = identity_quarantine(args.identity_quarantine_audit.read_bytes(),
                                           args.identity_quarantine_sha256, evidence_ref, args.quarter)
        if evidence_ref != ref:
            original_catalogue = json.loads(read_batch(process, evidence_ref, ROOT + f"catalogue/{args.quarter}.json.gz"))
            original_archive = json.loads(read_batch(process, evidence_ref, ROOT + "archive_state.json.gz"))
            _, original = inventory(original_catalogue, original_archive, start, end, dates=dates,
                                    source_commit=evidence_ref, audit_digest=args.filing_date_audit_sha256)
            del original_catalogue, original_archive
            verify_carried_evidence(original, candidates, set(dates or ()) | excluded,
                                    changed_normalized_paths(evidence_ref, ref))
        if excluded:
            quarantine = quarantine_totals(process, ref, candidates, excluded)
            counts["identity_quarantined"] = len(quarantine)
            candidates = [item for item in candidates if item[0]["accession"] not in quarantine]
        eligible_by_form = Counter(source["form"] for source, _ in candidates)
        if args.sample_per_form is not None:
            candidates = stratified_sample(candidates, args.sample_per_form, args.sample_offset_per_form)
        prior = 0
        deferred_by_limit = 0
        with open_store(args.database, read_only=args.verify_only) as db:
            for accession in quarantine:
                if db.execute("SELECT 1 FROM filings WHERE accession = ?", [accession]).fetchone():
                    raise ValueError(f"quarantined accession remains in the candidate: {accession}")
            if args.max_new is not None:
                candidates, prior, deferred_by_limit = next_batch(db, candidates, args.max_new)
            if args.issuer_observations:
                load_issuer_observations(db, args.issuer_observations)
            checked, failures, security_counts = audit(
                db, process, ref, candidates, not args.verify_only, {"cusip:" + code for code in args.verify_cusip},
            )
            statuses = db.execute("""
                SELECT f.family, s.status, count(*)
                FROM ownership_revision_status s JOIN filings f USING (accession)
                WHERE f.filing_date >= ? AND f.filing_date < ?
                GROUP BY ALL ORDER BY ALL
            """, [start, end]).fetchall()
            if args.verify_only and not since and args.sample_per_form is None and not failures:
                verified_database_sha256 = candidate_digest(db)
        process.stdin.close()
        if process.wait() != 0:
            raise OSError("git blob reader failed")
    report = {
        "schema_version": 2, "source_commit": ref, "quarter": args.quarter,
        "sample_per_form": args.sample_per_form, "verify_only": args.verify_only,
        "sample_offset_per_form": args.sample_offset_per_form,
        "filing_date_audit_sha256": args.filing_date_audit_sha256,
        "identity_quarantine_audit_sha256": args.identity_quarantine_sha256,
        "identity_quarantine": [
            {"accession": accession, "normalized_sha256": digest, "positions": positions,
             "reported_value_usd": format(value, "f")}
            for accession, (digest, positions, value) in sorted(quarantine.items())
        ],
        "source_coverage": dict(counts), "selected": len(candidates),
        "eligible_by_form": dict(eligible_by_form),
        "selected_by_form": dict(Counter(source["form"] for source, _ in candidates)),
        "previously_loaded_not_rechecked": prior, "deferred_by_batch_limit": deferred_by_limit,
        "results": dict(checked), "failures": failures, "revision_status": statuses,
        "database_bytes": args.database.stat().st_size,
        "database_sha256": verified_database_sha256,
        "elapsed_seconds": round(perf_counter() - start_time, 3),
    }
    if since:
        report.update(previous_source_commit=since, previous_source_coverage=dict(previous_counts),
                      audit_scope="newly_eligible")
    if evidence_ref != ref:
        report["evidence_source_commit"] = evidence_ref
    if args.verify_cusip:
        report["verified_security_position_rows"] = {
            family: {cusip: counts[cusip] for cusip in sorted(set(args.verify_cusip))}
            for family, counts in security_counts.items()
        }
    write_report(args.report, report)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
