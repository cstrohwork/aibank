#!/usr/bin/env python3
"""Private-operator, source-only refresh of the already reviewed N-PX witness.

No provider API, access sessions, deploy, upload, flags, archive writes or SEC calls.
An expected deployment source and version are operator-supplied pins, NOT verified
host evidence. This only prepares a synthetic dry-run directory. Run inside the
existing release window/lease; an independent operator must still read the actual
provider roster and authorize the exact newly built bytes before staging.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import tempfile
import urllib.request

API = "https://api.github.com/repos/cstrohwork/aibank"
RAW = "https://raw.githubusercontent.com/cstrohwork/aibank/"
ROOT = "CapitalSignal/data/history/"
RETAINED = "CapitalSignal/validation/npx-initial-20261228/"
PREPARE_SHA = "4f97e0253466e700ca683e659e767382a39bb1c39c468ec93f118baf45114d09"
PINS_SHA = "4873308d0e5113780b0e95ced6dc86ad94d130cb61dcda9143fc8796574db6bf"
WORKFLOW = "1c730b9caeb1af23187454851e72c3708f346e2b"
WORKER = "c8d92dafed9d74997cffae572f72a27a855eb76f"
TESTS = "b6dbeae3e3f1704f210e9766da6a019a607346c7"
ARCHIVE = ("a6befe973248102ef6a2bde4387dc21c71014d85", 17966898)
CATALOGUE = {
    "2026Q3.json.gz": ("73eacf256ae921977d798cf6f5b610474dfe0b73", 4834632),
    "2026Q1.json.gz": ("3d2b885cad982253163974c8dad1bcbdb10dd8a9", 5586521),
    "2026Q2.json.gz": ("b7d7f01de253e43b231a51bfb59b2122afd7511e", 5504888),
    "2026Q4.json.gz": ("463fc3bc0d311a6560155dd570dbe34d5202092e", 2701882),
}
# Actual previously verified deterministic prepare outputs, independent of the
# dashboard template. The source recheck refuses a forged receipt plus altered
# source, rather than treating receipt content as its own trust root.
FIXED_OUTPUTS = {
    "current-worker.mjs": (5040, "6e499e51858743427e94857488676e43f5e8004755c0767b85c09250a7e71f8c"),
    "hosted-preview-router.mjs": (3764, "ebf7ae7d6d550bf89097404a9d980b084382880766af39df54b54536730a83fe"),
    "instrument_stage_response.py": (1829, "2397213aa67978fd3aabb92efe724ab015e8057b5b6cf150c6c8b5c325e57c3b"),
    "original-candidate.mjs": (1320456, "4c51c1953f2704f1d8e4b8931742e84f8731f747d901b4ecf0ac4e8d8d967444"),
    "preview-candidate.mjs": (38960, "42990ffdf64c107f918b0458dcf7d0827e6879b8e7859aae716f146ad097d6eb"),
    "range-client.mjs": (18061, "b9a4f3d8d0d574de966e40ff9971a08485a43aff01a9177edc9dd1d1ff8bcac1"),
    "range-relay.mjs": (8122, "d56ff50434f2e04c98818067fee7050598681ec3e8846b21ac2615178fdb70fa"),
    "reader.sqlite": (831488, "d641989b8581a8b2f8400688ee4518236a9138f960a501c60179593eba6fa204"),
    "research.js": (19078, "f272ab5bb403844e0aa03c728a9723aa8aac559374eb33aeedb2d3a140e2c005"),
    "worker.mjs": (6134, "856fb5d89738caa585cb9b6864c841543325ac6534e037209cf03ef2f8a3fdbb"),
    "worker.test.mjs": (6307, "2d6d62ba2d765ef43ba1621fae5c284b4d6100409948e6c8716a14c23dcf9cd2"),
    "wrangler.dry-run.toml": (318, "8f980016381f6aa427014f3699a437b32bf388751507e30e52c3ea66d2fbe58f"),
}
COMMIT = re.compile(r"[0-9a-f]{40}\Z")
VERSION = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\Z")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class PublicGit:
    """Only exact public GitHub GETs; no proxies, redirects, session or token."""
    def __init__(self):
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def _read(self, url, cap, accept):
        req = urllib.request.Request(url, headers={
            "User-Agent": "CapitalSignal-NPX-isolated-source-pin",
            "Accept-Encoding": "identity", "Accept": accept})
        with self.opener.open(req, timeout=15) as res:
            require(res.status == 200 and res.geturl() == url, "unexpected Git transport")
            b = res.read(cap + 1)
        require(len(b) <= cap, "Git read bound exceeded")
        return b

    def head(self):
        return json.loads(self._read(API + "/git/ref/heads/main", 65536, "application/vnd.github+json"))

    def contents(self, commit, path):
        require(bool(COMMIT.fullmatch(commit)), "invalid exact commit")
        require(path in ("private-dashboard", ROOT.rstrip("/"), ROOT + "catalogue",
                         ".github/workflows/deploy-private-dashboard.yml"), "unknown metadata path")
        return json.loads(self._read(API + "/contents/" + path + "?ref=" + commit,
                                     250000, "application/vnd.github+json"))

    def raw(self, commit, path, cap):
        require(bool(COMMIT.fullmatch(commit)), "invalid raw commit")
        allowed = {"private-dashboard/worker.mjs", "private-dashboard/worker.test.mjs",
                   "private-dashboard/dashboard-template.mjs",
                   "CapitalSignal/corpgov/research.js", "CapitalSignal/corpgov/range-client.mjs",
                   "CapitalSignal/corpgov/hosted-preview-router.mjs",
                   "CapitalSignal/corpgov/range-relay.mjs", "scripts/instrument_stage_response.py"}
        require(path in allowed or bool(re.fullmatch(re.escape(RETAINED) +
                r"(?:npx-initial-release-candidate.mjs|reader.sqlite)\.gz\.part[0-9]{3}", path)),
                "unknown retained raw path")
        return self._read(RAW + commit + "/" + path, cap, "application/octet-stream")


def exact_head(git, expected):
    ref = git.head()
    require(ref.get("ref") == "refs/heads/main" and ref.get("object", {}).get("type") == "commit"
            and ref["object"].get("sha") == expected, "main moved: stop and re-pin, no stale candidate")


def files(rows, path):
    require(isinstance(rows, list), "expected Git directory: " + path)
    result = {}
    for row in rows:
        n = row.get("name", "")
        require(isinstance(n, str) and n and "/" not in n and n not in result
                and row.get("path") == path + "/" + n, "duplicate or malformed Git path")
        require(row.get("type") in ("file", "dir") and type(row.get("size")) is int
                and row["size"] >= 0 and bool(COMMIT.fullmatch(row.get("sha", ""))),
                "invalid Git metadata")
        result[n] = (row["sha"], row["size"], row["type"])
    return result


def exact_file(rows, name, expected):
    require(rows.get(name) == (*expected, "file"), "source review expired: " + name)


def resolve(git, expected_main, deployed_source, reported_incumbent):
    require(bool(COMMIT.fullmatch(expected_main)) and bool(COMMIT.fullmatch(deployed_source))
            and bool(VERSION.fullmatch(reported_incumbent)), "exact source and reported incumbent pins required")
    exact_head(git, expected_main)
    path = "private-dashboard"
    current = files(git.contents(expected_main, path), path)
    served = current if deployed_source == expected_main else files(git.contents(deployed_source, path), path)
    require(set(current) == {"worker.mjs", "worker.test.mjs", "dashboard-template.mjs"}
            and current == served, "deployed/current source mismatch or dashboard tree drift")
    exact_file(current, "worker.mjs", (WORKER, 5040))
    exact_file(current, "worker.test.mjs", (TESTS, 6307))
    template, n, kind = current["dashboard-template.mjs"]
    require(kind == "file" and 1000 <= n <= 200000, "template bound")
    path = ".github/workflows/deploy-private-dashboard.yml"
    for commit in dict.fromkeys((expected_main, deployed_source)):
        w = git.contents(commit, path)
        require(w.get("type") == "file" and w.get("path") == path and
                w.get("sha") == WORKFLOW and w.get("size") == 2455,
                "deployment workflow changed: renewed QA required")
    history = files(git.contents(expected_main, ROOT.rstrip("/")), ROOT.rstrip("/"))
    exact_file(history, "archive_state.json.gz", ARCHIVE)
    cat = files(git.contents(expected_main, ROOT + "catalogue"), ROOT + "catalogue")
    for fn, pin in CATALOGUE.items():
        exact_file(cat, fn, pin)
    exact_head(git, expected_main)
    return {
        "schema": 1, "main_commit": expected_main, "operator_reported_deployed_source": deployed_source,
        "operator_reported_incumbent": reported_incumbent, "provider_readback_verified": False,
        "template": {"git_blob": template, "bytes": n},
        "unchanged_worker": WORKER, "unchanged_test": TESTS, "unchanged_deploy_workflow": WORKFLOW,
        "archive": {"git_blob": ARCHIVE[0], "bytes": ARCHIVE[1]},
        "catalogue": {fn: {"git_blob": v[0], "bytes": v[1]} for fn, v in CATALOGUE.items()},
        "witness_origin": "a45fa24fabdbc12636e0802fade65882068ddcb1",
        "source_only": True, "compilation_verified": False, "host_acceptance": False,
        "independent_release_review": False, "production_writes": False, "canonical_admission": False,
        "required_next": "private operator: fresh actual incumbent roster/module/rollback, exclusive shared deploy lease, real distinct signed principals, capacity, exact build QA, A100/B0 protected WAN and rollback; no automatic upload"
    }


def locally_pinned(path, sha):
    b = path.read_bytes()
    require(digest(b) == sha, "retained helper or pins altered: " + path.name)
    return b


def exact_bytes(git, ref, path, pin, cap, cache=None, n=None, sha=None):
    def valid(data):
        return len(data) <= cap and (n is None or len(data) == n) and git_blob(data) == pin and (
            sha is None or digest(data) == sha)
    if cache is not None and cache.is_file() and not cache.is_symlink() and cache.stat().st_size <= cap:
        b = cache.read_bytes()
        if valid(b):
            return b
    b = git.raw(ref, path, cap)
    require(valid(b), "raw Git bytes do not match exact pin: " + path)
    return b


def check_output_bytes(source, template):
    require(source.is_dir() and not source.is_symlink(), "source directory unavailable")
    result = {}
    for name, (size, sha) in FIXED_OUTPUTS.items():
        f = source / name
        require(f.is_file() and not f.is_symlink() and f.stat().st_size == size,
                "prepared source size/type mismatch: " + name)
        b = f.read_bytes()
        require(len(b) == size and digest(b) == sha, "prepared source digest mismatch: " + name)
        result[name] = {"bytes": size, "sha256": sha}
    f = source / "dashboard-template.mjs"
    require(f.is_file() and not f.is_symlink() and f.stat().st_size == template["bytes"],
            "prepared template size/type mismatch")
    b = f.read_bytes()
    require(len(b) == template["bytes"] and git_blob(b) == template["git_blob"],
            "prepared template Git digest mismatch")
    result[f.name] = {"bytes": len(b), "sha256": digest(b)}
    return result


def verify_existing(git, main, deployed, incumbent, output):
    """Repeat the inexpensive current-source gate after compilation, before handoff.

    Does not verify provider roster, lease, compile output, or signed access.
    Never accepts self-reported source digests if actual bytes differ from pins.
    """
    plan = resolve(git, main, deployed, incumbent)
    receipt_path = output / "source-refresh-receipt.json"
    require(receipt_path.is_file() and not receipt_path.is_symlink() and receipt_path.stat().st_size < 65536,
            "source refresh receipt unavailable")
    receipt = json.loads(receipt_path.read_bytes())
    plan["source_receipt"] = check_output_bytes(output, plan["template"])
    plan["template"]["sha256"] = plan["source_receipt"]["dashboard-template.mjs"]["sha256"]
    require(receipt == plan, "source receipt does not match exact current bytes and source pins")
    exact_head(git, main)
    return plan


def build_source(git, main, deployed, incumbent, pins_path, prepare_path, output, cache=None):
    """Atomic source-only materialization; no stale result left on failed final pin."""
    require(__debug__, "optimized Python prohibited")
    require(not output.exists() and not output.is_symlink(), "output already exists")
    require(output.parent.is_dir(), "existing output parent required")
    plan = resolve(git, main, deployed, incumbent)
    pins = json.loads(locally_pinned(pins_path, PINS_SHA))
    prepare_bytes = locally_pinned(prepare_path, PREPARE_SHA)
    # The retained reviewed source/reader are unchanged. Only the exact incumbent
    # template pin and three source refs may change.
    with tempfile.TemporaryDirectory(prefix=".npx-source-", dir=output.parent) as stage:
        tmp = Path(stage)
        (tmp / "inputs").mkdir()
        (tmp / "parts").mkdir()
        for f in pins["files"]:
            name = Path(f["path"]).name
            if f["path"].startswith("private-dashboard/"):
                f["ref"] = main
                if name == "dashboard-template.mjs":
                    f["sha"] = plan["template"]["git_blob"]
            b = exact_bytes(git, f["ref"], f["path"], f["sha"], 200000,
                            cache / "inputs" / name if cache else None,
                            n=plan["template"]["bytes"] if name == "dashboard-template.mjs" else None)
            (tmp / "inputs" / name).write_bytes(b)
        for part in pins["parts"] + pins["reader_parts"]:
            name = part["name"]
            b = exact_bytes(git, pins["immutable_commit"], RETAINED + name, part["git_blob"], 65000,
                            cache / "parts" / name if cache else None, n=part["bytes"], sha=part["sha256"])
            (tmp / "parts" / name).write_bytes(b)
        plan["template"]["sha256"] = digest((tmp / "inputs/dashboard-template.mjs").read_bytes())
        path = tmp / "refreshed-pins.json"
        path.write_text(json.dumps(pins, indent=2) + "\n")
        helper = tmp / "prepare.py"
        helper.write_bytes(prepare_bytes)
        spec = importlib.util.spec_from_file_location("exact_retained_prepare", helper)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.main(path, tmp / "source", tmp)
        source = tmp / "source"
        plan["source_receipt"] = check_output_bytes(source, plan["template"])
        require(plan["source_receipt"]["dashboard-template.mjs"]["sha256"] == plan["template"]["sha256"],
                "reconstructed template drift")
        # A new main commit during reconstruction is a failed lease, even if the
        # changed files appear unrelated; no candidate is handed off.
        exact_head(git, main)
        (source / "source-refresh-receipt.json").write_text(json.dumps(plan, indent=2) + "\n")
        (source / "refreshed-pins.json").write_bytes(path.read_bytes())
        require(not output.exists() and not output.is_symlink(), "output race")
        source.chmod(0o700)
        os.rename(source, output)
    return plan


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--expected-main", required=True)
    p.add_argument("--deployed-source", required=True)
    p.add_argument("--reported-incumbent", required=True)
    p.add_argument("--retained-pins", type=Path)
    p.add_argument("--prepare", type=Path)
    p.add_argument("--verify-existing", action="store_true",
                   help="recheck exact prepared source and fresh main without rebuilding")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--cache-dir", type=Path)
    a = p.parse_args()
    # local path only; suppress verbose traceback for rejected pins
    if a.verify_existing:
        plan = verify_existing(PublicGit(), a.expected_main, a.deployed_source, a.reported_incumbent, a.output)
    else:
        require(a.retained_pins is not None and a.prepare is not None, "exact retained pins and helper required")
        plan = build_source(PublicGit(), a.expected_main, a.deployed_source, a.reported_incumbent,
                            a.retained_pins, a.prepare, a.output, a.cache_dir)
    print("NPX_SOURCE_REFRESH_RECEIPT " + json.dumps(plan, sort_keys=True))


if __name__ == "__main__":
    main()
