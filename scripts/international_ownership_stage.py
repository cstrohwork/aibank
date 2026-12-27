#!/usr/bin/env python3
"""Stage public international ownership disclosures for the #75 handoff.

This module deliberately stops before the canonical database merge.  It writes
immutable, checksum-addressed source vintages plus normalized JSONL records that
the centralized ownership worker can validate and import.  It does not infer
trade dates, parents, beneficial owners, currencies, identifiers, or portfolio
completeness.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable, Iterator
from xml.etree import ElementTree as ET


SCHEMA_VERSION = "international-ownership-stage-v1"
THRESHOLD_SCHEMA_VERSION = "international-ownership-threshold-stage-v2"
FCA_SOURCE = "fca_nsm_tr1"
EAPF_SOURCE = "environment_agency_pension_fund"
AFM_SOURCE = "afm_substantial_holdings_register"
OGL_V3 = "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/"
EAPF_ATTRIBUTION = "© Environment Agency copyright and/or database right 2022"
AFM_TERMS = "https://www.afm.nl/en/over-de-afm/over-deze-website"
AFM_ATTRIBUTION = "Source: Netherlands Authority for the Financial Markets (AFM)"
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
OFFICE_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


class StageError(RuntimeError):
    pass


def valid_isin(value: str) -> bool:
    """Validate ISO 6166 shape and Luhn check digit; identity is still unreconciled."""
    if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}\d", value):
        return False
    digits = "".join(str(int(char, 36)) for char in value)
    total = 0
    for i, char in enumerate(reversed(digits)):
        digit = int(char) * (2 if i % 2 else 1)
        total += digit // 10 + digit % 10
    return total % 10 == 0


class AmbiguousShareClass(StageError):
    pass


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def stable_id(prefix: str, *parts: object) -> str:
    payload = "\x1f".join("" if part is None else str(part).strip() for part in parts)
    return f"{prefix}:{hashlib.sha256(payload.encode('utf-8')).hexdigest()}"


def iso_date(value: str | None, *, field: str, required: bool = False) -> str | None:
    if value is None or not value.strip():
        if required:
            raise StageError(f"{field} is required")
        return None
    try:
        return date.fromisoformat(value.strip()).isoformat()
    except ValueError as exc:
        raise StageError(f"{field} must be YYYY-MM-DD") from exc


def iso_timestamp(value: str | None, *, field: str) -> str:
    if not value:
        return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise StageError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise StageError(f"{field} must include an offset")
    return parsed.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def parse_human_date(value: str) -> str:
    cleaned = " ".join(value.strip().split())
    for pattern in ("%d %B %Y", "%d/%m/%Y", "%d %b %Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(cleaned, pattern).date().isoformat()
        except ValueError:
            pass
    raise StageError(f"unsupported disclosed date: {value!r}")


def clean_decimal(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip().replace(",", "").replace("£", "").replace("€", "")
    text = text.replace("$", "").replace("%", "")
    if not text or text in {"-", "—", "N/A", "n/a"}:
        return None
    if text.startswith("(") and text.endswith(")"):
        text = "-" + text[1:-1]
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None
    return format(number, "f")


def clean_afm_decimal(value: object) -> str | None:
    """Parse AFM's dot-decimal quantities and comma-decimal percentages."""
    if value is None:
        return None
    text = str(value).strip().replace(" ", "").replace("%", "")
    if not text or text in {"-", "—", "N/A", "n/a"}:
        return None
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        return format(Decimal(text), "f")
    except InvalidOperation:
        return None


def write_jsonl(path: Path, rows: Iterable[dict]) -> tuple[int, str]:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    digest = hashlib.sha256()
    with path.open("wb") as handle:
        for row in rows:
            line = (json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
            handle.write(line)
            digest.update(line)
            count += 1
    return count, digest.hexdigest()


def verify_existing_vintage(
    destination: Path, source_name: str, source_bytes: bytes, source_extension: str,
    source_document: dict, positions: list[dict], entities: list[dict],
    securities: list[dict], quarantines: list[dict],
    expected_manifest_sha256: str | None = None,
    schema_version: str = SCHEMA_VERSION,
) -> None:
    """Fail closed on damaged or semantically conflicting same-byte replays.

    The first actual retrieval time is immutable. A later successful replay may
    differ only in retrieval time; revised metadata or parser output needs a
    separately reviewed derived vintage, never an overwrite or false success.
    For acceptance, provide the manifest digest from a separately retained
    artifact receipt, not from the directory under verification. Without
    that external pin, replay is a consistency check, not authentication.
    """
    try:
        manifest_path = destination / "manifest.json"
        if destination.is_symlink() or manifest_path.is_symlink():
            raise StageError("existing vintage must not use a symlink")
        manifest_bytes = manifest_path.read_bytes()
        if (expected_manifest_sha256 is not None
                and sha256_bytes(manifest_bytes) != expected_manifest_sha256):
            raise StageError("existing vintage differs from independently pinned manifest SHA-256")
        manifest = json.loads(manifest_bytes.decode("utf-8"))
        if (
            manifest.get("schema_version") != schema_version
            or manifest.get("source") != source_name
            or manifest.get("source_sha256") != sha256_bytes(source_bytes)
            or manifest.get("handoff_owner") != "issue-75-centralized-ownership"
            or manifest.get("canonical_merge_performed") is not False
        ):
            raise StageError("existing vintage manifest identity mismatch")

        original_retrieval = manifest.get("retrieved_at")
        if not original_retrieval or iso_timestamp(original_retrieval, field="retrieved_at") != original_retrieval:
            raise StageError("existing vintage retrieval timestamp invalid")
        replay_document = dict(source_document)
        if "retrieved_at" in replay_document:
            replay_document["retrieved_at"] = original_retrieval
        rows_by_file = {
            "source_documents.jsonl": [replay_document],
            "entities.jsonl": entities,
            "securities.jsonl": securities,
            "positions.jsonl": positions,
            "quarantine.jsonl": quarantines,
        }
        raw_name = f"source{source_extension}"
        expected_files = {raw_name: {"rows": None, "sha256": sha256_bytes(source_bytes), "bytes": len(source_bytes)}}
        for name, rows in rows_by_file.items():
            digest = hashlib.sha256()
            length = 0
            for row in rows:
                line = (json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
                digest.update(line)
                length += len(line)
            expected_files[name] = {"rows": len(rows), "sha256": digest.hexdigest(), "bytes": length}
        expected_counts = {
            "source_documents": 1, "positions": len(positions), "entities": len(entities),
            "securities": len(securities), "quarantined": len(quarantines),
        }
        if manifest.get("files") != expected_files or manifest.get("counts") != expected_counts:
            raise StageError("existing vintage manifest or replay payload differs; immutable vintage held")
        for name, meta in expected_files.items():
            path = destination / name
            if path.is_symlink() or not path.is_file():
                raise StageError(f"existing vintage payload missing or unsafe: {name}")
            digest = hashlib.sha256()
            length = lines = 0
            with path.open("rb") as handle:
                for block in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(block)
                    length += len(block)
                    lines += block.count(b"\n")
            if (digest.hexdigest() != meta["sha256"] or length != meta["bytes"]
                    or (meta["rows"] is not None and lines != meta["rows"])):
                raise StageError(f"existing vintage payload integrity mismatch: {name}")
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        raise StageError(f"existing vintage invalid: {destination}") from exc


def type_threshold_stage(source_name: str, document: dict, positions: list[dict],
                         *, reported_publication_date: str | None,
                         supplied_publication_date: str | None) -> None:
    """Correct event-grain aliases in fresh threshold vintages only.

    Legacy parser dictionaries are retained for exact v1 replay. A reporting
    event is not a portfolio date or trade, and rights components are not
    verified ordinary beneficial shares. No identity or release is inferred.
    """
    event = document["portfolio_as_of_date"]
    document["portfolio_as_of_date"] = None
    document["canonical_eligible"] = False
    document["source_grain"] = "threshold_event_rights_not_portfolio"
    if source_name == FCA_SOURCE:
        document["threshold_crossing_date"] = event
        document["reported_document_publication_date"] = reported_publication_date
        document["supplied_document_publication_date"] = supplied_publication_date
        conflict = bool(reported_publication_date and supplied_publication_date
                        and reported_publication_date != supplied_publication_date)
        document["source_document_publication_date"] = None if conflict else reported_publication_date
        document["document_publication_date_status"] = (
            "conflicting_reported_and_supplied_dates_held" if conflict
            else "reported_current_document_date_not_initial_lineage" if reported_publication_date
            else "supplied_date_unverified" if supplied_publication_date
            else "unknown"
        )
        document["supplied_position_amendment_date_unverified"] = document["latest_position_specific_amendment_date"]
    document["original_public_filing_date"] = None
    document["latest_position_specific_amendment_date"] = None
    for row in positions:
        event_date = row["portfolio_as_of_date"]
        if not event_date or row["effective_or_transaction_date"] != event_date:
            raise StageError("threshold event date missing or inconsistent; source stage held")
        if source_name == FCA_SOURCE:
            if event_date != event or row["effective_date_basis"] != "threshold_crossing_date_disclosed_by_filer":
                raise StageError("FCA threshold event not reconciled to source document")
            row["threshold_crossing_date"] = event_date
            row["issuer_notified_date"] = document["issuer_notified_date"]
            row["source_document_publication_date"] = document["source_document_publication_date"]
            row["document_publication_date_status"] = document["document_publication_date_status"]
            row["supplied_position_amendment_date_unverified"] = document["supplied_position_amendment_date_unverified"]
            row["aggregation_eligibility"] = "withheld_pending_identity_and_threshold_rights_reconciliation"
        else:
            if row["effective_date_basis"] != "afm_date_notification_obligation_not_trade_date":
                raise StageError("AFM notification-obligation date basis unknown")
            row["notification_obligation_date"] = event_date
            row["reported_share_count_component"] = row["shares"]
        row["event_date_basis"] = row.pop("effective_date_basis")
        row["portfolio_as_of_date"] = None
        row["portfolio_as_of_date_basis"] = "not_a_portfolio_disclosure"
        row["effective_or_transaction_date"] = None
        row["original_public_filing_date"] = None
        row["latest_position_specific_amendment_date"] = None
        row["trade_date"] = None
        row["shares"] = None
        row["native_currency"] = None
        row["canonical_eligible"] = False
        row["source_grain"] = "threshold_event_rights_not_portfolio"


def finalized_bundle(
    output_root: Path,
    source_name: str,
    source_bytes: bytes,
    source_extension: str,
    source_document: dict,
    positions: list[dict],
    entities: list[dict],
    securities: list[dict],
    quarantines: list[dict],
    retrieved_at: str,
    expected_manifest_sha256: str | None = None,
    reported_publication_date: str | None = None,
    supplied_publication_date: str | None = None,
) -> Path:
    if expected_manifest_sha256 is not None and (
        not isinstance(expected_manifest_sha256, str)
        or re.fullmatch(r"[a-f0-9]{64}", expected_manifest_sha256) is None
    ):
        raise StageError("expected manifest SHA-256 must be 64 lowercase hexadecimal characters")
    source_sha = sha256_bytes(source_bytes)
    destination = output_root / source_name / source_sha
    threshold = source_name in (FCA_SOURCE, AFM_SOURCE)
    schema_version = THRESHOLD_SCHEMA_VERSION if threshold else SCHEMA_VERSION
    if destination.exists():
        # Preserve original v1 threshold bytes exactly. Selecting the old parser
        # semantics does not authorize canonical use. The independent manifest
        # pin (when supplied) is verified before the manifest can select replay.
        if threshold:
            try:
                path = destination / "manifest.json"
                if destination.is_symlink() or path.is_symlink():
                    raise StageError("existing vintage must not use a symlink")
                original = path.read_bytes()
                if expected_manifest_sha256 is not None and sha256_bytes(original) != expected_manifest_sha256:
                    raise StageError("existing vintage differs from independently pinned manifest SHA-256")
                schema_version = json.loads(original.decode("utf-8")).get("schema_version")
            except (OSError, ValueError, TypeError, AttributeError) as exc:
                raise StageError("existing threshold vintage manifest invalid") from exc
            if schema_version not in (SCHEMA_VERSION, THRESHOLD_SCHEMA_VERSION):
                raise StageError("unknown threshold source vintage schema; held")
            if schema_version == THRESHOLD_SCHEMA_VERSION:
                type_threshold_stage(source_name, source_document, positions,
                                     reported_publication_date=reported_publication_date,
                                     supplied_publication_date=supplied_publication_date)
        verify_existing_vintage(
            destination, source_name, source_bytes, source_extension, source_document,
            positions, entities, securities, quarantines, expected_manifest_sha256, schema_version,
        )
        return destination
    if expected_manifest_sha256 is not None:
        raise StageError("pinned vintage is missing; verification cannot create a replacement")
    if threshold:
        type_threshold_stage(source_name, source_document, positions,
                             reported_publication_date=reported_publication_date,
                             supplied_publication_date=supplied_publication_date)

    output_root.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=f".{source_name}-", dir=output_root))
    try:
        raw_path = temporary / f"source{source_extension}"
        raw_path.write_bytes(source_bytes)
        files: dict[str, dict] = {
            raw_path.name: {"rows": None, "sha256": source_sha, "bytes": len(source_bytes)}
        }
        for name, rows in (
            ("source_documents.jsonl", [source_document]),
            ("entities.jsonl", entities),
            ("securities.jsonl", securities),
            ("positions.jsonl", positions),
            ("quarantine.jsonl", quarantines),
        ):
            row_count, digest = write_jsonl(temporary / name, rows)
            files[name] = {
                "rows": row_count,
                "sha256": digest,
                "bytes": (temporary / name).stat().st_size,
            }
        manifest = {
            "schema_version": schema_version,
            "source": source_name,
            "source_sha256": source_sha,
            "retrieved_at": retrieved_at,
            "handoff_owner": "issue-75-centralized-ownership",
            "canonical_merge_performed": False,
            "counts": {
                "source_documents": 1,
                "positions": len(positions),
                "entities": len(entities),
                "securities": len(securities),
                "quarantined": len(quarantines),
            },
            "files": files,
        }
        (temporary / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary.rename(destination)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return destination


def extract_pdf_text(pdf_path: Path) -> str:
    executable = shutil.which("pdftotext")
    if not executable:
        raise StageError("pdftotext is required for FCA PDF staging")
    result = subprocess.run(
        [executable, "-layout", str(pdf_path), "-"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if result.returncode != 0:
        raise StageError(f"pdftotext failed: {result.stderr.strip()}")
    if "NOTIFICATION OF MAJOR HOLDINGS" not in result.stdout.upper():
        raise StageError("document is not a recognizable TR-1 notification")
    return result.stdout


def _match(text: str, pattern: str, label: str) -> str:
    found = re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE | re.DOTALL)
    if not found:
        raise StageError(f"TR-1 missing {label}")
    return " ".join(found.group(1).strip().split())


def parse_fca_tr1_text(text: str) -> dict:
    issuer = _match(
        text,
        r"1a\.\s*Identity of the issuer.*?of existing shares[^\n]*?\s{2,}([A-Z][A-Z0-9 .,&'()/\-]+)\s*\n",
        "issuer",
    )
    notifier = _match(
        text,
        r"3\.\s*Details of person subject.*?\n\s*Name\s+([^\n]+)",
        "notifying person",
    )
    threshold_raw = _match(
        text,
        r"5\.\s*Date on which the threshold was crossed or.*?\n\s*([^\n]*\d{4})",
        "threshold-crossing date",
    )
    issuer_notified_raw = _match(
        text,
        r"6\.\s*Date on which issuer notified[^:]*:\s*([^\n]+)",
        "issuer notification date",
    )
    isin_matches = list(re.finditer(
        r"\n\s*([A-Z]{2}[A-Z0-9]{9}\d)\s+([\d,]+)\s+([\d,]+)\s+([\d.]+)\s+([\d.]+)",
        text,
    ))
    if not isin_matches:
        raise StageError("TR-1 missing a parseable voting-rights share-class row")
    if len(isin_matches) != 1:
        raise AmbiguousShareClass("TR-1 contains multiple share-class rows; resolution required")
    isin, direct, indirect, direct_pct, indirect_pct = isin_matches[0].groups()
    if not valid_isin(isin):
        raise AmbiguousShareClass("TR-1 share-class ISIN checksum invalid")
    total_match = re.search(
        r"threshold was\s+\n?\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d,]+)\s*\n\s*crossed or reached",
        text,
        flags=re.IGNORECASE,
    )
    total_votes = clean_decimal(total_match.group(4)) if total_match else None
    total_pct = clean_decimal(total_match.group(3)) if total_match else None
    return {
        "issuer_name": issuer,
        "notifier_name": notifier,
        "portfolio_as_of_date": parse_human_date(threshold_raw),
        "issuer_notified_date": parse_human_date(issuer_notified_raw),
        "isin": isin,
        "direct_voting_rights": clean_decimal(direct),
        "indirect_voting_rights": clean_decimal(indirect),
        "direct_voting_pct": clean_decimal(direct_pct),
        "indirect_voting_pct": clean_decimal(indirect_pct),
        "total_voting_rights": total_votes,
        "total_voting_pct": total_pct,
    }


class VisibleTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.values: list[str] = []
        self.hidden_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style"}:
            self.hidden_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style"} and self.hidden_depth:
            self.hidden_depth -= 1

    def handle_data(self, data: str) -> None:
        if self.hidden_depth:
            return
        value = " ".join(html.unescape(data).split())
        if value:
            self.values.append(value)


def _next_value(values: list[str], label: str, *, start: int = 0) -> tuple[str, int]:
    for index in range(start, len(values) - 1):
        if values[index].casefold() == label.casefold():
            return values[index + 1], index + 1
    raise StageError(f"TR-1 HTML missing {label}")


def parse_fca_tr1_html(source_bytes: bytes) -> dict:
    parser = VisibleTextParser()
    parser.feed(source_bytes.decode("utf-8", "replace"))
    values = parser.values
    try:
        form_index = next(i for i, item in enumerate(values) if "TR-1:" in item and "major holdings" in item.lower())
    except StopIteration as exc:
        raise StageError("document is not a recognizable TR-1 HTML filing") from exc
    isin, isin_index = _next_value(values, "ISIN", start=form_index)
    issuer, issuer_index = _next_value(values, "Issuer Name", start=isin_index)
    details_index = next(
        i for i in range(issuer_index, len(values))
        if values[i].startswith("3. Details of person subject")
    )
    notifier, _ = _next_value(values, "Name", start=details_index)
    threshold_label = next(
        i for i in range(details_index, len(values))
        if values[i].startswith("5. Date on which the threshold")
    )
    threshold_raw = values[threshold_label + 1]
    notified_label = next(
        i for i in range(threshold_label, len(values))
        if values[i].startswith("6. Date on which Issuer notified")
    )
    issuer_notified_raw = values[notified_label + 1]
    total_label = next(
        i for i in range(notified_label, len(values))
        if values[i].startswith("Resulting situation on the date")
    )
    total_values = [clean_decimal(value) for value in values[total_label + 1:total_label + 5]]
    if len(total_values) != 4 or any(value is None for value in total_values):
        raise StageError("TR-1 HTML missing total-position values")
    # Never attribute an issuer-wide total to the first of multiple classes.
    class_header = next((i for i in range(total_label, len(values))
                         if values[i].startswith("Class/Type of shares ISIN")), None)
    if class_header is None:
        raise AmbiguousShareClass("TR-1 HTML missing share-class section")
    subtotal = next((i for i in range(class_header + 1, len(values))
                     if values[i].startswith("Sub Total 8.A")), None)
    if subtotal is None:
        raise AmbiguousShareClass("TR-1 HTML missing share-class subtotal boundary")
    class_rows = [i for i in range(class_header + 1, subtotal)
                  if re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}\d", values[i].replace(" ", "").upper())]
    if len(class_rows) != 1:
        raise AmbiguousShareClass("TR-1 HTML requires exactly one identifiable share-class row")
    class_row = class_rows[0]
    reported_isin = values[class_row].replace(" ", "").upper()
    if not valid_isin(reported_isin) or not valid_isin(isin.replace(" ", "").upper()):
        raise AmbiguousShareClass("TR-1 HTML issuer or share-class ISIN checksum invalid")
    if reported_isin != isin.replace(" ", "").upper():
        raise AmbiguousShareClass("TR-1 HTML issuer/share-class ISIN mismatch")
    class_values = [clean_decimal(value) for value in values[class_row + 1:subtotal]]
    class_values = [value for value in class_values if value is not None]
    if len(class_values) < 2:
        raise StageError("TR-1 HTML missing share-class voting values")
    # The new FCA/RNS form omits blank direct cells from the text stream.  The
    # subtotal is authoritative for attached voting rights; do not manufacture
    # a direct/indirect split when the blank-cell placement is unavailable.
    return {
        "issuer_name": issuer,
        "notifier_name": notifier,
        "portfolio_as_of_date": parse_human_date(threshold_raw),
        "issuer_notified_date": parse_human_date(issuer_notified_raw),
        "isin": reported_isin,
        "direct_voting_rights": None,
        "indirect_voting_rights": None,
        "direct_voting_pct": None,
        "indirect_voting_pct": None,
        "attached_voting_rights": class_values[-2],
        "attached_voting_pct": class_values[-1],
        "total_voting_pct": total_values[2],
        "total_voting_rights": total_values[3],
        "document_publication_date": parse_human_date(values[form_index - 1]),
    }


def build_fca_bundle(
    args: argparse.Namespace,
    source_bytes: bytes,
    parsed: dict,
    extension: str,
) -> Path:
    retrieved_at = iso_timestamp(args.retrieved_at, field="retrieved_at")
    publication_date = iso_date(args.publication_date, field="publication_date")
    if not publication_date:
        publication_date = parsed.get("document_publication_date")
    latest_amendment_date = iso_date(args.latest_amendment_date, field="latest_amendment_date")
    source_sha = sha256_bytes(source_bytes)
    source_id = stable_id("source", FCA_SOURCE, args.source_url, source_sha)
    notifier_id = stable_id("entity-observation", FCA_SOURCE, parsed["notifier_name"])
    security_id = f"isin:{parsed['isin']}"
    source_document = {
        "source_document_id": source_id,
        "source": FCA_SOURCE,
        "jurisdiction": "GB",
        "source_url": args.source_url,
        "source_sha256": source_sha,
        "license_status": "public_regulatory_disclosure_terms_apply",
        "license_url": "https://data.fca.org.uk/artefacts/NSM_Terms_of_Use.pdf",
        "portfolio_as_of_date": parsed["portfolio_as_of_date"],
        "original_public_filing_date": publication_date,
        "latest_position_specific_amendment_date": latest_amendment_date,
        "issuer_notified_date": parsed["issuer_notified_date"],
        "retrieved_at": retrieved_at,
        "frequency": "event_driven_threshold_disclosure",
        "coverage_type": "threshold_disclosure_not_full_portfolio",
        "source_record_id": args.source_record_id,
    }
    position = {
        "position_id": stable_id("position", source_id, parsed["isin"], 1),
        "source_document_id": source_id,
        "holder_observation_id": notifier_id,
        "reported_holder_name": parsed["notifier_name"],
        "ultimate_parent_id": None,
        "parent_rollup_status": "unknown_not_inferred",
        "security_id": security_id,
        "reported_issuer_name": parsed["issuer_name"],
        "reported_isin": parsed["isin"],
        "portfolio_as_of_date": parsed["portfolio_as_of_date"],
        "original_public_filing_date": publication_date,
        "latest_position_specific_amendment_date": latest_amendment_date,
        "effective_or_transaction_date": parsed["portfolio_as_of_date"],
        "effective_date_basis": "threshold_crossing_date_disclosed_by_filer",
        "trade_date": None,
        "direct_voting_rights": parsed["direct_voting_rights"],
        "indirect_voting_rights": parsed["indirect_voting_rights"],
        "attached_voting_rights": parsed.get("attached_voting_rights"),
        "total_voting_rights": parsed["total_voting_rights"],
        "direct_voting_pct": parsed["direct_voting_pct"],
        "indirect_voting_pct": parsed["indirect_voting_pct"],
        "attached_voting_pct": parsed.get("attached_voting_pct"),
        "total_voting_pct": parsed["total_voting_pct"],
        "shares": None,
        "market_value": None,
        "native_currency": None,
        "coverage_type": "threshold_disclosure_not_full_portfolio",
        "aggregation_eligibility": "direct_disclosure_only_no_parent_rollup",
        "confidence": "reported",
    }
    entities = [{
        "entity_observation_id": notifier_id,
        "reported_name": parsed["notifier_name"],
        "entity_type": "person_or_legal_entity_unknown",
        "canonical_entity_id": None,
        "resolution_status": "unresolved",
        "source_document_id": source_id,
    }]
    securities = [{
        "security_id": security_id,
        "reported_isin": parsed["isin"],
        "reported_issuer_name": parsed["issuer_name"],
        "canonical_security_id": None,
        "resolution_status": "reported_isin_unreconciled",
        "source_document_id": source_id,
    }]
    return finalized_bundle(
        Path(args.output_root), FCA_SOURCE, source_bytes, extension, source_document,
        [position], entities, securities, [], retrieved_at,
        expected_manifest_sha256=getattr(args, "expected_manifest_sha256", None),
        reported_publication_date=parsed.get("document_publication_date"),
        supplied_publication_date=iso_date(args.publication_date, field="publication_date"),
    )


def stage_fca(args: argparse.Namespace) -> Path:
    pdf_path = Path(args.input_pdf)
    source_bytes = pdf_path.read_bytes()
    if not source_bytes.startswith(b"%PDF-"):
        raise StageError("FCA input is not a PDF")
    try:
        parsed = parse_fca_tr1_text(extract_pdf_text(pdf_path))
    except AmbiguousShareClass as exc:
        return quarantine_fca(args, source_bytes, ".pdf", str(exc))
    return build_fca_bundle(args, source_bytes, parsed, ".pdf")


def stage_fca_html(args: argparse.Namespace) -> Path:
    html_path = Path(args.input_html)
    source_bytes = html_path.read_bytes()
    if b"<html" not in source_bytes[:4096].lower():
        raise StageError("FCA input is not HTML")
    try:
        parsed = parse_fca_tr1_html(source_bytes)
    except AmbiguousShareClass as exc:
        return quarantine_fca(args, source_bytes, ".html", str(exc))
    return build_fca_bundle(args, source_bytes, parsed, ".html")


def quarantine_fca(args: argparse.Namespace, raw: bytes, extension: str, reason: str) -> Path:
    """Preserve the complete source and explicit ambiguity; emit no position."""
    retrieved = iso_timestamp(args.retrieved_at, field="retrieved_at")
    source_id = stable_id("source", FCA_SOURCE, args.source_url, sha256_bytes(raw))
    source = {
        "source_document_id": source_id, "source": FCA_SOURCE, "jurisdiction": "GB",
        "source_url": args.source_url, "source_record_id": args.source_record_id,
        "source_sha256": sha256_bytes(raw), "retrieved_at": retrieved,
        "license_status": "public_regulatory_disclosure_terms_apply",
        "license_url": "https://data.fca.org.uk/artefacts/NSM_Terms_of_Use.pdf",
        "coverage_type": "threshold_disclosure_not_full_portfolio",
        "portfolio_as_of_date": None,
        "original_public_filing_date": iso_date(args.publication_date, field="publication_date"),
        "latest_position_specific_amendment_date": iso_date(args.latest_amendment_date, field="latest_amendment_date"),
        "staging_status": "quarantined_share_class_identity",
    }
    return finalized_bundle(Path(args.output_root), FCA_SOURCE, raw, extension, source,
                            [], [], [], [{"source_document_id": source_id,
                                         "reason": "ambiguous_share_class_identity",
                                         "detail": reason}], retrieved,
                            expected_manifest_sha256=getattr(args, "expected_manifest_sha256", None),
                            supplied_publication_date=iso_date(args.publication_date, field="publication_date"))


def column_index(cell_ref: str) -> int:
    letters = re.match(r"[A-Z]+", cell_ref.upper())
    if not letters:
        raise StageError(f"invalid XLSX cell reference: {cell_ref}")
    value = 0
    for char in letters.group(0):
        value = value * 26 + ord(char) - 64
    return value - 1


def read_xlsx_rows(path: Path) -> Iterator[tuple[str, int, list[str]]]:
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise StageError("EAPF input is not an XLSX workbook") from exc
    with archive:
        names = set(archive.namelist())
        required = {"xl/workbook.xml", "xl/_rels/workbook.xml.rels"}
        if not required.issubset(names):
            raise StageError("XLSX workbook metadata is incomplete")
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            for item in root.findall("m:si", NS):
                shared.append("".join(node.text or "" for node in item.iterfind(".//m:t", NS)))
        relationships = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {
            rel.attrib["Id"]: rel.attrib["Target"].lstrip("/")
            for rel in relationships.findall(f"{{{REL_NS}}}Relationship")
        }
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        for sheet in workbook.findall("m:sheets/m:sheet", NS):
            title = sheet.attrib.get("name", "Sheet")
            relation_id = sheet.attrib.get(f"{{{OFFICE_REL_NS}}}id")
            target = targets.get(relation_id or "", "")
            if not target.startswith("xl/"):
                target = "xl/" + target.lstrip("/")
            if target not in names:
                continue
            root = ET.fromstring(archive.read(target))
            for row in root.findall(".//m:sheetData/m:row", NS):
                values: list[str] = []
                for cell in row.findall("m:c", NS):
                    idx = column_index(cell.attrib.get("r", "A1"))
                    while len(values) <= idx:
                        values.append("")
                    cell_type = cell.attrib.get("t")
                    if cell_type == "inlineStr":
                        value = "".join(n.text or "" for n in cell.iterfind(".//m:t", NS))
                    else:
                        node = cell.find("m:v", NS)
                        value = node.text if node is not None and node.text is not None else ""
                        if cell_type == "s" and value:
                            value = shared[int(value)]
                    values[idx] = value.strip()
                yield title, int(row.attrib.get("r", "0")), values


def normalized_header(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


HEADER_ALIASES = {
    "name": {"holding", "holding name", "security", "security name", "company", "company name", "asset name"},
    "isin": {"isin", "isin code"},
    "ticker": {"ticker", "ticker symbol", "sedol ticker"},
    "shares": {"shares", "number of shares", "quantity", "units"},
    "market_value": {"market value", "value", "market value gbp", "valuation"},
    "currency": {"currency", "market value currency", "valuation currency"},
    "manager": {"manager", "investment manager", "fund manager", "portfolio manager"},
    "portfolio": {"portfolio", "fund", "mandate", "asset class", "pool"},
    "weight": {"weight", "portfolio weight", "percent of fund", "% of fund", "% of market value", "of pension fund"},
}


def detect_header(rows: list[tuple[str, int, list[str]]]) -> tuple[int, dict[str, int]]:
    best: tuple[int, dict[str, int]] | None = None
    for offset, (_, _, values) in enumerate(rows[:80]):
        mapping: dict[str, int] = {}
        for index, raw in enumerate(values):
            header = normalized_header(raw)
            for key, aliases in HEADER_ALIASES.items():
                if header in aliases and key not in mapping:
                    mapping[key] = index
        if "name" in mapping and len(mapping) >= 3:
            if best is None or len(mapping) > len(best[1]):
                best = (offset, mapping)
    if best is None:
        raise StageError("EAPF workbook has no recognizable holdings header")
    return best


def value_at(row: list[str], mapping: dict[str, int], key: str) -> str | None:
    index = mapping.get(key)
    if index is None or index >= len(row):
        return None
    return row[index].strip() or None


def disclosed_currency_from_headers(row: list[str], mapping: dict[str, int]) -> str | None:
    """Return only a currency explicitly disclosed in the value-column header."""
    header = value_at(row, mapping, "market_value") or ""
    if "£" in header or re.search(r"\bGBP\b", header, flags=re.IGNORECASE):
        return "GBP"
    return None


def portfolio_weight_multiplier(row: list[str], mapping: dict[str, int]) -> Decimal:
    """Convert an Excel fractional value only when the source header says percent."""
    header = value_at(row, mapping, "weight") or ""
    return Decimal("100") if "%" in header else Decimal("1")


def parse_eapf_workbook(path: Path, source_id: str, as_of: str) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    by_sheet: dict[str, list[tuple[str, int, list[str]]]] = {}
    for record in read_xlsx_rows(path):
        by_sheet.setdefault(record[0], []).append(record)
    positions: list[dict] = []
    entities: dict[str, dict] = {}
    securities: dict[str, dict] = {}
    quarantines: list[dict] = []
    seen: set[tuple[str, tuple[str, ...]]] = set()
    fund_id = "institution:environment-agency-pension-fund"
    entities[fund_id] = {
        "entity_observation_id": fund_id,
        "reported_name": "Environment Agency Pension Fund",
        "entity_type": "institutional_asset_owner",
        "canonical_entity_id": None,
        "resolution_status": "source_named_unreconciled",
        "source_document_id": source_id,
    }
    for sheet, rows in by_sheet.items():
        try:
            header_offset, mapping = detect_header(rows)
        except StageError:
            continue
        header_values = rows[header_offset][2]
        disclosed_value_currency = disclosed_currency_from_headers(header_values, mapping)
        weight_multiplier = portfolio_weight_multiplier(header_values, mapping)
        for _, row_number, values in rows[header_offset + 1:]:
            name = value_at(values, mapping, "name")
            if not name or normalized_header(name) in {"total", "subtotal"}:
                continue
            isin = (value_at(values, mapping, "isin") or "").replace(" ", "").upper() or None
            ticker = value_at(values, mapping, "ticker")
            manager = value_at(values, mapping, "manager")
            portfolio = value_at(values, mapping, "portfolio")
            shares = clean_decimal(value_at(values, mapping, "shares"))
            market_value = clean_decimal(value_at(values, mapping, "market_value"))
            reported_currency = (value_at(values, mapping, "currency") or "").upper() or None
            currency = reported_currency or disclosed_value_currency
            weight = clean_decimal(value_at(values, mapping, "weight"))
            if weight is not None and weight_multiplier != Decimal("1"):
                weight = format(Decimal(weight) * weight_multiplier, "f")
            if isin and not valid_isin(isin):
                quarantines.append({
                    "source_document_id": source_id,
                    "sheet": sheet,
                    "source_row": row_number,
                    "reason": "invalid_reported_isin",
                    "raw_cells": values,
                    "reported_isin": isin,
                    "reported_name": name,
                })
                continue
            if not isin and not ticker:
                quarantines.append({
                    "source_document_id": source_id,
                    "sheet": sheet,
                    "source_row": row_number,
                    "reason": "missing_security_identifier",
                    "raw_cells": values,
                    "reported_name": name,
                })
                continue
            security_id = f"isin:{isin}" if isin else stable_id("reported-security", EAPF_SOURCE, ticker, name)
            # Only identical source rows in the same sheet are duplicates. Equal
            # quantities alone cannot establish equality of valuation or weight.
            key = (sheet, tuple(values))
            if key in seen:
                quarantines.append({
                    "source_document_id": source_id,
                    "sheet": sheet,
                    "source_row": row_number,
                    "reason": "exact_source_duplicate_held_out",
                    "raw_cells": values,
                    "reported_name": name,
                    "reported_isin": isin,
                })
                continue
            seen.add(key)
            securities.setdefault(security_id, {
                "security_id": security_id,
                "reported_isin": isin,
                "reported_ticker": ticker,
                "reported_issuer_name": name,
                "canonical_security_id": None,
                "resolution_status": "reported_identifier_unreconciled",
                "source_document_id": source_id,
            })
            manager_id = None
            if manager:
                manager_id = stable_id("entity-observation", EAPF_SOURCE, manager)
                entities.setdefault(manager_id, {
                    "entity_observation_id": manager_id,
                    "reported_name": manager,
                    "entity_type": "reported_investment_manager",
                    "canonical_entity_id": None,
                    "resolution_status": "unresolved_no_parent_inference",
                    "source_document_id": source_id,
                })
            positions.append({
                "position_id": stable_id("position", source_id, sheet, row_number),
                "source_document_id": source_id,
                "holder_observation_id": fund_id,
                "reported_holder_name": "Environment Agency Pension Fund",
                "reported_manager_observation_id": manager_id,
                "reported_manager_name": manager,
                "ultimate_parent_id": None,
                "parent_rollup_status": "unknown_not_inferred",
                "security_id": security_id,
                "reported_issuer_name": name,
                "reported_isin": isin,
                "reported_ticker": ticker,
                "reported_portfolio": portfolio,
                "portfolio_as_of_date": as_of,
                "effective_or_transaction_date": None,
                "trade_date": None,
                "shares": shares,
                "market_value": market_value,
                "native_currency": currency,
                "native_currency_basis": (
                    "reported_row_currency" if reported_currency
                    else "reported_market_value_header" if disclosed_value_currency
                    else "unavailable"
                ),
                "pct_portfolio": weight,
                "pct_portfolio_basis": (
                    "reported_percent_header_scaled_from_excel_fraction"
                    if weight_multiplier != Decimal("1")
                    else "reported_raw_value"
                ),
                "coverage_type": "full_disclosed_fund_holdings",
                "aggregation_eligibility": "direct_asset_owner_only_no_manager_or_parent_rollup",
                "confidence": "reported",
                "source_sheet": sheet,
                "source_row": row_number,
            })
    # Distinct repeated security observations can be lots or overlapping rows.
    # Retain each source row, but require reconciliation before aggregation.
    groups: dict[tuple, list[dict]] = {}
    for position in positions:
        identity = (position["source_sheet"], position["reported_manager_name"],
                    position["reported_portfolio"], position["security_id"])
        groups.setdefault(identity, []).append(position)
    for group in groups.values():
        if len(group) > 1:
            for position in group:
                position["aggregation_eligibility"] = "withheld_pending_repeated_security_observation_reconciliation"
    if not positions:
        raise StageError("EAPF workbook produced no identified holdings")
    return positions, list(entities.values()), list(securities.values()), quarantines


def _legacy_eapf_payload(args: argparse.Namespace) -> tuple:
    input_path = Path(args.input_xlsx)
    source_bytes = input_path.read_bytes()
    if source_bytes.lstrip().lower().startswith((b"<html", b"<!doctype html")):
        raise StageError("EAPF download returned HTML instead of XLSX; access is blocked, not ingested")
    as_of = iso_date(args.as_of, field="as_of", required=True)
    publication_date = iso_date(args.publication_date, field="publication_date")
    retrieved_at = iso_timestamp(args.retrieved_at, field="retrieved_at")
    source_sha = sha256_bytes(source_bytes)
    source_id = stable_id("source", EAPF_SOURCE, args.source_url, source_sha)
    positions, entities, securities, quarantines = parse_eapf_workbook(input_path, source_id, as_of or "")
    for position in positions:
        position["original_public_filing_date"] = publication_date
        position["latest_position_specific_amendment_date"] = None
    source_document = {
        "source_document_id": source_id,
        "source": EAPF_SOURCE,
        "jurisdiction": "GB",
        "source_url": args.source_url,
        "source_sha256": source_sha,
        "license_status": "permitted_open_government_licence_v3",
        "license_url": OGL_V3,
        "attribution": EAPF_ATTRIBUTION,
        "portfolio_as_of_date": as_of,
        "original_public_filing_date": publication_date,
        "latest_position_specific_amendment_date": None,
        "retrieved_at": retrieved_at,
        "frequency": "quarterly_with_publication_lag",
        "coverage_type": "full_disclosed_fund_holdings",
        "source_record_id": args.source_record_id,
    }
    return (source_bytes, source_document, positions, entities, securities, quarantines, retrieved_at)


def stage_eapf(args: argparse.Namespace) -> Path:
    """Verify a legacy v1 vintage only; never stage a new generic EAPF workbook.

    The old generic mapping treats mixed-instrument quantity as shares and
    valuation currency as native currency, and retained the unredacted XLSX.
    Its historical bytes remain immutable, not eligible for canonical use.
    Fresh EAPF acquisition requires the source-specific factual/redacted stage.
    """
    source_bytes = Path(args.input_xlsx).read_bytes()
    if source_bytes.lstrip().lower().startswith((b"<html", b"<!doctype html")):
        raise StageError("EAPF download returned HTML instead of XLSX; access is blocked, not ingested")
    destination = Path(args.output_root) / EAPF_SOURCE / sha256_bytes(source_bytes)
    if not destination.is_dir() or destination.is_symlink():
        raise StageError("generic EAPF adapter is legacy replay only; fresh mixed-instrument stage held; use audited source-specific factual/redacted producer")
    pin = getattr(args, "expected_manifest_sha256", None)
    if pin is not None and (not isinstance(pin, str) or re.fullmatch(r"[a-f0-9]{64}", pin) is None):
        raise StageError("expected manifest SHA-256 must be 64 lowercase hexadecimal characters")
    raw, document, positions, entities, securities, quarantines, _ = _legacy_eapf_payload(args)
    if raw != source_bytes:
        raise StageError("EAPF source changed during legacy replay")
    verify_existing_vintage(
        destination, EAPF_SOURCE, raw, ".xlsx", document, positions,
        entities, securities, quarantines, pin, SCHEMA_VERSION,
    )
    return destination


AFM_HEADERS = {
    "Datum meldingsplicht", "Uitgevende instelling", "Meldingsplichtige",
    "Kvk-nr", "Plaats", "Soort aandeel", "Kapitaalbelang", "Stemrecht",
    "Wijze van beschikken", "Aantal aandelen", "Aantal stemmen",
    "Aantal equivalente aandelen", "Soort aandeel ENG", "Toelichting",
    "Soort aandeel procentuele verdeling", "Totale deelneming",
    "Rechtstreeks reëel", "Rechtstreeks potentieel", "Middellijk reëel",
    "Middellijk potentieel", "Totaal kapitaalbelang", "Rechtstreeks", "Middellijk",
}


def parse_afm_date(value: str) -> str:
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d %H:%M:%S").date().isoformat()
    except ValueError as exc:
        raise StageError(f"invalid AFM notification-obligation date: {value!r}") from exc


def parse_afm_register(
    path: Path,
    source_id: str,
    *,
    since: str | None = None,
) -> tuple[list[dict], list[dict], list[dict], list[dict], dict]:
    since_date = iso_date(since, field="since")
    positions: list[dict] = []
    entities: dict[str, dict] = {}
    securities: dict[str, dict] = {}
    quarantines: list[dict] = []
    seen: set[str] = set()
    notification_groups: set[str] = set()
    all_issuers: set[str] = set()
    all_holders: set[str] = set()
    total_source_rows = 0
    source_last_update_date = None
    with path.open(encoding="cp1252", newline="") as handle:
        reader = csv.DictReader(handle, delimiter=";")
        if not reader.fieldnames or not AFM_HEADERS.issubset(reader.fieldnames):
            raise StageError("AFM CSV header does not match the approved register schema")
        for row_number, row in enumerate(reader, 2):
            raw_date = (row.get("Datum meldingsplicht") or "").strip()
            if raw_date.startswith("Datum laatste update "):
                source_last_update_date = datetime.strptime(
                    raw_date.removeprefix("Datum laatste update ").strip(), "%d %b %Y"
                ).date().isoformat()
                continue
            if raw_date == "Disclaimer CSV" or not raw_date:
                continue
            total_source_rows += 1
            issuer = (row.get("Uitgevende instelling") or "").strip()
            holder = (row.get("Meldingsplichtige") or "").strip()
            all_issuers.add(issuer)
            all_holders.add(holder)
            as_of = parse_afm_date(raw_date)
            if since_date and as_of < since_date:
                continue
            if not issuer or not holder:
                quarantines.append({
                    "source_document_id": source_id,
                    "source_row": row_number,
                    "reason": "missing_issuer_or_notifying_person",
                    "raw_date_notification_obligation": raw_date,
                })
                continue
            canonical_raw = json.dumps(
                {key: row.get(key) for key in reader.fieldnames},
                sort_keys=True,
                ensure_ascii=False,
                separators=(",", ":"),
            )
            row_hash = sha256_bytes(canonical_raw.encode("utf-8"))
            if row_hash in seen:
                quarantines.append({
                    "source_document_id": source_id,
                    "source_row": row_number,
                    "reason": "exact_source_duplicate_held_out",
                    "source_record_hash": row_hash,
                    "reported_issuer_name": issuer,
                    "reported_holder_name": holder,
                })
                continue
            seen.add(row_hash)
            holder_id = stable_id("entity-observation", AFM_SOURCE, holder)
            entities.setdefault(holder_id, {
                "entity_observation_id": holder_id,
                "reported_name": holder,
                "entity_type": "person_or_legal_entity_unknown",
                "canonical_entity_id": None,
                "resolution_status": "unresolved_no_parent_inference",
                "source_document_id": source_id,
            })
            share_class = (
                (row.get("Soort aandeel ENG") or "").strip()
                or (row.get("Soort aandeel") or "").strip()
                or None
            )
            security_id = stable_id("reported-security", AFM_SOURCE, issuer, share_class)
            securities.setdefault(security_id, {
                "security_id": security_id,
                "reported_isin": None,
                "reported_issuer_name": issuer,
                "reported_share_class": share_class,
                "reported_issuer_registry_number": (row.get("Kvk-nr") or "").strip() or None,
                "reported_issuer_location": (row.get("Plaats") or "").strip() or None,
                "canonical_security_id": None,
                "resolution_status": "no_security_identifier_unreconciled",
                "source_document_id": source_id,
            })
            notification_group_id = stable_id("notification-group", AFM_SOURCE, as_of, issuer, holder)
            notification_groups.add(notification_group_id)
            positions.append({
                "position_id": stable_id("position", source_id, row_hash),
                "source_document_id": source_id,
                "source_record_id": f"row-sha256:{row_hash}",
                "source_record_id_basis": "deterministic_row_hash_no_regulator_record_id_in_export",
                "source_row": row_number,
                "notification_group_id": notification_group_id,
                "holder_observation_id": holder_id,
                "reported_holder_name": holder,
                "ultimate_parent_id": None,
                "parent_rollup_status": "unknown_not_inferred",
                "security_id": security_id,
                "reported_issuer_name": issuer,
                "reported_isin": None,
                "reported_share_class": share_class,
                "portfolio_as_of_date": as_of,
                "portfolio_as_of_date_basis": "afm_date_notification_obligation",
                "original_public_filing_date": None,
                "latest_position_specific_amendment_date": None,
                "effective_or_transaction_date": as_of,
                "effective_date_basis": "afm_date_notification_obligation_not_trade_date",
                "trade_date": None,
                "shares": clean_afm_decimal(row.get("Aantal aandelen")),
                "voting_rights": clean_afm_decimal(row.get("Aantal stemmen")),
                "equivalent_shares": clean_afm_decimal(row.get("Aantal equivalente aandelen")),
                "market_value": None,
                "native_currency": None,
                "native_currency_basis": "not_reported",
                "reported_capital_interest_type": (row.get("Kapitaalbelang") or "").strip() or None,
                "reported_voting_rights_type": (row.get("Stemrecht") or "").strip() or None,
                "reported_disposition_method": (row.get("Wijze van beschikken") or "").strip() or None,
                "reported_percentage_distribution_type": (
                    row.get("Soort aandeel procentuele verdeling") or ""
                ).strip() or None,
                "total_participation_pct": clean_afm_decimal(row.get("Totale deelneming")),
                "direct_actual_pct": clean_afm_decimal(row.get("Rechtstreeks reëel")),
                "direct_potential_pct": clean_afm_decimal(row.get("Rechtstreeks potentieel")),
                "indirect_actual_pct": clean_afm_decimal(row.get("Middellijk reëel")),
                "indirect_potential_pct": clean_afm_decimal(row.get("Middellijk potentieel")),
                "total_capital_interest_pct": clean_afm_decimal(row.get("Totaal kapitaalbelang")),
                "direct_pct": clean_afm_decimal(row.get("Rechtstreeks")),
                "indirect_pct": clean_afm_decimal(row.get("Middellijk")),
                "reported_note": (row.get("Toelichting") or "").strip() or None,
                "coverage_type": "threshold_disclosure_not_full_portfolio",
                "aggregation_eligibility": "withheld_pending_notification_and_share_class_reconciliation",
                "confidence": "reported_unreconciled_component",
            })
    if not positions:
        raise StageError("AFM register produced no selected disclosure components")
    metadata = {
        "total_source_rows": total_source_rows,
        "selected_unique_rows": len(positions),
        "selected_notification_groups": len(notification_groups),
        "total_source_issuers": len(all_issuers - {""}),
        "total_source_notifying_persons": len(all_holders - {""}),
        "source_last_update_date": source_last_update_date,
        "selection_since": since_date,
    }
    return positions, list(entities.values()), list(securities.values()), quarantines, metadata


def stage_afm(args: argparse.Namespace) -> Path:
    input_path = Path(args.input_csv)
    source_bytes = input_path.read_bytes()
    if source_bytes.lstrip().lower().startswith((b"<html", b"<!doctype html")):
        raise StageError("AFM download returned HTML instead of CSV; access is blocked, not ingested")
    retrieved_at = iso_timestamp(args.retrieved_at, field="retrieved_at")
    source_sha = sha256_bytes(source_bytes)
    source_id = stable_id("source", AFM_SOURCE, args.source_url, source_sha)
    positions, entities, securities, quarantines, metadata = parse_afm_register(
        input_path, source_id, since=args.since,
    )
    source_document = {
        "source_document_id": source_id,
        "source": AFM_SOURCE,
        "jurisdiction": "NL",
        "source_url": args.source_url,
        "source_sha256": source_sha,
        "license_status": "copy_and_distribution_permitted_with_explicit_afm_attribution",
        "license_url": AFM_TERMS,
        "attribution": AFM_ATTRIBUTION,
        "portfolio_as_of_date": None,
        "original_public_filing_date": None,
        "latest_position_specific_amendment_date": None,
        "source_last_update_date": metadata["source_last_update_date"],
        "retrieved_at": retrieved_at,
        "frequency": "event_driven_threshold_disclosure_register_snapshot",
        "coverage_type": "threshold_disclosure_not_full_portfolio",
        "source_record_id": args.source_record_id,
        "selection_since": metadata["selection_since"],
        "coverage_denominator": {
            "raw_disclosure_components_in_full_export": metadata["total_source_rows"],
            "issuers_in_full_export": metadata["total_source_issuers"],
            "notifying_persons_in_full_export": metadata["total_source_notifying_persons"],
            "selected_unique_disclosure_components": metadata["selected_unique_rows"],
            "selected_notification_groups": metadata["selected_notification_groups"],
        },
        "limitations": [
            "AFM export has no row-level notification identifier; deterministic row hashes are staging identifiers.",
            "Rows are disclosure components and are withheld from aggregation until notification and share-class reconciliation.",
            "Notification-obligation date is preserved separately and is not treated as a trade date.",
            "This threshold register is not a full portfolio and does not establish beneficial ownership below thresholds.",
        ],
    }
    return finalized_bundle(
        Path(args.output_root), AFM_SOURCE, source_bytes, ".csv", source_document,
        positions, entities, securities, quarantines, retrieved_at,
        expected_manifest_sha256=getattr(args, "expected_manifest_sha256", None),
    )


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)
    fca = commands.add_parser("fca-tr1", help="stage an official FCA NSM TR-1 PDF")
    fca.add_argument("input_pdf")
    fca.add_argument("output_root")
    fca.add_argument("--source-url", required=True)
    fca.add_argument("--source-record-id", required=True)
    fca.add_argument("--publication-date")
    fca.add_argument("--latest-amendment-date")
    fca.add_argument("--retrieved-at")
    fca.set_defaults(handler=stage_fca)
    fca_html = commands.add_parser("fca-tr1-html", help="stage an official FCA NSM/RNS TR-1 HTML filing")
    fca_html.add_argument("input_html")
    fca_html.add_argument("output_root")
    fca_html.add_argument("--source-url", required=True)
    fca_html.add_argument("--source-record-id", required=True)
    fca_html.add_argument("--publication-date")
    fca_html.add_argument("--latest-amendment-date")
    fca_html.add_argument("--retrieved-at")
    fca_html.set_defaults(handler=stage_fca_html)
    eapf = commands.add_parser("eapf-xlsx", help="verify an existing legacy EAPF workbook vintage; fresh acquisition is held")
    eapf.add_argument("input_xlsx")
    eapf.add_argument("output_root")
    eapf.add_argument("--source-url", required=True)
    eapf.add_argument("--source-record-id", required=True)
    eapf.add_argument("--as-of", required=True)
    eapf.add_argument("--publication-date")
    eapf.add_argument("--retrieved-at")
    eapf.set_defaults(handler=stage_eapf)
    afm = commands.add_parser("afm-csv", help="stage the public AFM substantial-holdings register CSV")
    afm.add_argument("input_csv")
    afm.add_argument("output_root")
    afm.add_argument("--source-url", required=True)
    afm.add_argument("--source-record-id", required=True)
    afm.add_argument("--since")
    afm.add_argument("--retrieved-at")
    afm.set_defaults(handler=stage_afm)
    for command in (fca, fca_html, eapf, afm):
        command.add_argument(
            "--expected-manifest-sha256",
            help="verify an existing vintage against an independently retained manifest SHA-256; never create a replacement",
        )
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        destination = args.handler(args)
    except (OSError, StageError, subprocess.TimeoutExpired) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(destination)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

