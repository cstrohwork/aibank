#!/usr/bin/env python3
"""Generate bounded, retryable D1 staging SQL from a pinned ownership snapshot."""

import argparse
from datetime import date
from errno import EEXIST, ENOTEMPTY
import hashlib
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from build_reported_ownership_view import ISSUERS, SEC_FILE, format_value
from ownership_store import knowledge_date_sql, revision_query
from verify_ownership_d1_readback import verify_audit_coverage
from verify_ownership_snapshot import open_snapshot_reader


# Cloudflare D1 applies this byte limit to each SQL statement in an import.
D1_MAX_SQL_STATEMENT_BYTES = 100_000


# Each scoped archive row receives one outcome. Revision decisions take precedence
# over the read model's financial filters so withheld amendments remain visible.
OUTCOMES = (
    "published", "superseded", "missing_baseline", "ambiguous_revision",
    "ineligible_instrument", "ineligible_quantity_or_value", "unverified_provenance",
    "ambiguous_additive_overlap", "ambiguous_additive_identity_change", "multiple_same_source_instrument_lines",
    "unverified_share_class",
)


def additive_identity_change(db, original, amendment):
    """Find one changed identifier in otherwise matching additive schedules."""
    pair = db.execute("""
        WITH aligned AS (
            SELECT base.security_id AS old_id, extra.security_id AS new_id,
                   base.security_id IS DISTINCT FROM extra.security_id AS identity_changed,
                   base.source_row IS NOT NULL AND extra.source_row IS NOT NULL
                       AND (base.quantity, base.quantity_unit, base.option_side, base.value_usd)
                           IS NOT DISTINCT FROM
                           (extra.quantity, extra.quantity_unit, extra.option_side, extra.value_usd)
                       AND (base.security_id IS DISTINCT FROM extra.security_id
                            OR (base.reported_issuer, base.reported_class)
                               IS NOT DISTINCT FROM (extra.reported_issuer, extra.reported_class))
                       AS evidence_matches
            FROM (SELECT * FROM firm_holdings WHERE accession = ?) base
            FULL OUTER JOIN (SELECT * FROM firm_holdings WHERE accession = ?) extra USING (source_row)
        )
        SELECT min(old_id) FILTER (WHERE identity_changed), min(new_id) FILTER (WHERE identity_changed)
        FROM aligned
        HAVING count(*) > 1 AND bool_and(evidence_matches) AND count_if(identity_changed) = 1
    """, [original, amendment]).fetchone()
    return set(pair) if pair and all(pair) else set()


def scoped_additive_identity_holds(db, revisions, dates, period, securities):
    """Find affected reporter/security scopes in effective additive pairs."""
    pairs = db.execute(f"""
        WITH effective AS (
            SELECT f.accession, f.reporter_id, f.revision, f.source_position_count
            FROM filings f JOIN {revisions} r USING (accession)
            WHERE f.family = 'firm' AND f.report_date = ? AND r.status = 'effective'
        )
        SELECT original.reporter_id, original.accession, amendment.accession
        FROM effective original JOIN effective amendment USING (reporter_id, source_position_count)
        WHERE original.revision IN ('original', 'replace') AND amendment.revision = 'add'
          AND EXISTS (
              SELECT 1 FROM firm_holdings h
              WHERE h.accession IN (original.accession, amendment.accession)
                AND h.security_id IN (SELECT unnest(?))
          )
    """, [*dates, period, securities]).fetchall()
    scoped = set(securities)
    return sorted({
        (reporter, security) for reporter, original, amendment in pairs
        for security in additive_identity_change(db, original, amendment) & scoped
    })


def select_positions(db, lane, period, securities, limit, *, filed_through=None, fund_accessions=None,
                     reporter_id=None, hold_additive_identity_changes=False, known_through=None):
    role, eligible = {
        "firm": ("13f_manager", "h.quantity_unit = 'SH' AND h.option_side IS NULL"),
        "fund": ("fund", "h.asset_category = 'EC' AND h.quantity_unit = 'NS'"),
    }[lane]
    revision_columns = "f.revision, upper(trim(h.reported_class)) AS share_class," if lane == "firm" else ""
    share_class_hold = (
        "WHEN coalesce(upper(trim(h.reported_class)), '') IN ('', 'STOCK') THEN 'unverified_share_class'"
        if lane == "firm" else ""
    )
    # Re-evaluate immutable source vintages under the current rule. Older snapshots
    # contain a derived revision view that may predate a canonical admission fix.
    revisions = f"(SELECT * FROM ({revision_query()}) WHERE report_date=? AND family=?)"
    dates = [period, lane]
    filing_filter = ""
    if filed_through is not None and known_through is not None:
        raise ValueError("choose either filing date or knowledge date")
    cutoff = known_through if known_through is not None else filed_through
    if cutoff is not None:
        knowledge = known_through is not None
        revisions = "(" + revision_query(filed_through=not knowledge, known_through=knowledge, family=lane) + ")"
        dates = [cutoff, period, period, reporter_id, reporter_id]
        cutoff_date = knowledge_date_sql("f.") if knowledge else "f.filing_date"
        filing_filter = f"AND {cutoff_date} <= ?"
    accession_filter = ""
    if fund_accessions is not None:
        if lane != "fund":
            raise ValueError("accession filtering is only supported for fund verification")
        accession_filter = "AND h.accession IN (SELECT unnest(?))"
    reporter_filter = "AND f.reporter_id = ?" if reporter_id is not None else ""
    scope = f"""
        SELECT h.security_id, f.reporter_id, e.reported_name, f.report_date,
               h.quantity, h.value_usd, h.accession, h.source_row,
               f.filing_date, f.source_url, f.normalized_sha256, {revision_columns}
               CASE
                   WHEN r.status IS NULL THEN 'unresolved_revision'
                   WHEN r.status <> 'effective' THEN r.status
                   WHEN NOT coalesce(({eligible}), false) THEN 'ineligible_instrument'
                   {share_class_hold}
                   WHEN NOT coalesce(h.quantity > 0 AND h.value_usd >= 0, false)
                       THEN 'ineligible_quantity_or_value'
                   WHEN NOT coalesce(trim(e.reported_name) <> ''
                       AND regexp_full_match(f.source_url, ?), false) THEN 'unverified_provenance'
                   ELSE 'published'
               END AS outcome
        FROM {lane}_holdings h
        JOIN filings f USING (accession)
        LEFT JOIN {revisions} r USING (accession)
        LEFT JOIN entity_observations e
          ON e.entity_id = f.reporter_id AND e.accession = h.accession AND e.role = ?
        WHERE f.report_date = ? AND h.security_id IN (SELECT unnest(?))
              {filing_filter} {accession_filter} {reporter_filter}
    """
    if lane == "firm":
        # Several otherwise eligible share lines with the same source accession and
        # security need verified reporting scope before they can be served together.
        # An additive filing can also repeat a position from another accession.
        scope = f"""
            SELECT * EXCLUDE (revision, share_class, outcome),
                   CASE WHEN outcome = 'published'
                        AND count(*) FILTER (WHERE outcome IN ('published', 'unverified_share_class')) OVER same_source > 1
                        THEN 'multiple_same_source_instrument_lines'
                        WHEN outcome = 'published'
                        AND count(DISTINCT accession) FILTER (WHERE outcome = 'published') OVER same_position > 1
                        AND bool_or(revision = 'add' AND outcome = 'published') OVER same_position
                        THEN 'ambiguous_additive_overlap' ELSE outcome END AS outcome
            FROM ({scope})
            WINDOW same_source AS (PARTITION BY accession, security_id),
                   same_position AS (PARTITION BY security_id, reporter_id, quantity, value_usd, share_class)
        """
    else:
        # CUSIP alone cannot show whether repeated lines are disjoint lots or
        # overlapping observations. Keep the raw ordinals and withhold the
        # otherwise eligible rows until the source scope is reconciled.
        scope = f"""
            SELECT * EXCLUDE (outcome),
                   CASE WHEN outcome = 'published'
                        AND count(*) OVER (PARTITION BY accession, security_id) > 1
                        THEN 'multiple_same_source_instrument_lines' ELSE outcome END AS outcome
            FROM ({scope})
        """
    args = [SEC_FILE, *dates, role, period, securities]
    if cutoff is not None:
        args.append(cutoff)
    if fund_accessions is not None:
        args.append(fund_accessions)
    if reporter_id is not None:
        args.append(reporter_id)
    if lane == "firm" and hold_additive_identity_changes:
        held = scoped_additive_identity_holds(db, revisions, dates, period, securities)
        if held:
            scope = f"""
                SELECT * EXCLUDE (outcome),
                       CASE WHEN outcome = 'published' AND EXISTS (
                           SELECT 1 FROM (SELECT unnest(?) AS reporter, unnest(?) AS security) held
                           WHERE held.reporter = candidate.reporter_id AND held.security = candidate.security_id
                       ) THEN 'ambiguous_additive_identity_change' ELSE outcome END AS outcome
                FROM ({scope}) candidate
            """
            reporters, ids = zip(*held)
            args = [list(reporters), list(ids), *args]
    counts = db.execute(f"""
        SELECT security_id, outcome, count(*) FROM ({scope})
        GROUP BY security_id, outcome
    """, args).fetchall()
    if any(outcome not in OUTCOMES for _, outcome, _ in counts):
        raise ValueError("unresolved filing revision in the selected scope")
    if sum(count for _, outcome, count in counts if outcome == "published") > limit:
        raise ValueError("D1 row budget exceeded; narrow the ticker scope")
    positions = db.execute(f"""
        SELECT * EXCLUDE (outcome) FROM ({scope})
        WHERE outcome = 'published'
        ORDER BY security_id, accession, source_row
        LIMIT ?
    """, [*args, limit]).fetchall()
    return positions, counts


def sql_literal(value):
    if isinstance(value, int):
        return str(value)
    if "\x00" in value:
        raise ValueError("cannot stage text containing a NUL")
    return "'" + value.replace("'", "''") + "'"


def stage_statements(audit, release, digest):
    quoted = sql_literal(release)
    staged = (
        f"EXISTS (SELECT 1 FROM ownership_releases WHERE release_id={quoted} AND status='staged'"
        f" AND source_database_sha256={sql_literal(audit['manifest_sha256'])}"
        f" AND audit_sha256={sql_literal(digest)})"
    )
    header = [release, audit["manifest_sha256"], digest, audit["period"], audit["release_date"], "staged"]
    yield ("INSERT INTO ownership_releases SELECT "
           + ",".join(map(sql_literal, header))
           + f" WHERE NOT EXISTS (SELECT 1 FROM ownership_releases WHERE release_id={quoted});")
    for row in audit["rows"]:
        lane, security, _, _, _, _, _, accession, source_row, _, _ = row
        key = (
            f"release_id={quoted} AND lane={sql_literal(lane)} AND security_id={sql_literal(security)}"
            f" AND accession={sql_literal(accession)} AND source_row={source_row}"
        )
        yield ("INSERT INTO ownership_positions SELECT "
               + ",".join(map(sql_literal, [release, *row]))
               + f" WHERE {staged} AND NOT EXISTS (SELECT 1 FROM ownership_positions WHERE {key});")


def encode_stage_statement(statement):
    encoded = statement.encode("utf-8")
    if len(encoded) > D1_MAX_SQL_STATEMENT_BYTES:
        raise ValueError(f"staging statement exceeds the D1 SQL limit of {D1_MAX_SQL_STATEMENT_BYTES} bytes")
    return encoded + b"\n"


def stage_chunks(statements, max_bytes):
    chunk = bytearray()
    for statement in statements:
        encoded = encode_stage_statement(statement)
        if len(encoded) > max_bytes:
            raise ValueError("one staging statement exceeds the chunk byte budget")
        if len(chunk) + len(encoded) > max_bytes:
            yield bytes(chunk)
            chunk.clear()
        chunk.extend(encoded)
    if chunk:
        yield bytes(chunk)


def stage_files(audit, digest, max_chunk_bytes):
    statements = stage_statements(audit, "canonical-" + digest, digest)
    if max_chunk_bytes is None:
        return {"stage.sql": b"".join(map(encode_stage_statement, statements))}
    return {
        f"stage-{index:08d}.sql": content
        for index, content in enumerate(stage_chunks(statements, max_chunk_bytes), start=1)
    }


def stage_checksum_text(digest, scripts):
    checksums = [f"{digest}  audit.json\n"]
    checksums.extend(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in scripts.items())
    return "".join(checksums)


def publish_stage(output, files):
    if not (output.exists() or output.is_symlink()):
        # Write privately on the same filesystem, then expose the complete directory.
        with TemporaryDirectory(prefix=".ownership-stage-", dir=output.parent) as tmp:
            pending = Path(tmp)
            for name, content in files.items():
                (pending / name).write_bytes(content)
            try:
                pending.rename(output)
                return
            except OSError as error:
                if error.errno not in (EEXIST, ENOTEMPTY):
                    raise
                # Another run may have published while this one was writing.
    if output.is_symlink() or not output.is_dir() or {path.name for path in output.iterdir()} != files.keys():
        raise ValueError("existing staging directory does not match the generated file set")
    for name, content in files.items():
        path = output / name
        if path.is_symlink() or not path.is_file() or path.read_bytes() != content:
            raise ValueError(f"existing staging file differs from the generated export: {name}")


def materialize(snapshot, manifest_sha256, output, *, period, release_date, tickers, max_rows,
                max_chunk_bytes=None, filed_through=None, known_through=None):
    if not re.fullmatch(r"[0-9a-f]{64}", manifest_sha256):
        raise ValueError("the exact reviewed snapshot manifest digest is required")
    tickers = sorted(set(tickers))
    if not tickers or any(ticker not in ISSUERS for ticker in tickers) or max_rows < 1:
        raise ValueError("verified tickers and a positive row budget are required")
    if max_chunk_bytes is not None and max_chunk_bytes < 1:
        raise ValueError("staging chunk byte budget must be positive")
    if release_date < period:
        raise ValueError("release date cannot precede the reporting period")
    if filed_through is not None and known_through is not None:
        raise ValueError("choose either filing date or knowledge date")
    cutoff = known_through if known_through is not None else filed_through
    if cutoff is not None and not period <= cutoff <= release_date:
        raise ValueError("filing cutoff must fall between the reporting period and release date")
    securities = {ticker: "cusip:" + ISSUERS[ticker][1] for ticker in tickers}
    coverage = {lane + ":" + ticker: 0 for lane in ("firm", "fund") for ticker in tickers}
    reconciliation = {scope: dict.fromkeys(OUTCOMES, 0) for scope in coverage}
    reporters_by_scope = {scope: set() for scope in coverage}
    filings_by_scope = {scope: set() for scope in coverage}
    ticker_by_security = {security: ticker for ticker, security in securities.items()}
    rows, filings = [], {}
    missing_acceptance = dict.fromkeys(coverage, 0)
    with open_snapshot_reader(snapshot, manifest_sha256) as db:
        db.execute("SET threads=2")
        if cutoff is None and db.execute("""
            SELECT EXISTS (SELECT 1 FROM filings WHERE report_date = ? AND filing_date > ?)
        """, [period, release_date]).fetchone()[0]:
            raise ValueError("snapshot has filings after the release date; use a filing cutoff for historical staging")
        for ticker, security in securities.items():
            cik = ISSUERS[ticker][2]
            mapping = db.execute("""
                SELECT DISTINCT issuer_id, resolution_status FROM issuer_observations WHERE security_id=?
            """, [security]).fetchall()
            if mapping != [("cik:" + cik, "observed_mapping_only")]:
                raise ValueError("unresolved issuer identity: " + ticker)
        for lane in ("firm", "fund"):
            positions, counts = select_positions(
                db, lane, period, list(securities.values()), max_rows - len(rows),
                filed_through=filed_through, known_through=known_through, hold_additive_identity_changes=True,
            )
            if known_through is not None:
                for security, count in db.execute(f"""
                    SELECT h.security_id, count(*)
                    FROM {lane}_holdings h JOIN filings f USING (accession)
                    WHERE f.report_date = ? AND f.filing_date <= ? AND f.accepted_at IS NULL
                      AND h.security_id IN (SELECT unnest(?))
                    GROUP BY h.security_id
                """, [period, known_through, list(securities.values())]).fetchall():
                    missing_acceptance[lane + ":" + ticker_by_security[security]] = count
            for security, outcome, count in counts:
                reconciliation[lane + ":" + ticker_by_security[security]][outcome] = count
            for (security, reporter, name, reported, shares, value, accession,
                 source_row, filed, url, source_hash) in positions:
                scope = lane + ":" + ticker_by_security[security]
                coverage[scope] += 1
                reporters_by_scope[scope].add(reporter)
                filings_by_scope[scope].add(accession)
                filings[accession] = source_hash
                rows.append([lane, security, reporter, name, reported.isoformat(),
                             format_value(shares), format_value(value), accession,
                             source_row, filed.isoformat(), url])
        if known_through is not None:
            accepted = dict(db.execute("""
                SELECT accession, epoch_us(accepted_at)
                FROM filings WHERE accession IN (SELECT unnest(?))
            """, [list(filings)]).fetchall())
    if not rows:
        raise ValueError("no eligible source positions")
    coverage_detail = {
        scope: {
            "position_rows": count,
            "distinct_reporters": len(reporters_by_scope[scope]),
            "distinct_filings": len(filings_by_scope[scope]),
        }
        for scope, count in coverage.items()
    }
    for scope, outcomes in reconciliation.items():
        if outcomes["published"] != coverage[scope]:
            raise ValueError("published row count differs from scoped archive reconciliation")
        for optional in ("ambiguous_additive_overlap", "ambiguous_additive_identity_change",
                         "multiple_same_source_instrument_lines", "unverified_share_class"):
            if not outcomes[optional]:
                del outcomes[optional]
        outcomes["normalized_rows"] = sum(outcomes.values())
    audit = {
        "manifest_sha256": manifest_sha256,
        "period": period.isoformat(),
        "release_date": release_date.isoformat(),
        "coverage": coverage,
        "coverage_detail": coverage_detail,
        "scope_reconciliation": reconciliation,
        "filings": filings,
        "rows": rows,
    }
    if filed_through is not None:
        audit["filed_through"] = filed_through.isoformat()
    if known_through is not None:
        audit.update(known_through=known_through.isoformat(), accepted_at_epoch_us=accepted,
                     missing_acceptance_source_rows=missing_acceptance)
        verify_audit_coverage(audit)
    payload = json.dumps(audit, sort_keys=True, separators=(",", ":")).encode()
    digest = hashlib.sha256(payload).hexdigest()
    release = "canonical-" + digest
    scripts = stage_files(audit, digest, max_chunk_bytes)
    files = {"audit.json": payload, **scripts}
    if max_chunk_bytes is not None:
        files["stage.sha256"] = stage_checksum_text(digest, scripts).encode("ascii")
    publish_stage(output, files)
    receipt = {"release_id": release, "audit_sha256": digest, "rows": len(rows),
               "coverage": coverage, "coverage_detail": coverage_detail,
               "scope_reconciliation": reconciliation}
    if known_through is not None:
        receipt.update(known_through=known_through.isoformat(), missing_acceptance_source_rows=missing_acceptance)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("manifest_sha256")
    parser.add_argument("output", type=Path)
    parser.add_argument("--period", type=date.fromisoformat, required=True)
    parser.add_argument("--release-date", type=date.fromisoformat, required=True)
    cutoff = parser.add_mutually_exclusive_group()
    cutoff.add_argument("--filed-through", type=date.fromisoformat,
                        help="reconstruct effective holdings using archived filings dated through this day")
    cutoff.add_argument("--known-through", type=date.fromisoformat,
                        help="require official filing and SEC acceptance by this New York calendar day")
    parser.add_argument("--ticker", choices=ISSUERS, action="append", required=True)
    parser.add_argument("--max-rows", type=int, required=True)
    parser.add_argument("--max-chunk-bytes", type=int,
                        help="emit numbered staging files with a UTF-8 size bound and checksum list")
    args = parser.parse_args()
    try:
        receipt = materialize(
            args.snapshot, args.manifest_sha256, args.output, period=args.period,
            release_date=args.release_date, tickers=args.ticker, max_rows=args.max_rows,
            max_chunk_bytes=args.max_chunk_bytes, filed_through=args.filed_through,
            known_through=args.known_through,
        )
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    main()
