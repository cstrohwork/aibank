#!/usr/bin/env python3
"""Build an exact, reviewed public-site tree for ``aibank_public``.

The output contains website code and the normalized public data that those pages
load. It excludes source, workflows, raw SEC archives, worker checkpoints,
validation evidence, credentials, and the custom-domain ``CNAME``. Publication
uses a destination-only credential; this module never handles a token.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import posixpath
from pathlib import Path, PurePosixPath
import re
import shutil
import urllib.parse


ROOT = Path(__file__).resolve().parents[1]
PAGE_ROOTS = (
    "CapitalSignal/daily", "CapitalSignal/weekly", "CapitalSignal/spotlight",
    "CapitalSignal/ownership", "CapitalSignal/fundamentals",
    "CapitalSignal/model", "CapitalSignal/skunkworks",
    "CapitalSignal/workerdashboard", "CapitalSignal/tools",
    "CapitalSignal/atlas", "CapitalSignal/subscribe", "CapitalSignal/sustainability",
    "CapitalSignal/investor-sustainability",
)
STATIC_SUFFIXES = {
    ".html", ".css", ".js", ".svg", ".png", ".jpg", ".jpeg",
    ".webp", ".ico", ".woff", ".woff2", ".txt",
}
REQUIRED_FILES = {
    "index.html", "CapitalSignal/index.html", "CapitalSignal/activism/13d-monitor/index.html",
    "CapitalSignal/daily/index.html", "CapitalSignal/weekly/index.html",
    "CapitalSignal/spotlight/index.html", "CapitalSignal/ownership/index.html",
    "CapitalSignal/fundamentals/index.html", "CapitalSignal/model/index.html",
    "CapitalSignal/skunkworks/index.html",
    "CapitalSignal/workerdashboard/index.html", "CapitalSignal/tools/index.html",
    "CapitalSignal/atlas/index.html", "CapitalSignal/subscribe/index.html",
    "CapitalSignal/sustainability/index.html", "CapitalSignal/sustainability/status.json",
    "CapitalSignal/investor-sustainability/index.html", "CapitalSignal/investor-sustainability/evidence.json",
}
MAX_FILE_BYTES = 25_000_000
# Exact-head inventory measured 2,295,635,565 bytes. Keep bounded headroom for
# new public profiles without allowing the publisher to absorb arbitrary caches.
MAX_TOTAL_BYTES = 3_000_000_000
# The generated investor/fund profile library is a first-class public site
# dependency.  Exact-head inventory measured 162,229 reviewed files; retain
# bounded headroom without silently dropping profiles.
MAX_FILES = 200_000
# Bypass Jekyll and deploy the reviewed tree with a destination-owned custom
# workflow. Branch-source Pages has a 1 GB published-site limit; the reviewed
# tree is larger, while GitHub's custom Pages artifact limit is 10 GB. The
# workflow is a fixed public output rather than a copied source workflow.
PAGES_ARTIFACT_MAX_BYTES = 10_000_000_000
DESTINATION_PAGES_WORKFLOW = b"""name: Deploy reviewed public site to Pages
on:
  push:
    branches: [main]
  workflow_dispatch:
permissions:
  contents: read
  pages: write
  id-token: write
concurrency:
  group: pages
  cancel-in-progress: true
jobs:
  deploy:
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@v4
      - uses: actions/configure-pages@v5
      - uses: actions/upload-pages-artifact@v4
        with:
          path: .
          name: github-pages-attempt-${{ github.run_attempt }}
      - name: Wait for uploaded Pages artifact metadata
        env:
          GH_TOKEN: ${{ github.token }}
        shell: bash
        run: |
          for attempt in {1..12}; do
            artifact_id="$(gh api "repos/${GITHUB_REPOSITORY}/actions/runs/${GITHUB_RUN_ID}/artifacts" --jq '.artifacts[] | select(.name == "github-pages-attempt-${{ github.run_attempt }}" and .expired == false) | .id' | head -n 1)" || true
            if [ -n "$artifact_id" ]; then
              echo "Pages artifact is visible: $artifact_id"
              sleep 15
              exit 0
            fi
            echo "Waiting for Pages artifact metadata (attempt $attempt/12)"
            sleep 15
          done
          echo "::error::Pages artifact metadata did not appear within the retry window"
          exit 1
      - name: Deploy reviewed artifact
        id: deployment
        uses: actions/deploy-pages@v4
        with:
          artifact_name: github-pages-attempt-${{ github.run_attempt }}
"""
GENERATED_PUBLIC_FILES = {
    ".nojekyll": b"",
    ".github/workflows/deploy-pages.yml": DESTINATION_PAGES_WORKFLOW,
}
SECRET_PATTERNS = {
    "private key": re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "GitHub token": re.compile(rb"gh[pousr]_[A-Za-z0-9]{30,}"),
    "AWS access key": re.compile(rb"AKIA[0-9A-Z]{16}"),
}
ROOT_LOCAL_HTML_ATTR = re.compile(
    r"(?P<prefix>\b(?:href|src|action|formaction|poster)\s*=\s*)"
    r"(?P<quote>[\"'])(?P<url>/[^\"']*)(?P=quote)",
    re.IGNORECASE,
)


def _is_public_json(relative: PurePosixPath) -> bool:
    """Return true only for reviewed, browser-consumed normalized outputs."""
    parts = relative.parts
    if relative == PurePosixPath("CapitalSignal/spotlight/investors/discover.json"):
        return True
    if re.fullmatch(r"CapitalSignal/spotlight/investors/daily/\\d{4}-\\d{2}-\\d{2}\\.json", str(relative)):
        return True
    if relative in {
        PurePosixPath("CapitalSignal/sustainability/status.json"),
        PurePosixPath("CapitalSignal/investor-sustainability/evidence.json"),
    }:
        return True
    if relative == PurePosixPath("CapitalSignal/skunkworks/catalog.json"):
        return True
    if parts[:3] == ("CapitalSignal", "ownership", "data"):
        return len(parts) == 4 and relative.suffix == ".json"
    if parts[:3] in {
        ("CapitalSignal", "spotlight", "investors"),
        ("CapitalSignal", "spotlight", "funds"),
    }:
        return relative.suffix == ".json" and (
            relative.name == "profile.json" or "versions" in parts
        )
    if parts[:3] in {
        ("CapitalSignal", "data", "atlas"),
        ("CapitalSignal", "data", "13f"),
    }:
        return relative.suffix == ".json"
    if parts[:3] == ("CapitalSignal", "data", "fundamentals"):
        if len(parts) == 4 and relative.name in {
            "status.json", "model_status.json", "model_data.json",
        }:
            return True
        return (
            len(parts) == 5 and parts[3] == "model_companies"
            and relative.suffix == ".json"
        )
    return False


def _candidate_paths(root: Path):
    for name in (
        "index.html", "CapitalSignal/index.html", "CapitalSignal/activism/13d-monitor/index.html",
    ):
        yield root / name
    for directory in PAGE_ROOTS:
        folder = root / directory
        if not folder.is_dir():
            continue
        for path in folder.rglob("*"):
            if not path.is_file() or path.is_symlink():
                continue
            relative = PurePosixPath(path.relative_to(root).as_posix())
            if path.suffix.lower() in STATIC_SUFFIXES or _is_public_json(relative):
                yield path
    for directory in (
        "CapitalSignal/data/atlas", "CapitalSignal/data/13f",
        "CapitalSignal/data/fundamentals",
    ):
        folder = root / directory
        if not folder.is_dir():
            continue
        for path in folder.rglob("*.json"):
            if path.is_file() and not path.is_symlink():
                relative = PurePosixPath(path.relative_to(root).as_posix())
                if _is_public_json(relative):
                    yield path


def collect(root: Path = ROOT) -> dict[str, Path]:
    files: dict[str, Path] = {}
    total_bytes = 0
    for path in _candidate_paths(root):
        relative = path.relative_to(root).as_posix()
        size = path.stat().st_size
        if size > MAX_FILE_BYTES:
            raise RuntimeError(f"Public asset exceeds {MAX_FILE_BYTES} bytes: {relative}")
        files[relative] = path
        total_bytes += size
    missing = sorted(REQUIRED_FILES - files.keys())
    if missing:
        raise RuntimeError("Required public site files are missing: " + ", ".join(missing))
    if len(files) > MAX_FILES:
        raise RuntimeError(f"Refusing {len(files)} public files; reviewed cap is {MAX_FILES}")
    if total_bytes > MAX_TOTAL_BYTES:
        raise RuntimeError(
            f"Refusing {total_bytes} public bytes; reviewed cap is {MAX_TOTAL_BYTES}"
        )
    return files



def _public_history_status(root: Path) -> bytes:
    """Project internal SEC worker status into the dashboard's public schema."""
    source = root / "CapitalSignal/data/history/status.json"
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Cannot build public SEC status from {source}: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError("SEC history status must be a JSON object")
    period_fields = (
        "discovered", "archived", "pending", "failed", "deferred",
        "positions_parsed", "normalization_errors",
    )

    def period(value):
        if not isinstance(value, dict):
            return None
        forms = value.get("by_form", {})
        public_forms = {}
        if isinstance(forms, dict):
            for form, counts in forms.items():
                if isinstance(counts, dict):
                    public_forms[str(form)] = {
                        key: counts.get(key, 0) for key in period_fields
                    }
        return {key: value.get(key, 0) for key in period_fields} | {
            "by_form": public_forms,
        }

    investor = data.get("investor_filings")
    if not isinstance(investor, dict):
        raise RuntimeError("SEC history status lacks investor filing rollups")
    public_investor = {
        key: investor.get(key)
        for key in ("filing_date_timezone", "as_of_date", "current_quarter_start")
    }
    for key in ("current_day", "current_quarter"):
        public_investor[key] = period(investor.get(key))

    tracker = data.get("filing_quarter_tracker")
    if not isinstance(tracker, dict) or not isinstance(tracker.get("quarters"), list):
        raise RuntimeError("SEC history status lacks the filing quarter tracker")
    quarter_fields = (
        "quarter", "covered_start", "covered_end", "window_status", "catalogued",
        "archived", "remaining_not_archived", "waiting", "failed", "deferred",
        "archive_coverage_pct", "position_forms_parsed", "normalization_errors",
    )
    quarters = []
    for row in tracker["quarters"]:
        if not isinstance(row, dict):
            continue
        item = {key: row.get(key) for key in quarter_fields}
        item["investor_forms"] = period(row.get("investor_forms"))
        quarters.append(item)
    public_tracker = {
        key: tracker.get(key)
        for key in ("filing_date_timezone", "coverage_start", "as_of_date", "basis")
    }
    public_tracker["quarters"] = quarters

    feed = data.get("live_feed")
    public_feed = None
    if isinstance(feed, dict):
        public_feed = {key: feed.get(key) for key in ("status", "new_accessions")}
    public = {
        "schema_version": 1,
        "status": data.get("status"),
        "updated_at": data.get("updated_at"),
        "catalogued_filings": data.get("catalogued_filings"),
        "archived_filings": data.get("archived_filings"),
        "pending_filings": data.get("pending_filings"),
        "download_failures": data.get("download_failures"),
        "normalization_failures": data.get("normalization_failures"),
        "live_feed": public_feed,
        "investor_filings": public_investor,
        "filing_quarter_tracker": public_tracker,
    }
    return (json.dumps(public, ensure_ascii=False, separators=(",", ":")) + chr(10)).encode("utf-8")



def _public_profile_status(root: Path) -> bytes:
    """Publish only profile generation totals, never the private worker checkpoint."""
    source = root / "CapitalSignal/spotlight/investors/checkpoint.json"
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Cannot build public investor profile status from {source}: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError("Investor profile checkpoint must be a JSON object")
    required = ("cached_investor_count", "generated_count", "failed_active_count", "changed_this_run")
    if any(not isinstance(data.get(key), int) or data[key] < 0 for key in required):
        raise RuntimeError("Investor profile checkpoint lacks valid public generation totals")
    public = {
        "schema_version": 1,
        "cached_investor_count": data["cached_investor_count"],
        "generated_count": data["generated_count"],
        "failed_active_count": data["failed_active_count"],
        "changed_this_run": data["changed_this_run"],
        "updated_at": data.get("updated_at"),
    }
    return (json.dumps(public, separators=(",", ":")) + chr(10)).encode("utf-8")


def audit(files: dict[str, Path]) -> None:
    forbidden_roots = ("scripts/", "tests/", ".github/", "CapitalSignal/validation/")
    forbidden_names = {"CNAME", "WORKER_BACKLOG.md", "archive_state.json.gz"}
    for relative, path in files.items():
        if relative.startswith(forbidden_roots) or Path(relative).name in forbidden_names:
            raise RuntimeError("Internal-only path entered public tree: " + relative)
        data = path.read_bytes()
        for label, pattern in SECRET_PATTERNS.items():
            if pattern.search(data):
                raise RuntimeError(f"Possible {label} in public output: {relative}")


def _portable_public_bytes(relative: str, source: Path) -> tuple[bytes, int]:
    """Make root-local HTML links work at both project and custom-domain roots."""
    data = source.read_bytes()
    if PurePosixPath(relative).suffix.lower() != ".html":
        return data, 0
    text = data.decode("utf-8")
    parent = PurePosixPath(relative).parent.as_posix()
    rewritten = 0

    def replace(match: re.Match[str]) -> str:
        nonlocal rewritten
        value = match.group("url")
        if value.startswith("//"):
            return match.group(0)
        parsed = urllib.parse.urlsplit(value)
        target = parsed.path.lstrip("/") or "."
        portable = posixpath.relpath(target, start=parent)
        if parsed.path.endswith("/") and not portable.endswith("/"):
            portable += "/"
        portable = urllib.parse.urlunsplit(("", "", portable, parsed.query, parsed.fragment))
        rewritten += 1
        return f"{match.group('prefix')}{match.group('quote')}{portable}{match.group('quote')}"

    rendered = ROOT_LOCAL_HTML_ATTR.sub(replace, text)
    return rendered.encode("utf-8"), rewritten


CASE_REDIRECT_PAGE = b"""<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Page not found | AIBank</title></head>
<body><main><h1>Page not found</h1><p><a href="/">AIBank home</a></p></main>
<script>
(async () => {
    const parts = location.pathname.split("/");
    const root = parts.findIndex(part => part.toLowerCase() === "capitalsignal");
    if (root !== 1 && (root !== 2 || parts[1] !== "aibank_public")) return;
    const base = parts.slice(0, root).join("/") + "/";
    const path = parts.slice(root).join("/");
    const response = await fetch(base + "public-page-routes.json");
    if (!response.ok) return;
    const routes = await response.json();
    const key = path.toLowerCase();
    if (!Object.hasOwn(routes, key)) return;
    const canonical = base + routes[key];
    if (canonical !== location.pathname) {
        location.replace(canonical + location.search + location.hash);
    }
})().catch(() => {});
</script></body></html>
"""


def _public_page_routes(files: dict[str, Path]) -> bytes:
    """Index only the staged Capital Signal HTML pages and omit ambiguous spellings."""
    routes: dict[str, str] = {}
    ambiguous: set[str] = set()
    for relative in sorted(files):
        if not relative.startswith("CapitalSignal/") or not relative.endswith(".html"):
            continue
        canonical = relative.removesuffix("index.html") if relative.endswith("/index.html") else relative
        for alias in {relative, canonical, canonical.rstrip("/")}:
            key = alias.lower()
            if routes.setdefault(key, canonical) != canonical:
                ambiguous.add(key)
    for key in ambiguous:
        del routes[key]
    return (json.dumps(routes, separators=(",", ":"), sort_keys=True) + "\n").encode("utf-8")


def stage(files: dict[str, Path], destination: Path, root: Path = ROOT) -> dict:
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True)
    entries = []
    total_bytes = 0
    rewritten_root_references = 0
    generated_files = dict(GENERATED_PUBLIC_FILES)
    generated_files["404.html"] = CASE_REDIRECT_PAGE
    generated_files["public-page-routes.json"] = _public_page_routes(files)
    generated_files["CapitalSignal/data/history/status.json"] = _public_history_status(root)
    generated_files["CapitalSignal/spotlight/investors/manifest.json"] = _public_profile_status(root)
    for relative, data in sorted(generated_files.items()):
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        total_bytes += len(data)
        entries.append({
            "path": relative, "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        })
    for relative, source in sorted(files.items()):
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        data, rewritten = _portable_public_bytes(relative, source)
        target.write_bytes(data)
        rewritten_root_references += rewritten
        total_bytes += len(data)
        entries.append({
            "path": relative, "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        })
    manifest = {
        "schema_version": 1, "file_count": len(entries),
        "total_bytes": total_bytes, "custom_domain_included": False,
        "raw_sec_archives_included": False,
        "portable_root_references_rewritten": rewritten_root_references,
        "files": entries,
    }
    if total_bytes >= PAGES_ARTIFACT_MAX_BYTES:
        raise RuntimeError(
            f"Refusing {total_bytes} public bytes; GitHub Pages artifact must be "
            f"under {PAGES_ARTIFACT_MAX_BYTES} bytes"
        )
    (destination / "public-site-inventory.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--stage-dir", type=Path, required=True)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    files = collect(args.root.resolve())
    audit(files)
    manifest = stage(files, args.stage_dir.resolve(), args.root.resolve())
    print(
        f"Staged {manifest['file_count']} explicitly allowlisted files "
        f"({manifest['total_bytes']} bytes)."
    )
    print("Excluded: CNAME, raw SEC archives, worker state, source, workflows, tests, and secrets.")


if __name__ == "__main__":
    main()
