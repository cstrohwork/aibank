#!/usr/bin/env python3
"""Validate the exact public-site tree before repository publication.

Checks local HTML/CSS dependencies, JSON syntax, and the principal generated
manifest references. External URLs are intentionally out of scope here and are
tested only after GitHub Pages is available.
"""

from __future__ import annotations

import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path, PurePosixPath
import re
from urllib.parse import unquote, urlsplit


EXTERNAL_SCHEMES = {"http", "https", "mailto", "tel", "data", "javascript"}
CSS_URL = re.compile(r"url\(\s*(['\"]?)([^)'\"]+)\1\s*\)", re.IGNORECASE)
ROOT_CODE_REQUEST = re.compile(
    r"\b(?:fetch|importScripts|Worker|import|register)\s*\(\s*['\"]/(?!/)",
    re.IGNORECASE,
)
MAX_REPORTED_ERRORS = 100


class ReferenceParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.references: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        values = dict(attrs)
        for attribute in ("href", "src", "poster", "action", "formaction"):
            value = values.get(attribute)
            if value:
                self.references.append(value)
        srcset = values.get("srcset")
        if srcset:
            self.references.extend(item.strip().split()[0] for item in srcset.split(","))


def _resolve(site: Path, source: Path, reference: str) -> Path | None:
    reference = reference.strip()
    if not reference or reference.startswith("#") or reference.startswith("//"):
        return None
    parsed = urlsplit(reference)
    if parsed.scheme.lower() in EXTERNAL_SCHEMES or parsed.netloc:
        return None
    decoded = unquote(parsed.path)
    if not decoded:
        return None
    if decoded.startswith("/"):
        relative = PurePosixPath(decoded.lstrip("/"))
    else:
        relative = PurePosixPath(source.relative_to(site).parent.as_posix()) / decoded
    parts: list[str] = []
    for part in relative.parts:
        if part in ("", "."):
            continue
        if part == "..":
            if not parts:
                raise ValueError("reference escapes the public root")
            parts.pop()
        else:
            parts.append(part)
    candidate = site.joinpath(*parts)
    if decoded.endswith("/") or candidate.is_dir():
        candidate /= "index.html"
    return candidate


def _check_reference(site: Path, source: Path, reference: str, errors: list[str]) -> bool:
    try:
        target = _resolve(site, source, reference)
    except ValueError as exc:
        errors.append(f"{source.relative_to(site)} -> {reference}: {exc}")
        return True
    if target is not None and not target.is_file():
        errors.append(f"{source.relative_to(site)} -> missing {reference}")
    return target is not None


def _is_root_local(reference: str) -> bool:
    value = reference.strip()
    if not value.startswith("/") or value.startswith("//"):
        return False
    parsed = urlsplit(value)
    return not parsed.scheme and not parsed.netloc


def _json(site: Path, relative: str, errors: list[str]):
    path = site / relative
    if not path.is_file():
        errors.append("missing required JSON: " + relative)
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        errors.append(f"invalid JSON {relative}: {exc}")
        return None


def _check_manifest_references(site: Path, errors: list[str]) -> int:
    checked = 0
    atlas = _json(site, "CapitalSignal/data/atlas/manifest.json", errors)
    if isinstance(atlas, dict):
        for rows in atlas.get("lenses", {}).values():
            for row in rows if isinstance(rows, list) else []:
                name = row.get("file") if isinstance(row, dict) else None
                if not isinstance(name, str) or not (site / "CapitalSignal/data/atlas" / name).is_file():
                    errors.append("atlas manifest references missing/invalid file: " + repr(name))
                checked += 1
    holdings = _json(site, "CapitalSignal/data/13f/index.json", errors)
    if isinstance(holdings, dict):
        for row in holdings.get("managers", []):
            name = row.get("file") if isinstance(row, dict) else None
            if not isinstance(name, str) or not (site / "CapitalSignal/data/13f" / name).is_file():
                errors.append("13F index references missing/invalid file: " + repr(name))
            checked += 1
    model = _json(site, "CapitalSignal/data/fundamentals/model_data.json", errors)
    if isinstance(model, dict):
        for row in model.get("companies", {}).values():
            name = row.get("data_file") if isinstance(row, dict) else None
            if name is None:
                continue
            if not isinstance(name, str) or not (site / "CapitalSignal/data/fundamentals" / name).is_file():
                errors.append("model manifest references missing/invalid file: " + repr(name))
            checked += 1
    profile_status = _json(site, "CapitalSignal/spotlight/investors/manifest.json", errors)
    if isinstance(profile_status, dict):
        if profile_status.get("schema_version") != 1:
            errors.append("public investor profile status has unsupported schema_version")
        count_fields = ("cached_investor_count", "generated_count", "failed_active_count", "changed_this_run")
        if any(not isinstance(profile_status.get(key), int) or profile_status[key] < 0 for key in count_fields):
            errors.append("public investor profile status lacks valid generation totals")
        private_fields = {"scope", "validated_normalized_usd_profile_count", "without_validated_normalized_usd_count"}
        leaked = sorted(private_fields.intersection(profile_status))
        if leaked:
            errors.append("public investor profile status contains worker fields: " + ", ".join(leaked))
        checked += 1
    history = _json(site, "CapitalSignal/data/history/status.json", errors)
    if isinstance(history, dict):
        if history.get("schema_version") != 1:
            errors.append("public SEC history status has unsupported schema_version")
        if not isinstance(history.get("investor_filings"), dict):
            errors.append("public SEC history status lacks investor filing rollups")
        if not isinstance(history.get("filing_quarter_tracker"), dict):
            errors.append("public SEC history status lacks quarter tracker")
        private_fields = {
            "investor_ingestion_priority", "raw_storage_backend", "storage_limit_bytes",
            "archive_bytes", "git_raw_bytes", "failure_recovery_slots",
        }
        leaked = sorted(private_fields.intersection(history))
        if leaked:
            errors.append("public SEC history status contains internal worker fields: " + ", ".join(leaked))
        checked += 1
    for required in (
        "CapitalSignal/data/fundamentals/status.json",
        "CapitalSignal/data/fundamentals/model_status.json",
        "CapitalSignal/skunkworks/catalog.json",
    ):
        _json(site, required, errors)
        checked += 1
    return checked


def _check_ownership_pages(site: Path, errors: list[str]) -> int:
    data = site / "CapitalSignal/ownership/data"
    bases = (("pages", "firm"), ("funds", "fund"), ("changes/firm", "firm"), ("changes/fund", "fund"))
    count = 0
    generations = set()
    first_filings = {}
    for directory, lane in bases:
        for ticker in ("AAPL", "KDP", "NVDA"):
            group = data / directory / ticker
            if not group.is_dir():
                continue
            label = group.relative_to(site).as_posix()
            index = _json(site, label + "/index.json", errors)
            if not isinstance(index, dict):
                continue
            entries = index.get("pages")
            digest = index.get("candidate_sha256")
            source = index.get("source_commit")
            period = index.get("report_date")
            prior = index.get("prior_report_date")
            is_change = directory.startswith("changes/")
            page_size = index.get("page_size")
            if (
                not isinstance(entries, dict) or index.get("ticker") != ticker or index.get("lane", "firm") != lane
                or not re.fullmatch(r"[0-9a-f]{64}", str(digest))
                or not re.fullmatch(r"[0-9a-f]{40}", str(source))
                or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", str(period))
                or type(page_size) is not int or not 1 <= page_size <= 250
                or (is_change and (not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", str(prior)) or prior >= period))
            ):
                errors.append(f"{label} has invalid ownership page index")
                continue
            generations.add((digest, source, period))
            expected_names = {f"{number:04}.json" for number in range(1, len(entries) + 1)}
            if entries.keys() != expected_names or {p.name for p in group.iterdir() if p.is_file()} != expected_names | {"index.json"}:
                errors.append(f"{label} has missing, unexpected or nonconsecutive pages")
                continue
            rows_seen = 0
            first_positions = None
            for number, name in enumerate(sorted(entries), 1):
                checked = entries[name]
                page = _json(site, label + "/" + name, errors)
                data_bytes = (group / name).read_bytes()
                rows = page.get("positions") if isinstance(page, dict) else None
                if (
                    not isinstance(checked, dict) or not isinstance(page, dict)
                    or hashlib.sha256(data_bytes).hexdigest() != checked.get("sha256")
                    or not isinstance(rows, list) or not 1 <= len(rows) <= page_size
                    or (number < len(entries) and len(rows) != page_size) or len(rows) != checked.get("rows")
                    or (page.get("ticker"), page.get("report_date"), page.get("source_commit"), page.get("candidate_sha256"))
                    != (ticker, period, source, digest)
                    or page.get("lane", "firm") != lane or page.get("page") != number
                    or page.get("prior_report_date") != prior
                    or (not is_change and (page.get("first_rank"), page.get("last_rank"))
                        != (rows_seen + 1, rows_seen + len(rows)))
                ):
                    errors.append(f"{label}/{name} disagrees with its ownership page index")
                else:
                    rows_seen += len(rows)
                    if number == 1 and not is_change:
                        first_positions = rows
                count += 1
            coverage = index.get("coverage")
            if is_change:
                declared_rows = sum(coverage.values()) if isinstance(coverage, dict) and all(
                    type(value) is int and value >= 0 for value in coverage.values()
                ) else None
            else:
                declared_rows = index.get("eligible_funds" if lane == "fund" else "eligible_managers")
            if type(declared_rows) is not int or rows_seen != declared_rows:
                errors.append(f"{label} disagrees with its published ownership position count")
            if first_positions is not None:
                for row in first_positions:
                    if isinstance(row, dict) and isinstance(row.get("accession"), str):
                        stamp = (lane, period, row.get("filed_at"), row.get("source_url"))
                        if first_filings.setdefault(row["accession"], stamp) != stamp:
                            errors.append(f"{label} has inconsistent first-page filing {row['accession']}")
            if not is_change and lane == "firm":
                top_label = f"CapitalSignal/ownership/data/{ticker}.json"
                top = _json(site, top_label, errors)
                if not isinstance(top, dict) or (
                    top.get("ticker"), top.get("period"), top.get("source_commit"),
                    top.get("eligible_managers"), top.get("positions"),
                ) != (ticker, period, source, declared_rows, first_positions or []):
                    errors.append(f"{top_label} disagrees with its ranked first page")
    if len(generations) > 1:
        errors.append("ownership pages mix audited checkpoint generations")
    context_label = "CapitalSignal/ownership/data/filing-context.json"
    if generations and (data / "filing-context.json").is_file():
        context = _json(site, context_label, errors)
        filings = context.get("filings") if isinstance(context, dict) else None
        if not isinstance(filings, dict) or any(context.get("source_commit") != source for _, source, _ in generations):
            errors.append(f"{context_label} disagrees with the ranked source checkpoint")
        else:
            for accession, expected in first_filings.items():
                filing = filings.get(accession)
                if not isinstance(filing, dict) or (
                    filing.get("accession"), filing.get("lane"), filing.get("report_date"),
                    filing.get("filed_at"), filing.get("source_url"),
                ) != (accession, *expected):
                    errors.append(f"{context_label} disagrees with first-page filing {accession}")
    return count


def validate(site: Path) -> dict:
    errors: list[str] = []
    nojekyll = site / ".nojekyll"
    nojekyll_ready = nojekyll.is_file() and nojekyll.stat().st_size == 0
    if not nojekyll_ready:
        errors.append("missing or non-empty .nojekyll static-site marker")
    pages_workflow = site / ".github/workflows/deploy-pages.yml"
    required_workflow_text = (
        "contents: read", "pages: write", "id-token: write",
        "actions/configure-pages@v5", "actions/upload-pages-artifact@v4",
        "actions/deploy-pages@v4",
    )
    forbidden_workflow_text = ("contents: write", "secrets.", "CNAME")
    try:
        pages_workflow_text = pages_workflow.read_text(encoding="utf-8")
        pages_workflow_ready = (
            all(item in pages_workflow_text for item in required_workflow_text)
            and all(item not in pages_workflow_text for item in forbidden_workflow_text)
        )
    except (FileNotFoundError, UnicodeDecodeError):
        pages_workflow_ready = False
    if not pages_workflow_ready:
        errors.append("missing or unsafe destination Pages deployment workflow")
    html_files = list(site.rglob("*.html"))
    css_files = list(site.rglob("*.css"))
    json_files = list(site.rglob("*.json"))
    js_files = list(site.rglob("*.js"))
    reference_count = 0
    root_local_references = 0
    root_code_requests = 0
    for path in html_files:
        parser = ReferenceParser()
        try:
            text = path.read_text(encoding="utf-8")
            parser.feed(text)
        except (UnicodeDecodeError, ValueError) as exc:
            errors.append(f"invalid HTML text {path.relative_to(site)}: {exc}")
            continue
        for reference in parser.references:
            if _is_root_local(reference):
                errors.append(
                    f"{path.relative_to(site)} -> non-portable root-local reference {reference}"
                )
                root_local_references += 1
            reference_count += _check_reference(site, path, reference, errors)
        root_code_requests += len(ROOT_CODE_REQUEST.findall(text))
        if ROOT_CODE_REQUEST.search(text):
            errors.append(f"{path.relative_to(site)} contains non-portable root-local code request")
    for path in css_files:
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            errors.append(f"invalid CSS text {path.relative_to(site)}: {exc}")
            continue
        for match in CSS_URL.finditer(text):
            reference = match.group(2)
            if _is_root_local(reference):
                errors.append(
                    f"{path.relative_to(site)} -> non-portable root-local CSS reference {reference}"
                )
                root_local_references += 1
            reference_count += _check_reference(site, path, reference, errors)
    for path in js_files:
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            errors.append(f"invalid JavaScript text {path.relative_to(site)}: {exc}")
            continue
        matches = len(ROOT_CODE_REQUEST.findall(text))
        root_code_requests += matches
        if matches:
            errors.append(f"{path.relative_to(site)} contains {matches} non-portable root-local code requests")
    json_valid = 0
    for path in json_files:
        try:
            json.loads(path.read_text(encoding="utf-8"))
            json_valid += 1
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            errors.append(f"invalid JSON {path.relative_to(site)}: {exc}")
    manifest_references = _check_manifest_references(site, errors)
    ownership_pages = _check_ownership_pages(site, errors)
    return {
        "html_files": len(html_files),
        "css_files": len(css_files),
        "js_files": len(js_files),
        "json_files": len(json_files),
        "json_valid": json_valid,
        "local_references": reference_count,
        "root_local_references": root_local_references,
        "root_code_requests": root_code_requests,
        "manifest_references": manifest_references,
        "ownership_pages": ownership_pages,
        "nojekyll_ready": nojekyll_ready,
        "pages_workflow_ready": pages_workflow_ready,
        "error_count": len(errors),
        "errors": errors[:MAX_REPORTED_ERRORS],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--site-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    report = validate(args.site_dir.resolve())
    if args.report:
        args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "errors"}, sort_keys=True))
    for error in report["errors"]:
        print("ERROR:", error)
    if report["error_count"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
