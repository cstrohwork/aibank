#!/usr/bin/env python3
"""Bounded serial FSMA public acquisition + immutable stage receipt."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import random
import urllib.error
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin
from stage_fsma_shareholding import INDEX, PREFIX, source_number, stage

MAX_DOCS = 12
MAX_BYTES = 16 * 1024 * 1024
SAMPLE_IDS = ("0417497106", "0451406524", "0403227515")


def get(url):
    if url != INDEX:
        source_number(url)
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    opener = urllib.request.build_opener(NoRedirect())
    request = urllib.request.Request(url, headers={
        "User-Agent": "CapitalSignal public-source research/1.0 (bounded serial retrieval)"
    })
    for attempt in range(2):
        try:
            with opener.open(request, timeout=35) as response:
                raw = response.read(MAX_BYTES + 1)
            break
        except urllib.error.HTTPError as exc:
            if attempt or exc.code not in (429, 500, 502, 503, 504):
                raise
            retry_after = exc.headers.get("Retry-After")
            # Do not ignore a long or nonnumeric server-specified delay.
            if retry_after and (not retry_after.isdigit() or int(retry_after) > 30):
                raise
            time.sleep(max(2 + random.random(), int(retry_after or "0")))
        except (urllib.error.URLError, TimeoutError):
            if attempt:
                raise
            time.sleep(2 + random.random())
    if len(raw) > MAX_BYTES:
        raise ValueError("response exceeds source budget")
    return raw


def documents(raw):
    links = re.findall(rb'href="(' + PREFIX.encode() + rb'\d{10}_en\.pdf)"', raw)
    urls = sorted(set(urljoin(INDEX, link.decode("ascii")) for link in links))
    if not urls:
        raise ValueError("FSMA index did not contain issuer links")
    return {source_number(url): url for url in urls}


def now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def select_disjoint(urls, prior, limit=12):
    if not 1 <= limit <= MAX_DOCS or len(prior)!=len(set(prior)) or not set(prior)<=set(urls):
        raise ValueError("invalid frozen index exclusion ledger")
    return [key for key in urls if key not in set(prior)][:limit]


def batch(root: Path, *, offset: int | None = None, limit: int = 3, selected_ids=None):
    if not 1 <= limit <= MAX_DOCS or (offset is not None and offset < 0):
        raise ValueError("invalid bounded batch")
    root.mkdir(parents=True, exist_ok=True)
    # Resume the same immutable index snapshot, never silently overwrite.
    index = root / "index.html"
    if not index.exists():
        raw = get(INDEX)
        documents(raw)
        temporary = index.with_suffix(".tmp")
        temporary.write_bytes(raw)
        temporary.replace(index)
    raw = index.read_bytes()
    urls = documents(raw)
    ids = list(selected_ids) if selected_ids is not None else (list(SAMPLE_IDS) if offset is None else list(urls)[offset:offset + limit])
    if len(ids)>MAX_DOCS or len(ids)!=len(set(ids)):
        raise ValueError('selected IDs duplicate or exceed source budget')
    receipt_path = root / "receipt.json"
    if not ids or any(i not in urls for i in ids):
        raise ValueError("selected issuer missing from source index")
    receipt = {"source": INDEX, "index_sha256": hashlib.sha256(raw).hexdigest(),
               "issuer_document_denominator": len(urls), "selected_ids": ids,
               "canonical_merge_performed": False, "results": []}
    for key in ids:
        url = urls[key]
        receipt_item = {"issuer_registry_number": key, "source_url": url}
        try:
            checkpoint = root / (key + ".json")
            if checkpoint.exists():
                cp = json.loads(checkpoint.read_text())
                pdf = root / (key + "-" + cp["sha256"] + ".pdf")
                if hashlib.sha256(pdf.read_bytes()).hexdigest() != cp["sha256"]:
                    raise ValueError("checkpoint checksum mismatch")
            else:
                time.sleep(1)
                data = get(url)
                if not data.startswith(b"%PDF-"):
                    raise ValueError("not a PDF")
                digest = hashlib.sha256(data).hexdigest()
                pdf = root / (key + "-" + digest + ".pdf")
                pdf.write_bytes(data)
                cp = {"sha256": digest, "retrieved_at": now()}
                temporary = checkpoint.with_suffix(".tmp")
                temporary.write_text(json.dumps(cp))
                temporary.replace(checkpoint)
            dest = stage(pdf, root / "staged", url, cp["retrieved_at"])
            manifest = json.loads((dest / "manifest.json").read_text())
            for file, evidence in manifest["files"].items():
                content = (dest / file).read_bytes()
                if hashlib.sha256(content).hexdigest() != evidence["sha256"]:
                    raise ValueError("staging digest mismatch")
                if evidence["rows"] is not None and len(content.splitlines()) != evidence["rows"]:
                    raise ValueError("staging count mismatch")
            receipt_item.update(cp, status="staged", counts=manifest["counts"],
                                manifest_sha256=hashlib.sha256((dest / "manifest.json").read_bytes()).hexdigest())
        except Exception as error:
            receipt_item.update(status="failed", error=type(error).__name__ + ": " + str(error))
        receipt["results"].append(receipt_item)
        temporary = receipt_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
        temporary.replace(receipt_path)
    return receipt


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--offset", type=int)
    p.add_argument("--limit", type=int, default=3)
    a = p.parse_args()
    r = batch(a.root, offset=a.offset, limit=a.limit)
    print(json.dumps(r, sort_keys=True))
    raise SystemExit(0 if all(x["status"] == "staged" for x in r["results"]) else 2)
