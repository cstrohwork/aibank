#!/usr/bin/env python3
"""Existing-Access private operator-only preflight / role-bound *read-only* stage.

No upload, deploy, rollback action, Access change, account creation, or new
credentials. The Cloudflare-managed same-host get-identity response is handled
only in process memory; email, UUID, identity JSON, credentials, and even
identity hashes never enter receipts or stdout. Use only already-existing
signed sessions, never a public runner. All inputs are operator-held.
"""
import argparse
import hmac
import json
import math
import os
from pathlib import Path
import re
import time

import npx_initial_wan_gate as g
import npx_zero_traffic_stage_gate as s

IDENTITY = "/cdn-cgi/access/get-identity"
# This is the existing authorized account from the prior exact Worker gate.
ACCOUNT = g.CF.split("/accounts/", 1)[1].split("/", 1)[0]
MAX_IDENTITY = 65536
DENIAL = b"Forbidden"
ROLE_RECEIPT_SCHEMA = 1
MAX_TOTAL_SECONDS = 260


class RoleGateError(g.GateError):
    pass


def require(x, label):
    # Labels are fixed categorical identifiers; never interpolate private data.
    if not x:
        raise RoleGateError(label)


class BoundedTransport:
    def __init__(self, transport):
        self.transport = transport
        self.start = time.monotonic()
        self.calls = 0

    def get(self, url, headers, limit):
        require(self.calls < 430 and time.monotonic() - self.start < MAX_TOTAL_SECONDS,
                "PRIVATE_READBACK_BUDGET_EXHAUSTED")
        self.calls += 1
        return self.transport.get(url, headers, limit)


def preconditions(phase, incumbent, candidate, html_sha, admin_cookie, nonadmin_cookie,
                  control_token, expected_admin_digest, *, env):
    require(not env.get("GITHUB_ACTIONS") and not env.get("CI"), "PRIVATE_EXECUTION_REQUIRED")
    require(phase in ("incumbent", "stage"), "INVALID_PHASE")
    require(bool(g.VERSION.fullmatch(incumbent or "")), "INVALID_INCUMBENT")
    require((phase == "incumbent" and not candidate) or
            (phase == "stage" and bool(g.VERSION.fullmatch(candidate or "")) and incumbent != candidate),
            "INVALID_CANDIDATE")
    require(bool(g.HEX.fullmatch(html_sha or "")), "INVALID_HTML_PIN")
    require(bool(g.HEX.fullmatch(expected_admin_digest or "")), "PRIVATE_ADMIN_ROLE_PIN_REQUIRED")
    require(isinstance(control_token, str) and 0 < len(control_token) <= 4096
            and "\r" not in control_token and "\n" not in control_token,
            "EXISTING_CONTROL_PLANE_READ_REQUIRED")
    try:
        g.auth_headers(admin_cookie)
        g.auth_headers(nonadmin_cookie)
    except g.GateError:
        raise RoleGateError("TWO_EXISTING_ACCESS_SESSIONS_REQUIRED") from None
    require(not hmac.compare_digest(admin_cookie, nonadmin_cookie), "SAME_COOKIE")


def identity(t, cookie):
    """Actual Access endpoint on the EXISTING host. Never follow Location."""
    r = t.get(g.HOST + IDENTITY, {**g.auth_headers(cookie), "Accept": "application/json"},
              MAX_IDENTITY)
    require(r.status == 200 and r.headers.get("content-type", "").split(";", 1)[0].lower()
            == "application/json" and s.ID_HEADER not in r.headers
            and "content-range" not in r.headers, "ACCESS_IDENTITY_UNAVAILABLE")
    try:
        d = json.loads(r.data)
        email = d["email"]
        uid = d["user_uuid"]
        account = d["account_id"]
    except (TypeError, KeyError, UnicodeError, ValueError):
        raise RoleGateError("ACCESS_IDENTITY_INVALID") from None
    # Match the existing Worker's lowercase-email hash for ASCII email.
    # A non-ASCII identity requires a separately reviewed proof, never guess.
    require(isinstance(email, str) and email.isascii() and 3 <= len(email) <= 320
            and re.fullmatch(r"[^\s@]+@[^\s@]+", email) is not None
            and isinstance(uid, str) and bool(g.VERSION.fullmatch(uid.lower()))
            and isinstance(account, str) and hmac.compare_digest(account, ACCOUNT),
            "ACCESS_IDENTITY_FIELDS_INVALID")
    return uid.lower(), email.lower()


def pair(t, admin, nonadmin, expected_admin_digest):
    a = identity(t, admin)
    b = identity(t, nonadmin)
    require(a[0] != b[0] and a[1] != b[1], "ACCESS_PRINCIPALS_NOT_DISTINCT")
    require(hmac.compare_digest(g.sha(a[1].encode()), expected_admin_digest),
            "ADMIN_IDENTITY_ROLE_MISMATCH")
    require(not hmac.compare_digest(g.sha(b[1].encode()), expected_admin_digest),
            "NONADMIN_IDENTITY_ROLE_MISMATCH")
    return a, b


def exact_forbidden(r, stage=False):
    require(r.status == 403 and r.data == DENIAL
            and r.headers.get("content-type", "").split(";", 1)[0].lower() == "text/plain"
            and "no-store" in r.headers.get("cache-control", "").lower()
            and r.headers.get("x-content-type-options", "").lower() == "nosniff"
            and r.headers.get("referrer-policy") == "no-referrer"
            and "content-range" not in r.headers and s.ID_HEADER not in r.headers
            and "access-control-allow-origin" not in r.headers, "EXACT_ROLE_DENIAL_NOT_OBSERVED")
    if stage:
        require("private" in r.headers.get("cache-control", "").lower()
                and r.headers.get("x-frame-options") == "DENY"
                and r.headers.get("cross-origin-resource-policy") == "same-origin"
                and "frame-ancestors 'none'" in r.headers.get("content-security-policy", ""),
                "EXACT_STAGE_DENIAL_SECURITY_NOT_OBSERVED")


def incumbent_root(t, admin, nonadmin, html_sha):
    r = t.get(g.HOST + "/", g.auth_headers(admin), 200000)
    require(r.status == 200 and r.headers.get("content-type", "").split(";", 1)[0].lower()
            == "text/html" and g.sha(r.data) == html_sha
            and "no-store" in r.headers.get("cache-control", "").lower()
            and r.headers.get("x-content-type-options", "").lower() == "nosniff"
            and s.ID_HEADER not in r.headers, "EXACT_ADMIN_INCUMBENT_ROOT_NOT_OBSERVED")
    exact_forbidden(t.get(g.HOST + "/", g.auth_headers(nonadmin), 8192))


def inactive(t, admin):
    for path in (g.SITE, g.API + "serving-index.json"):
        h = g.auth_headers(admin)
        if path.startswith(g.API):
            h["Range"] = "bytes=0-0"
        r = t.get(g.HOST + path, h, 16384)
        require(r.status == 404 and s.ID_HEADER not in r.headers
                and "content-range" not in r.headers, "INCUMBENT_ROUTE_NOT_INACTIVE")


def stage_roles(t, admin, nonadmin, candidate, index):
    selector = {s.OVERRIDE: 'aibank-dashboard="' + candidate + '"'}
    a = {**g.auth_headers(admin), **selector}
    b = {**g.auth_headers(nonadmin), **selector}
    n, digest, mime = g.STATIC["research.html"]
    root = t.get(g.HOST + g.SITE, a, n + 4096)
    require(root.status == 200 and len(root.data) == n and g.sha(root.data) == digest
            and root.headers.get(s.ID_HEADER) == candidate, "EXACT_STAGE_ADMIN_PAGE_NOT_OBSERVED")
    g.protected(root, mime, "private role preflight")
    raw = t.get(g.HOST + g.API + "serving-index.json", {**a, "Range": "bytes=0-0"}, 4096)
    require(raw.status == 206 and raw.data == index[:1]
            and raw.headers.get(s.ID_HEADER) == candidate
            and raw.headers.get("content-range") == f"bytes 0-0/{len(index)}"
            and raw.headers.get("content-length") == "1"
            and raw.headers.get("accept-ranges") == "bytes", "EXACT_STAGE_ADMIN_RANGE_NOT_OBSERVED")
    g.protected(raw, "application/octet-stream", "private role preflight")
    exact_forbidden(t.get(g.HOST + g.SITE, b, 16384), True)
    exact_forbidden(t.get(g.HOST + g.API + "serving-index.json",
                          {**b, "Range": "bytes=0-0"}, 16384), True)


def readback(t, phase, incumbent, candidate, html_sha, admin, nonadmin, token,
             expected_admin_digest, index_path=None, assets=None, *, env=None,
             stage_check=None):
    """Fail closed with a sanitized receipt. No real private identity leaves memory."""
    if env is None:
        env = os.environ
    if stage_check is None:
        stage_check = s.check
    started = time.monotonic()
    receipt = {
        "role_gate_schema": ROLE_RECEIPT_SCHEMA,
        "phase": phase if phase in ("incumbent", "stage") else "invalid",
        "started_utc": g.now(), "existing_host": g.HOST,
        "scope_accession": "0001903883-26-000002", "rows_in_witness": 205,
        "role_bound_readback_complete": False, "network_readback_complete": False,
        "provider_roster_readback_complete": False, "existing_nonadmin_tested": False,
        "actual_rollback_verified": False, "rollback_action_performed": False,
        "candidate_cpu_verified": False, "account_quota_verified": False,
        "independent_release_review_verified": False, "production_writes": False,
        "canonical_admission": False, "role_proof": {}
    }
    r = receipt["role_proof"]
    try:
        preconditions(phase, incumbent, candidate, html_sha, admin, nonadmin, token,
                      expected_admin_digest, env=env)
        t = BoundedTransport(t)
        if phase == "stage":
            require(index_path is not None and assets is not None, "EXACT_STAGE_ASSETS_REQUIRED")
            _, raws = g.pins(index_path, assets)
            index = raws["serving-index.json"]
        # Invalid/missing principals stop before any credentialed provider read.
        identities = pair(t, admin, nonadmin, expected_admin_digest)
        r["actual_cloudflare_same_host_identity_pair"] = True
        r["distinct_user_uuid_and_email"] = True
        r["admin_role_matches_operator_pin"] = True
        r["nonadmin_role_differs_from_operator_pin"] = True
        incumbent_root(t, admin, nonadmin, html_sha)
        r["exact_admin_incumbent_200_and_nonadmin_worker_403"] = True
        inactive(t, admin)
        r["default_npx_inactive"] = True
        before = (g.cf_current(t, token, incumbent) if phase == "incumbent" else
                  s.roster(t, token, incumbent, candidate, "stage"))
        if phase == "stage":
            stage_roles(t, admin, nonadmin, candidate, index)
            r["exact_stage_admin_page_range_and_nonadmin_worker_403"] = True
            out = stage_check(t, "stage", index_path, assets, incumbent, candidate,
                              admin, token, html_sha, nonadmin)
            require(out.get("network_readback_complete") is True
                    and out.get("existing_nonadmin_tested") is True
                    and out.get("scope_accession") == receipt["scope_accession"]
                    and out.get("index_sha256") == g.INDEX
                    and type(out.get("asset_count")) is int and out["asset_count"] == 45
                    and out.get("incumbent_html_sha256") == html_sha,
                    "FULL_STAGE_READBACK_BLOCKED")
            counts = out.get("checks", {})
            expected_counts = {"initial_anonymous_denials":2, "existing_nonadmin_denials":2,
                               "static_exact":5, "static_denials":5, "pin_exact":1, "pin_denial":1,
                               "range_exact":135, "asset_denials":45, "invalid_range_denials":135,
                               "unknown_asset_denials":1, "authorized_default_dashboard":2,
                               "default_inactive_routes_before":2, "default_inactive_routes_after":2}
            for k, v in expected_counts.items():
                require(type(counts.get(k)) is int and counts[k] == v, "FULL_STAGE_COUNTS_INCOMPLETE")
            require(before == out.get("control_plane_before") == out.get("control_plane_after"),
                    "STAGE_ROSTER_CHANGED")
            # Preserve only exact expected counts and bounded measured numbers.
            # Never propagate arbitrary return keys or diagnostic payloads.
            count = out.get("data_plane_requests")
            ms = out.get("data_plane_ms", {})
            require(type(count) is int and count == sum(expected_counts.values())
                    and isinstance(ms, dict) and
                    all(type(ms.get(k)) in (int, float) and math.isfinite(ms[k]) and
                        0 <= ms[k] <= 20000 for k in ("p95", "max"))
                    and ms["p95"] <= ms["max"], "STAGE_WALL_EVIDENCE_INVALID")
            receipt.update({"index_sha256":g.INDEX, "asset_count":45,
                            "incumbent_html_sha256":html_sha,
                            "checks":{k:counts[k] for k in expected_counts},
                            "data_plane_requests":count,
                            "data_plane_ms":{k:ms[k] for k in ("p95", "max")}})
        # Actual identity and authenticated root must still pass after WAN.
        require(pair(t, admin, nonadmin, expected_admin_digest) == identities,
                "ACCESS_IDENTITY_PAIR_CHANGED")
        incumbent_root(t, admin, nonadmin, html_sha)
        inactive(t, admin)
        if phase == "stage":
            stage_roles(t, admin, nonadmin, candidate, index)
        after = (g.cf_current(t, token, incumbent) if phase == "incumbent" else
                 s.roster(t, token, incumbent, candidate, "stage"))
        require(after == before, "PROVIDER_ROSTER_CHANGED")
        r["actual_identity_pair_unchanged_after"] = True
        r["exact_worker_role_denials_rechecked"] = True
        receipt["control_plane_before"] = before
        receipt["control_plane_after"] = after
        receipt["provider_roster_readback_complete"] = True
        receipt["existing_nonadmin_tested"] = True
        receipt["role_bound_readback_complete"] = True
        # Incumbent preflight does NOT satisfy the full stage/browser gate.
        receipt["network_readback_complete"] = phase == "stage"
    except RoleGateError as e:
        # Only this module's fixed categorical labels, never the remote body.
        receipt["blocked_reason"] = str(e)
    except Exception:
        # Prior gate exception messages may contain transport details.
        # Never propagate exception strings, identity, cookie or provider bodies.
        receipt["blocked_reason"] = "PRIVATE_ROLE_OR_STAGE_GATE_NOT_SATISFIED"
    finally:
        receipt["finished_utc"] = g.now()
        receipt["wall_seconds"] = round(time.monotonic() - started, 3)
    return receipt


def parse():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private-operator-run", action="store_true", required=True)
    p.add_argument("--phase", choices=("incumbent", "stage"), required=True)
    p.add_argument("--incumbent", required=True)
    p.add_argument("--candidate")
    p.add_argument("--incumbent-html-sha256", required=True)
    p.add_argument("--index", type=Path)
    p.add_argument("--assets", type=Path)
    p.add_argument("--out", type=Path, required=True)
    return p.parse_args()


def main():
    a = parse()
    # Do not read credentials in CI or on shared runners.
    if os.environ.get("GITHUB_ACTIONS") or os.environ.get("CI"):
        return 2
    # Existing credential values never supplied on CLI or written to disk.
    admin = os.environ.pop("NPX_EXISTING_ACCESS_COOKIE", "")
    nonadmin = os.environ.pop("NPX_EXISTING_NONADMIN_ACCESS_COOKIE", "")
    token = os.environ.pop("CLOUDFLARE_API_TOKEN", "")
    role_pin = os.environ.pop("NPX_EXISTING_ADMIN_EMAIL_SHA256", "")
    try:
        result = readback(g.Transport(), a.phase, a.incumbent, a.candidate,
                          a.incumbent_html_sha256, admin, nonadmin, token, role_pin,
                          a.index, a.assets, env=os.environ)
        fd = os.open(a.out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(result, f, indent=2)
            f.write("\n")
    except Exception:
        return 2
    return 0 if result["role_bound_readback_complete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
