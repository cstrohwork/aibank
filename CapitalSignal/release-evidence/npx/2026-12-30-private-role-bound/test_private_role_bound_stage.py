"""Synthetic transport + actual retained 45 assets and current template HTML.

No provider calls, real cookies, private identities or WAN. Reuses the already
validated actual byte set to test the new strict principal/role requirements.
"""
import copy
import datetime
import json
import os
import stat
import sys
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import private_role_bound_stage as h
import npx_initial_wan_gate as g
import npx_zero_traffic_stage_gate as s
import host_browser_gate as browser_gate

ROOT = Path(os.environ.get("NPX_ROLE_ASSETS_ROOT", "/dev/shm/npx-r54"))
INDEX = ROOT / "assets/serving-index.json"
RAW = g.pins(INDEX, ROOT / "assets")[1]
STATIC = {g.SITE + ("" if n == "research.html" else n): (ROOT / "static" / n).read_bytes()
          for n in g.STATIC}
STATIC[g.SITE + "range-release-pin.mjs"] = g.PIN
HTML = Path(os.environ.get("NPX_ROLE_ROOT_HTML", "/dev/shm/npx-r57/incumbent.html")).read_bytes()
HTML_SHA = g.sha(HTML)
ADMIN_COOKIE = "CF_Authorization=synthetic.admin.fixture"
NONADMIN_COOKIE = "CF_Authorization=synthetic.nonadmin.fixture"
TOKEN = "synthetic.control.fixture"
ADMIN = "synthetic-admin@example.invalid"
NONADMIN = "synthetic-not-admin@example.invalid"
PIN = g.sha(ADMIN.encode())
UID_A = "11111111-1111-4111-8111-111111111111"
UID_B = "22222222-2222-4222-8222-222222222222"
INC = "55555555-5555-4555-8555-555555555555"
CAND = "33333333-3333-4333-8333-333333333333"
DEP = "44444444-4444-4444-8444-444444444444"
CSP = "default-src 'none'; frame-ancestors 'none'"
SECRETS = (ADMIN_COOKIE, NONADMIN_COOKIE, TOKEN, ADMIN, NONADMIN, UID_A, UID_B, PIN)


def response(code, body=b"", headers=None):
    return g.Response(code, headers or {}, body, 2.0)


def identity(uid, email):
    return {"email": email, "user_uuid": uid, "account_id": h.ACCOUNT,
            "idp": {"private": "SYNTHETIC_UNNECESSARY_IDENTITY_DATA"}}


def forbidden(stage=False):
    headers = {"content-type":"text/plain; charset=utf-8",
               "cache-control":"private, no-store" if stage else "no-store",
               "x-content-type-options":"nosniff", "referrer-policy":"no-referrer"}
    if stage:
        headers.update({"x-frame-options":"DENY", "cross-origin-resource-policy":"same-origin",
                        "content-security-policy":CSP})
    return response(403, b"Forbidden", headers)


class Fake:
    def __init__(self, stage=False, mutation=None):
        self.stage, self.mutation = stage, mutation
        self.calls, self.provider, self.identity_reads = [], 0, 0

    def get(self, url, headers, limit):
        self.calls.append((url, set(headers)))
        if url.startswith(g.CF + "/"):
            self.provider += 1
            assert headers == {"Authorization":"Bearer " + TOKEN, "Accept":"application/json"}
            path = url[len(g.CF):]
            if path == "/deployments":
                versions = [{"version_id":INC,"percentage":100}]
                if self.stage:
                    versions.append({"version_id":CAND,"percentage":0})
                if self.mutation == "roster_drift" and self.provider >= 12:
                    versions = [{"version_id":CAND,"percentage":100}]
                item = {"deployments":[{"id":DEP,"versions":versions}]}
            elif path.startswith("/versions/"):
                item = {"id":path.split("/")[-1]}
            elif path == "/subdomain":
                item = {"enabled":False,"previews_enabled":False}
            else:
                raise AssertionError("unexpected provider read")
            return response(200, json.dumps({"success":True,"result":item}).encode())
        assert url.startswith(g.HOST + "/")
        assert "Authorization" not in headers
        path = url[len(g.HOST):]
        cookie = headers.get("Cookie")
        selector = headers.get(s.OVERRIDE)
        bad = cookie == NONADMIN_COOKIE
        good = cookie == ADMIN_COOKIE
        assert cookie is None or good or bad
        if path == h.IDENTITY:
            self.identity_reads += 1
            assert set(headers) == {"Cookie","Accept"} and headers["Accept"] == "application/json"
            assert selector is None and cookie
            assert limit == h.MAX_IDENTITY
            d = identity(UID_A, ADMIN) if good else identity(UID_B, NONADMIN)
            code, mime = 200, "application/json"
            if bad:
                if self.mutation == "same_uuid": d["user_uuid"] = UID_A
                if self.mutation == "same_email": d["email"] = ADMIN.upper()
                if self.mutation == "identity_302": code = 302
                if self.mutation == "bad_account": d["account_id"] = "fake-other-account"
                if self.mutation == "bad_uuid": d["user_uuid"] = "not-a-uuid"
                if self.mutation == "missing_email": del d["email"]
                if self.mutation == "wrong_mime": mime = "text/html"
                if self.mutation == "identity_changed_after" and self.identity_reads >= 4:
                    d["user_uuid"] = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
            if self.mutation == "wrong_admin" and good:
                d["email"] = "not-operator@example.invalid"
            return response(code, json.dumps(d).encode(), {"content-type":mime})
        if path == "/":
            assert not selector
            if good:
                b = HTML if self.mutation != "wrong_html" else b"wrong"
                return response(200, b, {"content-type":"text/html; charset=utf-8",
                                        "cache-control":"no-store","x-content-type-options":"nosniff"})
            if bad:
                if self.mutation == "root_302":
                    return response(302)
                if self.mutation == "nonadmin_root_200":
                    return response(200, HTML)
                return forbidden(False)
            raise AssertionError("unauthorized identity on root")
        if selector is None:
            if good: return response(404)
            return response(302, headers={"location":"https://" + g.ACCESS_HOST + "/login"})
        assert selector == 'aibank-dashboard="' + CAND + '"' and self.stage
        if bad:
            if self.mutation == "stage_302":
                return response(302, headers={"location":"https://" + g.ACCESS_HOST + "/login"})
            if self.mutation == "stage_wrong_denial_body":
                r = forbidden(True)
                r.data = b"Wrong role"
                return r
            if self.mutation == "stage_marker_leak":
                r = forbidden(True)
                r.headers[s.ID_HEADER] = CAND
                return r
            if self.mutation == "stage_denial_csp":
                r = forbidden(True); r.headers["content-security-policy"] = "default-src *"
                return r
            return forbidden(True)
        if not good:
            return response(302, headers={"location":"https://" + g.ACCESS_HOST + "/login"})
        out = {"cache-control":"private, no-store","x-content-type-options":"nosniff",
               "referrer-policy":"no-referrer",s.ID_HEADER:CAND}
        if path in STATIC:
            body = STATIC[path]
            name = path[len(g.SITE):] or "research.html"
            mime = g.STATIC[name][2] if name in g.STATIC else "application/javascript"
            out["content-type"] = mime
            if self.mutation == "wrong_stage_marker":
                out[s.ID_HEADER] = INC
            return response(200, body, out)
        assert path.startswith(g.API)
        name = path[len(g.API):]
        if name not in RAW:
            return response(404)
        if not headers.get("Range") or headers["Range"] == "bytes=0-":
            return response(416)
        a, b = map(int, headers["Range"][6:].split("-"))
        raw = RAW[name]
        if a >= len(raw) or b >= len(raw): return response(416)
        body = raw[a:b+1]
        out.update({"content-type":"application/octet-stream","content-range":f"bytes {a}-{b}/{len(raw)}",
                    "content-length":str(len(body)), "accept-ranges":"bytes"})
        return response(206, body, out)


class Tests(unittest.TestCase):
    def call(self, t, stage=False, **opts):
        o = dict(phase="stage" if stage else "incumbent", incumbent=INC,
                 candidate=CAND if stage else None, html_sha=HTML_SHA, admin=ADMIN_COOKIE,
                 nonadmin=NONADMIN_COOKIE, token=TOKEN, expected_admin_digest=PIN,
                 index_path=INDEX if stage else None, assets=ROOT/"assets" if stage else None,
                 env={})
        o.update(opts)
        r = h.readback(t, **o)
        dump = json.dumps(r)
        for value in SECRETS + ("SYNTHETIC_UNNECESSARY_IDENTITY_DATA",):
            self.assertNotIn(value, dump)
        self.assertFalse(r["production_writes"])
        self.assertFalse(r["canonical_admission"])
        self.assertFalse(r["actual_rollback_verified"])
        self.assertFalse(r["candidate_cpu_verified"])
        self.assertFalse(r["account_quota_verified"])
        return r

    def test_real_retained_bytes_incumbent_private_preflight(self):
        t = Fake()
        r = self.call(t)
        self.assertTrue(r["role_bound_readback_complete"])
        self.assertFalse(r["network_readback_complete"])
        self.assertTrue(r["provider_roster_readback_complete"])
        self.assertEqual(t.identity_reads, 4)
        self.assertEqual(t.provider, 6)
        self.assertTrue(r["role_proof"]["actual_identity_pair_unchanged_after"])

    def test_real_retained_asset_full_stage_plus_distinct_principals(self):
        t = Fake(stage=True)
        r = self.call(t, True)
        self.assertTrue(r["role_bound_readback_complete"], r.get("blocked_reason"))
        self.assertTrue(r["network_readback_complete"])
        self.assertTrue(r["existing_nonadmin_tested"])
        self.assertEqual(r["checks"]["range_exact"], 135)
        self.assertEqual(r["asset_count"], 45)
        self.assertEqual(r["data_plane_requests"], 338)
        self.assertEqual(t.identity_reads, 4)
        self.assertEqual(t.provider, 16)
        self.assertTrue(r["role_proof"]["exact_stage_admin_page_range_and_nonadmin_worker_403"])
        self.assertTrue(r["role_proof"]["actual_identity_pair_unchanged_after"])
        print("SYNTHETIC_STRICT_STAGE_RECEIPT " + json.dumps({
            "role_bound":r["role_bound_readback_complete"],"synthetic_provider_calls":t.provider,
            "synthetic_identity_calls":t.identity_reads,"stage_exact_ranges":r["checks"]["range_exact"],
            "retained_assets":r["asset_count"],"synthetic_stage_data_plane_calls":r["data_plane_requests"],
            "synthetic_total_calls":len(t.calls),"actual_network_requests":0}))

    def test_missing_or_same_credentials_never_touch_network(self):
        for opts in ({"nonadmin":""},{"admin":""},{"token":""},{"expected_admin_digest":""},
                     {"nonadmin":ADMIN_COOKIE},{"env":{"CI":"true"}},{"env":{"GITHUB_ACTIONS":"true"}},
                     {"candidate":CAND},{"incumbent":"bad"}):
            t = Fake()
            with self.subTest(opts=list(opts)):
                r = self.call(t, **opts)
                self.assertFalse(r["role_bound_readback_complete"])
                self.assertEqual(t.calls, [])

    def test_bad_identity_rejections_before_provider(self):
        for bad in ("same_uuid","same_email","identity_302","bad_account","bad_uuid",
                    "missing_email","wrong_mime","wrong_admin"):
            t = Fake(mutation=bad)
            with self.subTest(bad=bad):
                r = self.call(t)
                self.assertFalse(r["role_bound_readback_complete"])
                self.assertFalse(r["provider_roster_readback_complete"])
                self.assertEqual(t.provider, 0)
                self.assertLessEqual(len(t.calls), 2)

    def test_403_must_be_signed_distinct_role_not_access_redirect(self):
        for bad in ("root_302","nonadmin_root_200","wrong_html"):
            t = Fake(mutation=bad)
            with self.subTest(bad=bad):
                r = self.call(t)
                self.assertFalse(r["role_bound_readback_complete"])
                self.assertFalse(r["network_readback_complete"])
                self.assertEqual(t.provider, 0)

    def test_stage_rejects_access_redirect_denial_body_and_marker(self):
        for bad in ("stage_302","stage_wrong_denial_body","stage_marker_leak",
                    "wrong_stage_marker","stage_denial_csp"):
            t = Fake(stage=True, mutation=bad)
            with self.subTest(bad=bad):
                r = self.call(t, True)
                self.assertFalse(r["role_bound_readback_complete"])
                self.assertFalse(r["network_readback_complete"])
                self.assertLess(len(t.calls), 30)

    def test_identity_pair_rechecked_after_full_wan(self):
        t = Fake(stage=True, mutation="identity_changed_after")
        r = self.call(t, True)
        self.assertFalse(r["role_bound_readback_complete"])
        self.assertFalse(r["network_readback_complete"])
        self.assertEqual(r["blocked_reason"], "ACCESS_IDENTITY_PAIR_CHANGED")
        self.assertEqual(t.identity_reads, 4)

    def test_stage_roster_drift_rejected(self):
        t = Fake(stage=True, mutation="roster_drift")
        r = self.call(t, True)
        self.assertFalse(r["role_bound_readback_complete"])
        self.assertFalse(r["network_readback_complete"])

    def test_forged_partial_stage_receipt_fails(self):
        t = Fake(stage=True)
        def fake(*a):
            return {"network_readback_complete":True, "existing_nonadmin_tested":True,
                    "scope_accession":"0001903883-26-000002","index_sha256":g.INDEX,
                    "asset_count":45,"incumbent_html_sha256":HTML_SHA,"checks":{}}
        r = self.call(t, True, stage_check=fake)
        self.assertFalse(r["role_bound_readback_complete"])
        self.assertFalse(r["network_readback_complete"])
        self.assertEqual(r["blocked_reason"], "FULL_STAGE_COUNTS_INCOMPLETE")

    def test_browser_gate_refuses_old_or_incomplete_role_receipt(self):
        r = self.call(Fake(stage=True), True)
        self.assertEqual(browser_gate.verify_stage_receipt(r, INC, CAND, g.INDEX),
                         r["control_plane_before"])
        mutations = [
            ("role_bound_readback_complete", False), ("role_gate_schema", None),
            ("provider_roster_readback_complete", False), ("role_proof", {}),
            ("asset_count",44), ("finished_utc","2020-01-01T00:00:00+00:00"),
            ("rows_in_witness",204), ("existing_nonadmin_tested",False)]
        for k, v in mutations:
            q = copy.deepcopy(r)
            q[k] = v
            with self.subTest(k=k), self.assertRaises(g.GateError):
                browser_gate.verify_stage_receipt(q, INC, CAND, g.INDEX)
        q = copy.deepcopy(r)
        q["role_proof"]["exact_stage_admin_page_range_and_nonadmin_worker_403"] = False
        with self.assertRaises(g.GateError):
            browser_gate.verify_stage_receipt(q, INC, CAND, g.INDEX)
        q = copy.deepcopy(r)
        q["control_plane_after"]["preview_urls_enabled"] = True
        with self.assertRaises(g.GateError):
            browser_gate.verify_stage_receipt(q, INC, CAND, g.INDEX)

    def test_browser_private_entrypoint_rechecks_roles_and_never_inherits_secrets(self):
        r = self.call(Fake(stage=True), True)
        with tempfile.TemporaryDirectory() as d:
            stage = Path(d)/"stage.json"
            out = Path(d)/"browser.json"
            stage.write_text(json.dumps(r))
            env = {"NPX_EXISTING_ACCESS_COOKIE":ADMIN_COOKIE,
                   "NPX_EXISTING_NONADMIN_ACCESS_COOKIE":NONADMIN_COOKIE,
                   "NPX_EXISTING_ADMIN_EMAIL_SHA256":PIN,"CLOUDFLARE_API_TOKEN":TOKEN}
            argv = ["host_browser_gate.py","--private-operator-run","--index",str(INDEX),
                    "--assets",str(ROOT/"assets"),"--reader",str(ROOT/"unused.sqlite"),
                    "--chrome","unused","--stage-receipt",str(stage),"--incumbent",INC,
                    "--candidate",CAND,"--out",str(out)]
            t = Fake(stage=True)
            async def simulate_browser(*args):
                self.assertTrue(all(k not in os.environ for k in env))
                self.assertEqual(args[-1], ADMIN_COOKIE)
                return {"browser_simulated_for_entrypoint_test":True}
            with patch.dict(os.environ, env, clear=True), patch.object(sys,"argv",argv),                     patch.object(g,"Transport",return_value=t), patch.object(browser_gate,"run",simulate_browser):
                self.assertEqual(browser_gate.main(),0)
                self.assertTrue(all(k not in os.environ for k in env))
            self.assertEqual(t.identity_reads,4)
            self.assertEqual(stat.S_IMODE(out.stat().st_mode),0o600)
            receipt=json.loads(out.read_text())
            self.assertTrue(receipt["strict_distinct_access_principals_rechecked"])
            self.assertTrue(receipt["exact_nonadmin_worker_denials_rechecked"])
            for val in SECRETS:
                self.assertNotIn(val,out.read_text())
            # No actual chromium or hosted call occurred: fake transport and coroutine.
            self.assertTrue(receipt["browser_simulated_for_entrypoint_test"])

    def test_transport_budget_stops_before_excess_request(self):
        t = Fake()
        b = h.BoundedTransport(t)
        b.calls = 430
        with self.assertRaises(h.RoleGateError):
            b.get(g.HOST + "/", g.auth_headers(ADMIN_COOKIE), 100)
        self.assertEqual(t.calls, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
