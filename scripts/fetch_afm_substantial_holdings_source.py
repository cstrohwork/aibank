#!/usr/bin/env python3
"""Retrieve one approved AFM substantial-holdings register export.

The fetch is public, credential-free and fail-closed. Redirects stay on the
explicit AFM host allowlist, HTML challenge/error pages are rejected, and a
machine-readable result is retained on success or failure.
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
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET


AFM_XML_URL = (
    "https://www.afm.nl/export.aspx?format=xml&"
    "type=1331d46f-3fb6-4a36-b903-9584972675af"
)
APPROVED_URLS = {AFM_XML_URL}
APPROVED_HOSTS = {"www.afm.nl", "afm.nl"}
MAX_BYTES = 100 * 1024 * 1024
USER_AGENT = (
    "CapitalSignal-public-data/1.0 "
    "(+https://github.com/cstrohwork/aibank; bounded public-register retrieval)"
)


class AcquisitionError(RuntimeError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def validate_url(url: str, *, exact: bool = True) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in APPROVED_HOSTS:
        raise AcquisitionError("source URL is not an approved AFM HTTPS host")
    if parsed.username or parsed.password or parsed.fragment:
        raise AcquisitionError("source URL contains forbidden authority or fragment data")
    if exact and url not in APPROVED_URLS:
        raise AcquisitionError("source URL is not explicitly allowlisted")


class ApprovedRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        validate_url(newurl, exact=False)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def validate_xml(path: Path) -> str:
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        raise AcquisitionError("download is not well-formed XML") from exc
    local_name = root.tag.rsplit("}", 1)[-1]
    if local_name.lower() in {"html", "error"}:
        raise AcquisitionError("source returned an HTML/error document instead of register XML")
    if len(root) == 0:
        raise AcquisitionError("register XML contains no records")
    return local_name


def write_evidence(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def fetch(url: str, output: Path, evidence: Path, *, timeout: int = 60) -> dict:
    result = {
        "schema_version": "international-source-acquisition-v1",
        "source": "afm_substantial_holdings_register",
        "source_url": url,
        "retrieved_at": utc_now(),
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
            headers={"User-Agent": USER_AGENT, "Accept": "application/xml,text/xml"},
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        fd, raw_path = tempfile.mkstemp(prefix=".afm-register-", dir=output.parent)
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
        prefix = temporary.read_bytes()[:512].lstrip().lower()
        if prefix.startswith((b"<html", b"<!doctype html")):
            raise AcquisitionError("source returned HTML instead of register XML")
        root_name = validate_xml(temporary)
        temporary.replace(output)
        temporary = None
        result.update({
            "status": "retrieved",
            "final_url": final_url,
            "content_type": content_type,
            "bytes": size,
            "sha256": digest.hexdigest(),
            "xml_root": root_name,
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
    parser.add_argument("--url", default=AFM_XML_URL)
    parser.add_argument("--timeout", type=int, default=60)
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
