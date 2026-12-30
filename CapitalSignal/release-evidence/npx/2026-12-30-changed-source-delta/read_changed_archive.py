"""One-time bounded public Git metadata-only delta; never acquire SEC source or stage/deploy."""
import hashlib
import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request
from calendar_cutoff_ledger import (
    ARCH, PARTS, Reader, compare, git_blob, packed, sha, validate_manifest,
)

RAW = "https://raw.githubusercontent.com/cstrohwork/aibank/"
HISTORY = "CapitalSignal/data/history/"
MAX_TOTAL = 60_000_000
MAX_DELTA_LOG = 150_000


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("redirect forbidden for pinned source")


def get_blob(commit, path, p):
    size = p["compressed_bytes"]
    url = RAW + commit + "/" + HISTORY + path
    opener = urllib.request.build_opener(NoRedirect())
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "CapitalSignal-NPX-exact-Git-metadata-read",
                "Accept-Encoding": "identity",
            })
            with opener.open(req, timeout=25) as response:
                if response.status != 200 or response.geturl() != url:
                    raise ValueError("unexpected origin or status")
                raw = response.read(size + 1)
            break
        except (urllib.error.URLError, TimeoutError) as exc:
            if (attempt or isinstance(exc, urllib.error.HTTPError) and
                    exc.code not in (429, 500, 502, 503, 504)):
                raise
            time.sleep(2)
    if len(raw) != size or git_blob(raw) != p["git_blob"]:
        raise ValueError("immutable compressed Git bytes mismatch " + path)
    if "sha256" in p and sha(raw) != p["sha256"]:
        raise ValueError("strong digest mismatch " + path)
    return raw


def main(old_path, new_path):
    old, new = [validate_manifest(json.loads(Path(x).read_bytes()))
                for x in (old_path, new_path)]
    # This job is strictly a single changed archive replay, not catalogue acquisition.
    if old["pins"][ARCH]["git_blob"] == new["pins"][ARCH]["git_blob"]:
        raise ValueError("unchanged archive: no runner needed")
    if any(old["pins"][p] != new["pins"][p] for p in PARTS):
        raise ValueError("unexpected catalogue delta: re-pin and review separately")
    cache = Path("cache")
    cache.mkdir()
    pins = {}
    for path in (*PARTS, ARCH):
        for m in (old, new):
            p = m["pins"][path]
            if p["git_blob"] in pins:
                continue
            pins[p["git_blob"]] = (m["main_commit"], path, p)
    if len(pins) != 6 or sum(x[2]["compressed_bytes"] for x in pins.values()) > MAX_TOTAL:
        raise ValueError("unexpected source read budget")
    started = time.monotonic()
    for blob, (commit, path, p) in pins.items():
        raw = get_blob(commit, path, p)
        (cache / (blob + ".gz")).write_bytes(raw)
        print("NPX_PIN_READ " + json.dumps({"commit": commit, "path": path,
              "git_blob": blob, "bytes": len(raw), "sha256": sha(raw)}, sort_keys=True), flush=True)
    receipt = compare(Reader(cache), old, new)
    full = packed(receipt)
    delta = packed(receipt["changes"])
    report = {k: v for k, v in receipt.items() if k not in ("current_full_ledger", "changes")}
    report["full_receipt_sha256"] = hashlib.sha256(full).hexdigest()
    report["full_receipt_bytes"] = len(full)
    report["complete_delta_sha256"] = hashlib.sha256(delta).hexdigest()
    report["complete_delta_bytes"] = len(delta)
    report["total_compressed_Git_reads"] = sum(x[2]["compressed_bytes"] for x in pins.values())
    report["wall_seconds"] = round(time.monotonic() - started, 3)
    report["changed_accession_keys"] = sorted(receipt["changes"])
    if len(delta) <= MAX_DELTA_LOG:
        report["complete_delta"] = receipt["changes"]
    else:
        raise ValueError("unexpected large delta: no partial evidence or release")
    if receipt["unique_path_blob_reads"] != 6:
        raise ValueError("unexpected re-read")
    # No candidate or full ledger artifact: compact exact source evidence in job log.
    print("NPX_CHANGED_ARCHIVE_RECEIPT " + packed(report).decode(), flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: read_changed_archive.py prior.json current.json")
    main(*sys.argv[1:])
