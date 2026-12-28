#!/usr/bin/env python3
"""Bounded downloader for approved international-ownership source files.

Only explicitly allowlisted public URLs are accepted.  The downloader uses no
cookies, credentials or account session, rejects cross-host redirects and HTML
challenge pages, validates the XLSX container before publication, and writes a
machine-readable acquisition result on both success and failure.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path


EAPF_2026_Q2_URL = (
    "https://www.eapf.org.uk/investment/~/media/"
    "6636A16B41214C5790595CBECA586E1F.ashx"
)
APPROVED_URLS = {EAPF_2026_Q2_URL}
APPROVED_HOSTS = {"www.eapf.org.uk", "eapf.org.uk"}
MAX_BYTES = 100 * 1024 * 1024
USER_AGENT = (
    "CapitalSignal-public-data/1.0 "
    "(+https://github.com/cstrohwork/aibank; bounded public-source retrieval)"
)


class AcquisitionError(RuntimeError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def validate_url(url: str, *, exact: bool = True) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in APPROVED_HOSTS:
        raise AcquisitionError("source URL is not an approved HTTPS host")
    if parsed.username or parsed.password or parsed.fragment:
        raise AcquisitionError("source URL contains forbidden authority or fragment data")
    if exact and url not in APPROVED_URLS:
        raise AcquisitionError("source URL is not explicitly allowlisted")


class ApprovedRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        validate_url(newurl, exact=False)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def validate_xlsx(path: Path) -> None:
    try:
        with zipfile.ZipFile(path) as workbook:
            names = set(workbook.namelist())
            required = {"[Content_Types].xml", "xl/workbook.xml"}
            if not required.issubset(names):
                raise AcquisitionError("download is a ZIP but not a valid XLSX workbook")
            corrupt = workbook.testzip()
            if corrupt:
                raise AcquisitionError(f"downloaded XLSX contains a corrupt member: {corrupt}")
    except zipfile.BadZipFile as exc:
        raise AcquisitionError("download is not an XLSX ZIP container") from exc


def write_evidence(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def fetch(url: str, output: Path, evidence: Path, *, timeout: int = 45) -> dict:
    started = utc_now()
    result = {
        "schema_version": "international-source-acquisition-v1",
        "source_url": url,
        "retrieved_at": started,
        "status": "failed",
        "credentials_used": False,
        "account_session_used": False,
        "max_bytes": MAX_BYTES,
    }
    temporary: Path | None = None
    try:
        validate_url(url)
        opener = urllib.request.build_opener(ApprovedRedirectHandler())
        request = urllib.request.Request(
            url,
            headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/octet-stream"},
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        fd, raw_path = tempfile.mkstemp(prefix=".international-source-", dir=output.parent)
        os.close(fd)
        temporary = Path(raw_path)
        digest = hashlib.sha256()
        size = 0
        with opener.open(request, timeout=timeout) as response, temporary.open("wb") as handle:
            final_url = response.geturl()
            validate_url(final_url, exact=False)
            content_type = response.headers.get_content_type()
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_BYTES:
                    raise AcquisitionError(f"source exceeds {MAX_BYTES} byte budget")
                handle.write(chunk)
                digest.update(chunk)
        prefix = temporary.read_bytes()[:256].lstrip().lower()
        if prefix.startswith((b"<html", b"<!doctype html")):
            raise AcquisitionError("source returned HTML instead of XLSX")
        validate_xlsx(temporary)
        temporary.replace(output)
        temporary = None
        result.update({
            "status": "retrieved",
            "final_url": final_url,
            "content_type": content_type,
            "bytes": size,
            "sha256": digest.hexdigest(),
            "output": str(output),
        })
        write_evidence(evidence, result)
        return result
    except (AcquisitionError, OSError, urllib.error.URLError, urllib.error.HTTPError) as exc:
        result.update({"error_type": type(exc).__name__, "error": str(exc)})
        write_evidence(evidence, result)
        raise AcquisitionError(str(exc)) from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--url", default=EAPF_2026_Q2_URL)
    parser.add_argument("--timeout", type=int, default=45)
    args = parser.parse_args(argv)
    try:
        result = fetch(args.url, args.output, args.evidence, timeout=args.timeout)
    except AcquisitionError as exc:
        print(f"error: {exc}")
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
