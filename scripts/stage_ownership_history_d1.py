#!/usr/bin/env python3
"""Prepare immutable provenance for an audited historical D1 release without enabling it."""

import argparse
from collections import Counter
from datetime import date, datetime, timedelta
from hashlib import sha256
import json
import re
from zoneinfo import ZoneInfo

from build_reported_ownership_view import ISSUERS, format_value
from materialize_ownership_d1 import publish_stage, select_positions, sql_literal, stage_chunks
from ownership_store import knowledge_date_sql
from query_ownership_position_history import UTC_EPOCH, position_history, source_filing
from verify_ownership_d1_readback import POSITION_COLUMNS, audit_pages, position_key, read_audit, verify_audit_coverage
from verify_ownership_snapshot import open_snapshot_reader


def quoted(value):
    if value is None:
        return "NULL"
    return sql_literal(value.isoformat() if isinstance(value, date) else value)


def evidence_digest(fields):
    canonical = [value.isoformat() if isinstance(value, date) else value for value in fields]
    return sha256(json.dumps(canonical, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


SOURCE_DATE_COLUMNS = (
    "accepted_at", "knowledge_date", "source_revision", "normalized_sha256",
    "initial_public_filing_date", "initial_public_filing_accession", "last_position_update_filing_date",
)
ARCHIVE_HOLD_FIELDS = ("unresolved_portfolio_dates", "unresolved_filing_chronology", "unresolved_position_identity")
IMMUTABLE_ARCHIVE_FIELDS = (
    "family", "form", "portfolio_date", "public_filing_date", "source",
    "source_sha256", "shard_sha256", "canonical_sha256", "reported_predecessor_accession",
)
SEC_TIME_ZONE = ZoneInfo("America/New_York")
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")


def acceptance(value):
    instant = datetime.fromisoformat(value) if value else None
    if instant is not None and instant.utcoffset() is None:
        raise ValueError("timezone-aware archive acceptance is required")
    return instant


def verify_archive_evidence(chain, audit, cutoff, view):
    """Use only externally pinned receipts and require an unbroken snapshot chain."""
    snapshot_pin = audit["manifest_sha256"]
    pins = []
    included = {}
    period = audit["period"]
    for path, pin in chain:
        evidence = read_audit(path, pin)
        if (snapshot_pin is None or evidence.get("schema_version") != 1
                or evidence.get("snapshot_manifest_sha256") != snapshot_pin
                or any(not isinstance(evidence.get(key), dict) for key in ("filing_evidence", *ARCHIVE_HOLD_FIELDS))):
            raise ValueError("archive evidence does not match the snapshot chain")
        pins.append(pin)
        snapshot_pin = evidence["base_manifest_sha256"]
        if evidence["unresolved_portfolio_dates"]:
            raise ValueError("archive hold has no verified portfolio date")
        for category in ARCHIVE_HOLD_FIELDS[1:]:
            for hold in evidence[category].values():
                held_period = hold.get("portfolio_date")
                if not held_period:
                    raise ValueError("archive hold has no verified portfolio date")
                if date.fromisoformat(held_period) != date.fromisoformat(period):
                    continue
                filed = hold.get("public_filing_date")
                accepted = acceptance(hold.get("accepted_at"))
                lower_bounds = ([date.fromisoformat(filed)] if filed else [])
                if accepted is not None:
                    lower_bounds.append(accepted.astimezone(SEC_TIME_ZONE).date())
                if view == "latest_restated" or not lower_bounds or max(lower_bounds) <= cutoff:
                    raise ValueError(f"archive hold blocks historical coverage: {category}")
        for accession, row in evidence["filing_evidence"].items():
            if not isinstance(row, dict):
                raise ValueError("invalid archive filing evidence")
            if accession in included:
                previous = included[accession]
                if (any(previous.get(key) != row.get(key) for key in IMMUTABLE_ARCHIVE_FIELDS)
                        or acceptance(previous.get("accepted_at")) != acceptance(row.get("accepted_at"))):
                    raise ValueError(f"conflicting immutable archive evidence for {accession}")
            else:
                included[accession] = row
    if not pins or snapshot_pin is not None:
        raise ValueError("complete pinned archive evidence is required")

    for row in audit["rows"]:
        lane, _, _, _, _, _, _, accession, _, filed, source = row
        filing = included.get(accession)
        if (not filing or filing.get("canonical_sha256") != audit["filings"][accession]
                or (filing.get("family"), filing.get("portfolio_date"), filing.get("public_filing_date"),
                    filing.get("source")) != (lane, period, filed, source)
                or any(not SHA256_PATTERN.fullmatch(filing.get(key) or "") for key in ("source_sha256", "shard_sha256"))):
            raise ValueError("historical filing lacks matching original archive evidence")
        accepted = acceptance(filing.get("accepted_at"))
        if accepted is None or (accepted - UTC_EPOCH) // timedelta(microseconds=1) != audit["accepted_at_epoch_us"][accession]:
            raise ValueError("historical filing acceptance differs from original archive evidence")
    return pins, included


def matches_archive_filing(raw, filing, lane, period):
    return ((raw.get("family"), raw.get("portfolio_date"), raw.get("source"), raw.get("canonical_sha256"))
            == (lane, str(period), filing["source_url"], filing["normalized_sha256"])
            and raw.get("public_filing_date") == str(filing["public_filing_date"])
            and acceptance(raw.get("accepted_at")) == filing["accepted_at"]
            and all(SHA256_PATTERN.fullmatch(raw.get(key) or "") for key in ("source_sha256", "shard_sha256")))


def verify_fund_predecessors(db, audit, cutoff, archive_filings):
    """Validate reported links in the replay before deriving or staging position dates."""
    reporters = sorted({row[2] for row in audit["rows"] if row[0] == "fund"})
    if not reporters:
        return
    period = date.fromisoformat(audit["period"])
    filings = {row[0]: (source_filing(row[:6]), *row[6:]) for row in db.execute(f"""
        SELECT accession, filing_date, epoch_us(accepted_at), revision, source_url, normalized_sha256,
               form, reporter_id, registrant_id
        FROM filings f
        WHERE family='fund' AND report_date=? AND reporter_id IN (SELECT unnest(?))
              AND {knowledge_date_sql('f.')} <= ?
    """, [period, reporters, cutoff]).fetchall()}
    for accession, (filing, form, reporter, registrant) in filings.items():
        raw = archive_filings.get(accession, {})
        link = raw.get("reported_predecessor_accession")
        if link is None:
            continue
        predecessor = filings.get(link) if isinstance(link, str) else None
        if predecessor is None:
            raise ValueError("reported N-PORT predecessor is missing from the retained portfolio at the cutoff")
        prior, prior_form, prior_reporter, prior_registrant = predecessor
        prior_raw = archive_filings.get(link, {})
        if (form != "NPORT-P/A" or prior_form not in {"NPORT-P", "NPORT-P/A"}
                or (reporter, registrant) != (prior_reporter, prior_registrant)
                or prior["accepted_at"] >= filing["accepted_at"]
                or prior["public_filing_date"] > filing["public_filing_date"]
                or raw.get("form") != form or prior_raw.get("form") != prior_form
                or not matches_archive_filing(raw, filing, "fund", period)
                or not matches_archive_filing(prior_raw, prior, "fund", period)):
            raise ValueError("reported N-PORT predecessor disagrees with retained identity, chronology or source evidence")


def reviewed_position_dates(history, lane, period, approved, archive_filings):
    for filing in history["filings"]:
        raw = archive_filings.get(filing["accession"], {})
        if not matches_archive_filing(raw, filing, lane, period):
            return None, None, None
    if any((lane, row["accession"], row["source_row"]) not in approved
           for event in history["history"] for row in event["positions"]):
        return None, None, None
    event = history["latest"]
    return (event["initial_public_filing_date"], event["initial_public_filing_accession"],
            event["last_position_update_filing_date"])


def history_rows(db, audit, cutoff, approved, archive_filings):
    period = date.fromisoformat(audit["period"])
    filings = {accession: (accepted, revision, digest, filed, source, knowledge)
               for accession, accepted, revision, digest, filed, source, knowledge in db.execute(f"""
        SELECT f.accession, epoch_us(f.accepted_at), revision, normalized_sha256, filing_date, source_url,
               {knowledge_date_sql('f.')}
        FROM filings f
        WHERE report_date=? AND f.accession IN (SELECT unnest(?))
    """, [period, list(audit["accepted_at_epoch_us"])]).fetchall()}
    instants = {accession: filing[0] for accession, filing in filings.items()}
    if instants != audit["accepted_at_epoch_us"]:
        raise ValueError("staged acceptance instants differ from pinned source")
    histories = {}
    for position in audit["rows"]:
        lane, security, reporter, _, _, shares, value, accession, ordinal, filed_text, url = position
        accepted, revision, digest, filed, source, knowledge = filings[accession]
        if (knowledge is None or knowledge > cutoff or filed.isoformat() != filed_text or url != source
                or digest != audit["filings"][accession]):
            raise ValueError(f"staged publication evidence differs for {accession}")
        key = lane, reporter, security
        if key not in histories:
            history = position_history(db, *key, period, known_through=cutoff)
            event = history["latest"]
            dates = reviewed_position_dates(history, lane, period, approved, archive_filings) if event else None
            histories[key] = event, dates
        event, dates = histories[key]
        if event is None or not any(
                row["accession"] == accession and row["source_row"] == ordinal
                and row["shares"] == shares and row["value_usd"] == value for row in event["positions"]):
            raise ValueError(f"staged position does not match pinned history for {accession}/{ordinal}")
        accepted_at = UTC_EPOCH + timedelta(microseconds=accepted)
        yield position, (accepted_at.isoformat(), knowledge, revision, digest, *dates)


def verify_snapshot_selection(db, audit, cutoff, max_rows):
    """Reconcile the full declared issuer/lane selection at the source pin."""
    period = date.fromisoformat(audit["period"])
    expected = []
    for lane in ("firm", "fund"):
        tickers = [scope.split(":", 1)[1] for scope in audit["coverage"] if scope.startswith(lane + ":")]
        securities = ["cusip:" + ISSUERS[ticker][1] for ticker in tickers]
        if not securities:
            continue
        positions, _ = select_positions(db, lane, period, securities, max_rows - len(expected),
                                       known_through=cutoff, hold_additive_identity_changes=True)
        for security, reporter, name, reported, shares, value, accession, ordinal, filed, source, _ in positions:
            expected.append([lane, security, reporter, name, reported.isoformat(), format_value(shares),
                             format_value(value), accession, ordinal, filed.isoformat(), source])
    if audit["rows"] != expected:
        raise ValueError("historical audit differs from the complete pinned position selection")


def verify_source_disposition(receipt, audit, audit_pin, archive_pins, view):
    """Require explicit canonical approval of every selected source ordinal."""
    path, pin = receipt
    reviewed = read_audit(path, pin)
    if (not isinstance(reviewed, dict)
            or reviewed.get("schema_version") != 1
            or reviewed.get("audit_sha256") != audit_pin
            or reviewed.get("archive_evidence_pins") != archive_pins
            or reviewed.get("view") != view
            or not isinstance(reviewed.get("positions"), list)):
        raise ValueError("source disposition does not match the candidate audit, archive chain and view")

    selected = {position_key(row) for row in audit["rows"]}
    lineage = reviewed.get("lineage_positions", [])
    if not isinstance(lineage, list):
        raise ValueError("malformed source disposition lineage")
    decisions = {}
    for index, decision in enumerate([*reviewed["positions"], *lineage]):
        if not isinstance(decision, list) or len(decision) != 4:
            raise ValueError("malformed source disposition row")
        lane, accession, ordinal, status = decision
        if (lane not in ("firm", "fund") or not isinstance(accession, str)
                or type(ordinal) is not int or ordinal < 1 or status not in ("approved", "held")):
            raise ValueError("malformed source disposition row")
        key = lane, accession, ordinal
        is_current = index < len(reviewed["positions"])
        if key in decisions or (key in selected) != is_current:
            raise ValueError("source disposition contains an unexpected or duplicate position")
        if key in selected and status != "approved":
            raise ValueError("held source disposition blocks historical staging")
        decisions[key] = status
    if not selected <= decisions.keys():
        raise ValueError("historical audit includes unreviewed source positions")
    return pin, {key for key, status in decisions.items() if status == "approved"}


def transition_files(release, metadata, archive_digest, audit, view, cutoff, retain_active, checks):
    release_sql = quoted(release)
    ctes, guards = [], []
    for table, columns, rows in checks:
        expected = "expected_" + table
        values = ",\n".join("(" + ",".join(map(quoted, row)) + ")" for row in rows)
        ctes.append(f"{expected} AS (VALUES {values})")
        selected = f"FROM {table} WHERE release_id={release_sql}"
        guards.append(f"(SELECT COUNT(*) {selected})=(SELECT COUNT(*) FROM {expected})")
        guards.append(f"NOT EXISTS (SELECT {','.join(columns)} {selected} EXCEPT SELECT * FROM {expected})")
    selector = (
        f"release_id={release_sql} AND metadata_sha256={quoted(metadata)}"
        f" AND archive_evidence_sha256={quoted(archive_digest)}"
        f" AND view_name={quoted(view)} AND cutoff_date={quoted(cutoff)}"
    )
    guards.extend([
        f"""EXISTS (
          SELECT 1 FROM ownership_releases
          WHERE release_id={release_sql} AND status='staged' AND report_period={quoted(audit['period'])}
            AND audit_sha256={quoted(release.removeprefix('canonical-'))}
            AND source_database_sha256={quoted(audit['manifest_sha256'])}
        )""",
        "EXISTS (SELECT 1 FROM ownership_releases WHERE status='active'"
        f" AND release_id={quoted(retain_active)})",
    ])
    if view == "latest_restated":
        guards.append(f"""NOT EXISTS (
          SELECT 1 FROM ownership_history_scopes candidate
          JOIN ownership_history_scopes other
            USING (lane,scope_type,scope_id)
          JOIN ownership_history_releases h ON h.release_id=other.release_id
          JOIN ownership_releases r ON r.release_id=other.release_id
          WHERE candidate.release_id={release_sql} AND other.release_id<>candidate.release_id
            AND h.enabled=1 AND h.view_name='latest_restated' AND r.status<>'active'
            AND r.report_period={quoted(audit['period'])}
        )""")
    # Each state change is a single guarded statement. A stale or incomplete
    # candidate returns zero rows. No statement writes to the current table.
    enable = ("WITH " + ",\n".join(ctes)
              + f"\nUPDATE ownership_history_releases SET enabled=1 WHERE enabled=0 AND {selector} AND "
              + " AND ".join(guards) + " RETURNING release_id,enabled;\n")
    rollback = ("UPDATE ownership_history_releases SET enabled=0 WHERE enabled=1 AND "
                + selector + " RETURNING release_id,enabled;\n")
    return {"transition-enable.sql": enable.encode(), "transition-rollback.sql": rollback.encode()}


def stage(snapshot, audit_path, audit_pin, output, *, view, max_rows, max_chunk_bytes, archive_evidence,
          source_disposition, retain_active=None):
    if retain_active is not None and not re.fullmatch(r"[A-Za-z0-9-]{1,128}", retain_active):
        raise ValueError("invalid retained active release ID")
    audit = read_audit(audit_path, audit_pin)
    if not 0 < len(audit["rows"]) <= max_rows or max_chunk_bytes < 1:
        raise ValueError("historical sidecar exceeds the declared batch budget")
    audit_pages(audit, 250)
    verify_audit_coverage(audit)
    if "known_through" not in audit or view not in {"knowledge_as_of", "latest_restated"}:
        raise ValueError("history sidecar requires a knowledge-date D1 audit and a supported view")
    cutoff = date.fromisoformat(audit["known_through"])
    archive_pins, archive_filings = verify_archive_evidence(archive_evidence, audit, cutoff, view)
    disposition_pin, approved = verify_source_disposition(source_disposition, audit, audit_pin, archive_pins, view)
    archive_digest = evidence_digest([*archive_pins, disposition_pin])
    release = "canonical-" + audit_pin
    release_sql = quoted(release)
    metadata = evidence_digest((release, audit["period"], view, cutoff, audit["manifest_sha256"], audit_pin,
                                archive_digest))
    pinned = (
        f"release_id={release_sql} AND audit_sha256={quoted(audit_pin)}"
        f" AND source_database_sha256={quoted(audit['manifest_sha256'])} AND status='staged'"
        f" AND report_period={quoted(audit['period'])}"
    )
    staged = f"EXISTS (SELECT 1 FROM ownership_releases WHERE {pinned})"
    scopes = Counter((row[0], "reporter", row[2]) for row in audit["rows"])
    for key, count in audit["coverage"].items():
        lane, ticker = key.split(":")
        scopes[lane, "security", "cusip:" + ISSUERS[ticker][1]] = count

    scope_rows = []
    for keys, count in sorted(scopes.items()):
        scope = (*keys, count)
        scope_rows.append((*scope, evidence_digest((metadata, *scope))))

    def statements(rows):
        values = ",".join(map(quoted, (release, view, cutoff, 0)))
        # A NULL in the required digest aborts invalid or conflicting replay.
        yield ("INSERT INTO ownership_history_releases SELECT " + values
               + f",CASE WHEN {staged} THEN {quoted(metadata)} ELSE NULL END,{quoted(archive_digest)} "
               + "ON CONFLICT(release_id) DO UPDATE SET metadata_sha256=NULL "
               + "WHERE enabled<>0 OR view_name<>excluded.view_name OR cutoff_date<>excluded.cutoff_date "
               + "OR metadata_sha256<>excluded.metadata_sha256 "
               + "OR archive_evidence_sha256<>excluded.archive_evidence_sha256;")
        disabled = (f"EXISTS (SELECT 1 FROM ownership_history_releases WHERE release_id={release_sql}"
                    f" AND view_name={quoted(view)} AND cutoff_date={quoted(cutoff)} AND enabled=0"
                    f" AND metadata_sha256={quoted(metadata)} AND archive_evidence_sha256={quoted(archive_digest)})")
        for lane, kind, identifier, count, row_hash in scope_rows:
            values = (lane, kind, identifier, count)
            column = "security_id" if kind == "security" else "reporter_id"
            observed = (f"(SELECT COUNT(*) FROM ownership_positions WHERE release_id={release_sql}"
                        f" AND report_period={quoted(audit['period'])} AND lane={quoted(lane)}"
                        f" AND {column}={quoted(identifier)})")
            yield ("INSERT INTO ownership_history_scopes SELECT " + ",".join(map(quoted, (release, *values)))
                   + f",CASE WHEN {staged} AND {disabled} AND {observed}={count} THEN {quoted(row_hash)} ELSE NULL END "
                   + "ON CONFLICT(release_id,lane,scope_type,scope_id) DO UPDATE SET scope_evidence_sha256=NULL "
                   + "WHERE position_rows<>excluded.position_rows OR scope_evidence_sha256<>excluded.scope_evidence_sha256;")
        for position, dates, row_hash in rows:
            lane, accession, ordinal = position[0], position[7], position[8]
            values = ",".join(map(quoted, (release, lane, accession, ordinal, *dates)))
            matches = " AND ".join(f"{column} IS {quoted(value)}"
                                   for column, value in zip(POSITION_COLUMNS, position))
            present = (f"EXISTS (SELECT 1 FROM ownership_positions WHERE release_id={release_sql}"
                       f" AND {matches})")
            differs = " OR ".join(f"{column} IS NOT excluded.{column}"
                                  for column in (*SOURCE_DATE_COLUMNS, "position_evidence_sha256"))
            yield ("INSERT INTO ownership_history_source_dates SELECT " + values
                   + f",CASE WHEN {staged} AND {disabled} AND {present} THEN {quoted(row_hash)} ELSE NULL END "
                   + "ON CONFLICT(release_id,lane,accession,source_row) DO UPDATE SET position_evidence_sha256=NULL "
                   + f"WHERE {differs};")

    with open_snapshot_reader(snapshot, audit["manifest_sha256"]) as db:
        if view == "latest_restated" and (
            cutoff.isoformat() != audit["release_date"] or db.execute(f"""
                SELECT EXISTS (SELECT 1 FROM filings f WHERE report_date=?
                      AND ({knowledge_date_sql('f.')} > ? OR accepted_at IS NULL))
            """, [date.fromisoformat(audit["period"]), cutoff]).fetchone()[0]
        ):
            raise ValueError("latest-restated requires the latest complete knowledge day at the snapshot pin")
        verify_snapshot_selection(db, audit, cutoff, max_rows)
        verify_fund_predecessors(db, audit, cutoff, archive_filings)
        rows = [(position, dates, evidence_digest((metadata, *position, *dates)))
                for position, dates in history_rows(db, audit, cutoff, approved, archive_filings)]
        files = {f"history-{i:08d}.sql": chunk
                 for i, chunk in enumerate(stage_chunks(statements(rows), max_chunk_bytes), start=1)}
    if retain_active is not None:
        transitions = transition_files(release, metadata, archive_digest, audit, view, cutoff, retain_active, [
            ("ownership_positions", POSITION_COLUMNS, audit["rows"]),
            ("ownership_history_scopes", ("lane", "scope_type", "scope_id", "position_rows",
                                          "scope_evidence_sha256"), scope_rows),
            ("ownership_history_source_dates", ("lane", "accession", "source_row", *SOURCE_DATE_COLUMNS,
                                                "position_evidence_sha256"),
             [(p[0], p[7], p[8], *dates, row_hash) for p, dates, row_hash in rows]),
        ])
        if any(len(sql) > max_chunk_bytes for sql in transitions.values()):
            raise ValueError("guarded history transition exceeds the declared SQL byte budget")
        files.update(transitions)
    receipt = {"release_id": release, "view": view, "source_cutoff_date": cutoff.isoformat(),
               "source_database_sha256": audit["manifest_sha256"], "audit_sha256": audit_pin,
               "archive_evidence_sha256": archive_digest, "archive_evidence_pins": archive_pins,
               "source_disposition_sha256": disposition_pin,
               "metadata_sha256": metadata,
               "source_rows": len(audit["rows"]), "enabled": False,
               "files": {name: sha256(content).hexdigest() for name, content in files.items()}}
    if retain_active is not None:
        receipt["retained_active_release_id"] = retain_active
    files["history-audit.json"] = (json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode()
    publish_stage(output, files)
    return receipt


def main():
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("audit", type=Path)
    parser.add_argument("audit_sha256")
    parser.add_argument("output", type=Path)
    parser.add_argument("--view", required=True, choices=("knowledge_as_of", "latest_restated"))
    parser.add_argument("--max-rows", required=True, type=int)
    parser.add_argument("--max-chunk-bytes", required=True, type=int)
    parser.add_argument("--archive-evidence", action="append", nargs=2, metavar=("FILE", "SHA256"), required=True,
                        help="pinned source receipt, newest snapshot first, repeat for each parent")
    parser.add_argument("--source-disposition", nargs=2, metavar=("FILE", "SHA256"), required=True,
                        help="independently pinned canonical admission decisions for the candidate audit")
    parser.add_argument("--retain-active", metavar="RELEASE_ID",
                        help="prepare guarded transition SQL for the current active release pin")
    args = parser.parse_args()
    receipt = stage(args.snapshot, args.audit, args.audit_sha256, args.output, view=args.view,
                    max_rows=args.max_rows, max_chunk_bytes=args.max_chunk_bytes,
                    archive_evidence=[(Path(path), pin) for path, pin in args.archive_evidence],
                    source_disposition=(Path(args.source_disposition[0]), args.source_disposition[1]),
                    retain_active=args.retain_active)
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    main()
