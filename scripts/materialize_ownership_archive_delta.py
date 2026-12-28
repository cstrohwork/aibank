#!/usr/bin/env python3
"""Load source-verified archival filings into a private, immutable ownership snapshot."""

import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, localcontext
import gzip
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import tarfile
from tempfile import TemporaryDirectory
from time import perf_counter
from xml.etree import ElementTree

from build_identity_master import cusip_valid
from ownership_store import export_snapshot, filing_totals, load_filing, load_issuer_observations, open_store, revision_query
from reconcile_ownership_archive_dates import reconcile
from restore_ownership_snapshot import restore_snapshot
from sec_history import documents, field, normalize
from verify_ownership_snapshot import open_snapshot_reader


POSITION_FIELDS = {
    "firm": ("value", "value_usd", "sshPrnamt", "shares", "sshPrnamtType", "share_type"),
    "fund": ("valUSD", "reported_value_usd", "balance", "balance", "units", "balance_units"),
}
UTC_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


class PositionIdentityError(ValueError):
    """A raw position identity cannot be matched unambiguously to its normalized row."""


class ReportedIdentifierConflict(PositionIdentityError):
    """Two checksum-valid native identifiers contradict each other."""

    def __init__(self, ordinal, cusip, isin):
        super().__init__(f"reported CUSIP and ISIN contradict at ordinal {ordinal}")
        self.evidence = {"source_row": ordinal, "reported_cusip": cusip, "reported_isin": isin}


class FirmCoverHold(ValueError):
    """The filing cover does not establish the scope and totals of its source table."""

    def __init__(self, evidence):
        super().__init__("13F cover reconciliation failed: " + ", ".join(evidence["hold_reasons"]))
        self.evidence = evidence


def valid_isin(value):
    if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]", value):
        return False
    digits = "".join(str(ord(char) - 55) if char.isalpha() else char for char in value)
    products = (int(char) * (1 + index % 2) for index, char in enumerate(reversed(digits)))
    return sum(product // 10 + product % 10 for product in products) % 10 == 0


def position_values(node, *names):
    return {(child.text or "").strip() for child in node
            if child.tag.rsplit("}", 1)[-1].lower() in names} - {""}


def native_isin(position):
    nodes = [child for child in position if child.tag.rsplit("}", 1)[-1].lower() == "isin"]
    nodes.extend(node for child in position if child.tag.rsplit("}", 1)[-1].lower() == "identifiers"
                 for node in child if node.tag.rsplit("}", 1)[-1].lower() == "isin")
    return {value.strip().upper() for child in nodes
            for value in (child.text or "", child.attrib.get("value", "")) if value.strip()}


def verify_position_identity(position, row, family, ordinal):
    def match(values, key, transform=None):
        normalized = row.get(key) or ""
        if not values:
            values = {""}
        if len(values) == 1 and transform:
            values = {transform(next(iter(values)))}
        if values != {normalized}:
            raise PositionIdentityError(f"source position identity differs: {key} at ordinal {ordinal}")

    # The fund normalizer may leave an invalid source CUSIP blank. This preserves
    # the existing normalization contract without projecting an ISIN into a CUSIP.
    def fund_cusip(value):
        value = value.upper()
        return value if re.fullmatch(r"[A-Z0-9]{9}", value) else ""

    cusips = position_values(position, "cusip")
    match(cusips, "cusip", str.upper if family == "firm" else fund_cusip)
    if family == "firm":
        match(position_values(position, "nameofissuer"), "issuer")
        match(position_values(position, "titleofclass"), "class")
        match(position_values(position, "putcall"), "put_call")
        return False
    match(position_values(position, "name", "issuername") or position_values(position, "title"), "issuer")
    match(position_values(position, "assetcat"), "asset_category")
    identifiers = native_isin(position)
    current = str(row.get("isin") or "").strip().upper()
    if len(identifiers) > 1 or (current and current not in identifiers):
        raise PositionIdentityError(f"source position identity differs: isin at ordinal {ordinal}")
    if identifiers:
        isin, = identifiers
        cusip = next(iter(cusips), "").upper()
        # Only US and Canadian ISINs embed the reported CUSIP. Keep both source
        # literals on conflict and stop before the holdings store assigns an ID.
        if (isin[:2] in {"US", "CA"} and cusip != "000000000" and cusip_valid(cusip)
                and valid_isin(isin) and isin[2:11] != cusip):
            raise ReportedIdentifierConflict(ordinal, cusip, isin)
        row["isin"] = isin
    return bool(identifiers) and not current


def reported_fund_denomination(position, row, ordinal):
    # SEC reports either direct text or a conditional currency/rate pair.
    # Descendant fields describe other instruments and cannot fill this position.
    declarations = [node for node in position
                    if node.tag.rsplit("}", 1)[-1].lower() in {"curcd", "currencyconditional"}]
    error = f"source position denomination differs: currency_code at ordinal {ordinal}"
    if len(declarations) > 1:
        raise PositionIdentityError(error)

    currency = None
    evidence = None
    literal = None
    if declarations:
        source, = declarations
        if source.tag.rsplit("}", 1)[-1].lower() == "currencyconditional":
            literal = (source.get("curCd") or "").strip()
            rate = (source.get("exchangeRt") or "").strip()
            if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", rate) or Decimal(rate) <= 0:
                raise PositionIdentityError(error)
            evidence = {"source_row": ordinal, "basis": "currencyConditional",
                        "reported_currency": literal, "reported_exchange_rate": rate}
        else:
            literal = (source.text or "").strip()
            if literal == "N/A":
                evidence = {"source_row": ordinal, "basis": "curCd_not_applicable",
                            "reported_currency": literal, "reported_exchange_rate": None}
        if re.fullmatch(r"[A-Z]{3}", literal):
            currency = literal
        elif evidence is None or evidence["basis"] != "curCd_not_applicable":
            raise PositionIdentityError(error)

    cached = row.get("currency_code") or None
    if cached is not None and cached != literal:
        raise PositionIdentityError(error)
    # Preserve the USD value from valUSD. The reported rate stays in provenance.
    if declarations or "currency_code" in row:
        row["currency_code"] = currency
    return evidence


def source_amount_field(position, name, family, ordinal):
    if family == "firm":
        return field(position, name)
    values = position_values(position, name.lower())
    if len(values) > 1:
        raise PositionIdentityError(f"ambiguous source position field: {name} at ordinal {ordinal}")
    return next(iter(values), "")


def raw_positions(raw, form, family):
    if family == "firm":
        return [position for kind, xml in documents(raw) if kind in ("INFORMATION TABLE", "INFORMATION TABLE/A")
                for position in ElementTree.fromstring(xml) if position.tag.rsplit("}", 1)[-1] == "infoTable"]
    xml, = [xml for kind, xml in documents(raw) if kind == form]
    return [position for position in ElementTree.fromstring(xml).iter()
            if position.tag.rsplit("}", 1)[-1].lower() in ("invstorsec", "investmentorsecurity")]


def exact_positions(raw, doc, family, *, denomination_evidence=None, manager_references=None):
    mismatch = "source position differs from canonical normalization"
    positions = raw_positions(raw, doc["form"], family)
    if len(positions) != len(doc["holdings"]):
        raise ValueError(f"{mismatch}: row count")
    raw_usd, normalized_usd, raw_quantity, quantity, raw_unit, unit = POSITION_FIELDS[family]
    adjusted = []
    recovered = []
    total = Decimal(0)
    for ordinal, (position, row) in enumerate(zip(positions, doc["holdings"], strict=True), 1):
        if verify_position_identity(position, row, family, ordinal):
            recovered.append(ordinal)
        if family == "firm" and manager_references is not None:
            references = [node.text or "" for node in position.iter()
                          if node.tag.rsplit("}", 1)[-1].lower() == "othermanager"]
            if references:
                manager_references.append({"source_row": ordinal, "raw_manager_literals": references})
        if family == "fund":
            evidence = reported_fund_denomination(position, row, ordinal)
            if evidence is not None and denomination_evidence is not None:
                denomination_evidence.append(evidence)
        source_quantity = source_amount_field(position, raw_quantity, family, ordinal)
        normalized_quantity = row.get(quantity)
        if source_quantity not in ("", "N/A") or normalized_quantity not in (None, "", "N/A"):
            if Decimal(source_quantity) != Decimal(str(normalized_quantity)):
                raise ValueError(f"{mismatch}: quantity at ordinal {ordinal}")
        units = source_amount_field(position, raw_unit, family, ordinal)
        if units != (row.get(unit) or ""):
            raise ValueError(f"{mismatch}: units at ordinal {ordinal}")
        source_value = source_amount_field(position, raw_usd, family, ordinal)
        if not source_value:
            raise PositionIdentityError(f"missing source position field: {raw_usd} at ordinal {ordinal}")
        original = Decimal(source_value)
        current = Decimal(str(row[normalized_usd]))
        if not original.is_finite() or not current.is_finite():
            raise ValueError(f"{mismatch}: non-finite value at ordinal {ordinal}")
        if original != current:
            if family != "fund" or float(original) != float(current):
                raise ValueError(f"{mismatch}: reported USD at ordinal {ordinal}")
            adjusted.append(ordinal)
        row[normalized_usd] = str(original)
        total += original
    return len(positions), total, adjusted, recovered


def verify_firm_cover(raw, form, source_rows, source_usd, *, manager_references=()):
    covers = [ElementTree.fromstring(xml) for kind, xml in documents(raw) if kind == form]

    def cover_literal(path):
        nodes = covers[0].findall(path) if len(covers) == 1 else []
        return (nodes[0].text or "").strip() if len(nodes) == 1 else None

    report = cover_literal("./{*}formData/{*}coverPage/{*}reportType")
    managers = cover_literal("./{*}formData/{*}summaryPage/{*}otherIncludedManagersCount")
    declared_rows = cover_literal("./{*}formData/{*}summaryPage/{*}tableEntryTotal")
    declared_usd = cover_literal("./{*}formData/{*}summaryPage/{*}tableValueTotal")
    reasons = []
    manager_declarations = covers[0].findall(".//{*}otherManager2") if len(covers) == 1 else []
    if report != "13F HOLDINGS REPORT" or not re.fullmatch(r"0+", managers or "") or manager_declarations:
        reasons.append("scope_not_standalone_full_report")
    if manager_references:
        # The archive admits a complete filing for revision resolution. Removing
        # only these ordinals would make an incomplete restatement look complete.
        reasons.append("source_position_manager_reference_requires_review")
    if not re.fullmatch(r"[0-9]+", declared_rows or "") or Decimal(declared_rows) != source_rows:
        reasons.append("cover_count_mismatch")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", declared_usd or "") or Decimal(declared_usd) != source_usd:
        reasons.append("cover_value_mismatch")
    proof = {"report_type": report, "other_included_managers_count": managers,
             "cover_entry_total": declared_rows, "cover_value_total_usd": declared_usd,
             "source_table_rows": source_rows, "source_table_value_usd": str(source_usd),
             "source_manager_declaration_count": len(manager_declarations),
             "source_manager_reference_positions": list(manager_references), "hold_reasons": reasons}
    if reasons:
        raise FirmCoverHold(proof)
    return proof


def reported_nport_predecessor(raw, accession):
    """Read the amendment's explicitly named predecessor from the primary header."""
    primary = [xml for kind, xml in documents(raw) if kind == "NPORT-P/A"]
    if len(primary) != 1:
        raise PositionIdentityError("ambiguous N-PORT predecessor primary document")
    try:
        root = ElementTree.fromstring(primary[0])
    except ElementTree.ParseError as error:
        raise PositionIdentityError("invalid N-PORT predecessor primary XML") from error
    root_name = "edgarSubmission"
    if root.tag.rsplit("}", 1)[-1] != root_name:
        raise PositionIdentityError("invalid N-PORT predecessor primary root")
    namespace = root.tag[:-len(root_name)]
    headers = root.findall("./{*}headerData")
    if len(headers) != 1 or headers[0].tag != namespace + "headerData":
        raise PositionIdentityError("ambiguous N-PORT predecessor primary header")
    nodes = headers[0].findall("./{*}accessionNumber")
    if not nodes:
        return None
    if len(nodes) != 1:
        raise PositionIdentityError("ambiguous N-PORT predecessor accession in the primary header")
    node = nodes[0]
    if node.tag != namespace + "accessionNumber" or len(node):
        raise PositionIdentityError("invalid N-PORT predecessor accession structure")
    literal = (node.text or "").strip()
    if not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", literal) or literal == accession:
        raise PositionIdentityError("invalid N-PORT predecessor accession in the primary header")
    return literal


def source_document(archive, record, evidence, normalizer_root, floor, *, denomination_evidence=None,
                    firm_cover_evidence=None, lineage_evidence=None):
    member = archive.getmember(record["raw_file"])
    with archive.extractfile(member) as compressed, gzip.GzipFile(fileobj=compressed) as submission:
        raw = submission.read(record["raw_bytes"] + 1)
    if len(raw) != record["raw_bytes"] or sha256(raw).hexdigest() != evidence["source_sha256"]:
        raise ValueError("SEC original changed after date reconciliation")
    if record["form"] == "NPORT-P/A":
        predecessor = reported_nport_predecessor(raw, record["accession"])
        if lineage_evidence is not None:
            lineage_evidence["reported_predecessor_accession"] = predecessor
    catalog = {key: record[key] for key in ("accession", "form", "filing_date", "source", "cik", "name")}
    path, = normalize(catalog, raw, normalizer_root, floor)
    rebuilt = gzip.decompress((normalizer_root / path).read_bytes())
    doc = json.loads(rebuilt, parse_float=Decimal)
    if doc["report_date"] != evidence["portfolio_date"] or evidence["public_filing_date"] is None:
        raise ValueError("verified filing and portfolio dates are required")
    if evidence["family"] == "firm" and doc["report_date"] < "2023-03-31":
        raise ValueError("the current 13F normalizer requires the SEC dollar reporting period")
    manager_references = []
    count, value, adjusted, recovered = exact_positions(raw, doc, evidence["family"],
                                                         denomination_evidence=denomination_evidence,
                                                         manager_references=manager_references)
    if evidence["family"] == "firm":
        cover = verify_firm_cover(raw, doc["form"], count, value, manager_references=manager_references)
        if firm_cover_evidence is not None:
            firm_cover_evidence.update(cover)
    doc["filing_date"] = evidence["public_filing_date"]
    doc["accepted_at"] = evidence["accepted_at"]
    prepared = (json.dumps(doc, default=str, sort_keys=True, separators=(",", ":")) + "\n").encode()
    return doc, (sha256(prepared).hexdigest(), count, value), adjusted, recovered


def verify_public_cutoff(db, accession, family):
    reporter, period, public = db.execute(
        "SELECT reporter_id,report_date,filing_date FROM filings WHERE accession=?", [accession]
    ).fetchone()
    statement = f"SELECT count(*) FROM ({revision_query(filed_through=True, family=family)}) WHERE accession=?"
    args = [period, period, reporter, reporter, accession]
    before = db.execute(statement, [public - timedelta(days=1), *args]).fetchone()[0]
    after = db.execute(statement, [public, *args]).fetchone()[0]
    if before != 0 or after != 1:
        raise ValueError(f"public cutoff verification failed for {accession}")


def snapshot_acceptance_coverage(db):
    """Count source vintages in the pinned snapshot by SEC acceptance-day evidence."""
    rows = db.execute("""
        WITH dates AS (
            SELECT report_date, family, revision, filing_date, source_position_count,
                   CAST(timezone('America/New_York', accepted_at) AS DATE) AS acceptance_date
            FROM filings
        )
        SELECT report_date, family, revision,
               CASE WHEN acceptance_date IS NULL THEN 'missing'
                    WHEN acceptance_date < filing_date THEN 'before_official_date'
                    WHEN acceptance_date > filing_date THEN 'after_official_date'
                    ELSE 'same_official_date' END AS acceptance,
               count(*), sum(source_position_count)
        FROM dates GROUP BY ALL ORDER BY ALL
    """).fetchall()
    return [{"portfolio_date": period, "family": family, "revision": revision, "acceptance": acceptance,
             "filings": filings, "source_position_rows": positions}
            for period, family, revision, acceptance, filings, positions in rows]


def stage(before, after, shards, start, periods, output, base=None, base_pin=None, *,
          max_filings=None, max_position_rows=None, input_ledger_sha256=None, issuer_observations=None):
    if issuer_observations is not None:
        identity_path, identity_pin = issuer_observations
        identity_bytes = Path(identity_path).read_bytes()
        if not re.fullmatch(r"[0-9a-f]{64}", identity_pin) or sha256(identity_bytes).hexdigest() != identity_pin:
            raise ValueError("issuer observations do not match the reviewed SHA-256")
    for name, limit in (("max_filings", max_filings), ("max_position_rows", max_position_rows)):
        if limit is not None and (type(limit) is not int or limit < 1):
            raise ValueError(f"{name} must be a positive integer")
    started = perf_counter()
    audit = reconcile(before, after, shards, start, periods)
    groups = {}
    holds = {}
    chronology = {}
    identity_holds = {}
    for accession, row in audit["accessions"].items():
        if row["scope"] == "unresolved_portfolio_date":
            holds[accession] = "unresolved_portfolio_date"
        elif row["scope"] == "unresolved_filing_chronology":
            chronology[accession] = row
        elif row["scope"] == "priority_portfolio_date":
            groups.setdefault(row["shard_sha256"], []).append(accession)
    selected_filings = sum(map(len, groups.values()))
    if max_filings is not None and selected_filings > max_filings:
        raise ValueError(f"selected filings exceed batch limit: {selected_filings} > {max_filings}")
    position_rows = 0
    evidence = {}
    inserted = Counter()
    replayed = Counter()
    with TemporaryDirectory(prefix=".ownership-archive-stage-", dir=output.parent) as directory, localcontext() as context:
        context.prec = 70
        root = Path(directory)
        candidate = root / "ownership.duckdb"
        if base is not None:
            restore_snapshot(base, candidate, base_pin)
        with open_store(candidate) as db:
            for pin, accessions in sorted(groups.items()):
                with tarfile.open(shards[pin], "r:") as archive:
                    for accession in sorted(accessions):
                        record = audit["accessions"][accession]
                        family = record["family"]
                        denominations = []
                        cover = {}
                        lineage = {}
                        try:
                            doc, totals, adjusted, recovered = source_document(
                                archive, after[accession], record, root / "normalize", start,
                                denomination_evidence=denominations, firm_cover_evidence=cover,
                                lineage_evidence=lineage)
                        except FirmCoverHold as error:
                            if error.evidence["source_manager_reference_positions"] and db.execute(
                                "SELECT 1 FROM filings WHERE accession=?", [accession]
                            ).fetchone():
                                raise ValueError(f"base snapshot contains a role-held 13F filing: {accession}") from error
                            identity_holds[accession] = {**record, "reason": str(error), "firm_cover": error.evidence}
                            continue
                        except ReportedIdentifierConflict as error:
                            identity_holds[accession] = {**record, "reason": str(error),
                                                         "identifier_conflict": error.evidence}
                            continue
                        except PositionIdentityError as error:
                            identity_holds[accession] = {**record, "reason": str(error)}
                            continue
                        position_rows += totals[1]
                        if max_position_rows is not None and position_rows > max_position_rows:
                            raise ValueError(
                                f"source position rows exceed batch limit at {accession}: "
                                f"{position_rows} > {max_position_rows}"
                            )
                        created = load_filing(db, doc, totals[0], source_totals=totals)
                        if load_filing(db, doc, totals[0], source_totals=totals):
                            raise ValueError(f"replay inserted a duplicate for {accession}")
                        inserted[family] += int(created)
                        replayed[family] += 1
                        verify_public_cutoff(db, accession, family)
                        evidence[accession] = {**record, "canonical_sha256": totals[0], "position_rows": totals[1],
                                               "reported_usd": str(totals[2]), "exact_usd_adjustments": adjusted,
                                               "recovered_reported_isin_ordinals": recovered,
                                               "reported_denomination_evidence": denominations, **lineage}
                        if cover:
                            evidence[accession]["firm_cover"] = cover
            if not evidence:
                raise ValueError("the archive delta contains no selected priority filings")
            if issuer_observations is not None:
                identity_input = root / "issuer-observations.json"
                identity_input.write_bytes(identity_bytes)
                load_issuer_observations(db, identity_input)
            snapshot = root / "verified"
            export_snapshot(db, snapshot)
        manifest_pin = sha256((snapshot / "manifest.json").read_bytes()).hexdigest()
        with open_snapshot_reader(snapshot, manifest_pin) as db:
            dates = {accession: (period, filed, accepted_us)
                     for accession, period, filed, accepted_us in db.execute("""
                SELECT accession, report_date, filing_date, epoch_us(accepted_at)
                FROM filings WHERE accession IN (SELECT unnest(?))
            """, [list(evidence)]).fetchall()}
            for accession, proof in evidence.items():
                expected = proof["canonical_sha256"], proof["position_rows"], Decimal(proof["reported_usd"])
                if filing_totals(db, accession, proof["family"]) != expected:
                    raise ValueError(f"pinned snapshot reconciliation failed for {accession}")
                accepted_us = None
                if proof["accepted_at"]:
                    accepted = datetime.fromisoformat(proof["accepted_at"])
                    accepted_us = (accepted - UTC_EPOCH) // timedelta(microseconds=1)
                expected_dates = (date.fromisoformat(proof["portfolio_date"]),
                                  date.fromisoformat(proof["public_filing_date"]), accepted_us)
                if dates.get(accession) != expected_dates:
                    raise ValueError(f"pinned snapshot date reconciliation failed for {accession}")
            counts = db.execute("SELECT report_date, family, count(*), sum(source_position_count) FROM filings GROUP BY ALL ORDER BY ALL").fetchall()
            acceptance = snapshot_acceptance_coverage(db)
        if output.exists() or output.is_symlink():
            raise FileExistsError(output)
        provenance = {
            "schema_version": 1, "snapshot_manifest_sha256": manifest_pin,
            "base_manifest_sha256": base_pin, "input_ledger_sha256": input_ledger_sha256,
            "archive_date_summary": audit["summary"], "archive_relocations": audit["verified_archive_relocations"],
            "filing_evidence": evidence, "unresolved_portfolio_dates": holds,
            "unresolved_filing_chronology": chronology, "unresolved_position_identity": identity_holds,
        }
        if issuer_observations is not None:
            provenance["issuer_observations_sha256"] = identity_pin
        provenance_bytes = (json.dumps(provenance, sort_keys=True, indent=2) + "\n").encode()
        (snapshot / "archive-source-evidence.json").write_bytes(provenance_bytes)
        snapshot.rename(output)
    receipt = {"portfolio_floor": start, "priority_dates": sorted(periods), "base_manifest_sha256": base_pin,
            "new_archive_rows": audit["new_archived"], "archive_position_forms": audit["new_position_forms"],
            "archive_date_summary": audit["summary"], "snapshot_manifest_sha256": manifest_pin,
            "inserted_by_family": dict(inserted), "unchanged_on_replay": dict(replayed),
            "unresolved_portfolio_dates": holds, "unresolved_filing_chronology": chronology,
            "unresolved_position_identity": identity_holds, "snapshot_counts": counts,
            "archive_source_evidence_sha256": sha256(provenance_bytes).hexdigest(),
            "snapshot_acceptance_coverage": acceptance,
            "elapsed_seconds": round(perf_counter() - started, 3), "filing_evidence": evidence}
    if issuer_observations is not None:
        receipt["issuer_observations_sha256"] = identity_pin
    if max_filings is not None or max_position_rows is not None:
        receipt["batch_bounds"] = {"max_filings": max_filings, "max_position_rows": max_position_rows,
                                   "selected_filings": selected_filings, "source_position_rows": position_rows}
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("output", type=Path, help="new directory for the verified private Parquet snapshot")
    parser.add_argument("shards", type=Path, nargs="+")
    parser.add_argument("--from-portfolio-date", required=True, type=date.fromisoformat)
    parser.add_argument("--portfolio-date", required=True, action="append", type=date.fromisoformat)
    parser.add_argument("--base-snapshot", type=Path)
    parser.add_argument("--base-manifest-sha256")
    parser.add_argument("--max-filings", type=int, help="maximum priority accessions allowed in this batch")
    parser.add_argument("--max-position-rows", type=int, help="maximum source positions allowed in this batch")
    parser.add_argument("--issuer-observations", nargs=2, metavar=("FILE", "SHA256"),
                        help="reviewed identity master observations to include in the archive snapshot")
    args = parser.parse_args()
    if (args.base_snapshot is None) != (args.base_manifest_sha256 is None):
        parser.error("base snapshot and manifest SHA-256 must be supplied together")
    if any(period < args.from_portfolio_date for period in args.portfolio_date):
        parser.error("priority portfolio dates must fall within the portfolio floor")
    if any(limit is not None and limit < 1 for limit in (args.max_filings, args.max_position_rows)):
        parser.error("batch limits must be positive integers")
    if args.output.exists() or args.output.is_symlink():
        parser.error("the snapshot output directory must not exist")
    shards = {}
    for path in args.shards:
        with path.open("rb") as stream:
            digest = file_digest(stream, "sha256").hexdigest()
        if digest in shards:
            parser.error("specified archive shards must be distinct")
        shards[digest] = path
    buffers = [path.read_bytes() for path in (args.before, args.after)]
    ledger_pins = dict(zip(("before", "after"), (sha256(data).hexdigest() for data in buffers)))
    result = stage(*(json.loads(gzip.decompress(data)) for data in buffers), shards,
                   args.from_portfolio_date.isoformat(), {day.isoformat() for day in args.portfolio_date},
                   args.output, args.base_snapshot, args.base_manifest_sha256,
                   max_filings=args.max_filings, max_position_rows=args.max_position_rows,
                   input_ledger_sha256=ledger_pins, issuer_observations=args.issuer_observations)
    result["input_ledger_sha256"] = ledger_pins
    print(json.dumps(result, default=str, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
