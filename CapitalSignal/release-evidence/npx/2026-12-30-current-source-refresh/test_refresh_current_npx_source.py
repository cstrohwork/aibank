"""Tests do not authenticate, contact provider, write Git, or deploy.
The optional exact readback replay uses locally saved public GitHub metadata
and the actual previously read immutable parts; network is disabled in Replay.
"""
import copy
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

import refresh_current_npx_source as g

M = "bc71b3c8415371b88df1fe282bdbd19b1ab77024"
P = "c9002a69844007a3233235ab9616fae138084226"
V = "9d383f98-d8c7-47fe-a04d-5227ca08ad80"


def entry(path, pin, size, kind="file"):
    return {"path": path, "name": path.rsplit("/", 1)[-1], "sha": pin, "size": size, "type": kind}


def fixtures():
    dashboard = [
        entry("private-dashboard/worker.mjs", g.WORKER, 5040),
        entry("private-dashboard/worker.test.mjs", g.TESTS, 6307),
        entry("private-dashboard/dashboard-template.mjs", "50e90d27d0da50f352ee3bada403aa77f8dad20a", 80021)]
    workflow = entry(".github/workflows/deploy-private-dashboard.yml", g.WORKFLOW, 2455)
    current = {
        "dashboard": dashboard, "workflow": workflow,
        "history": [entry(g.ROOT + "archive_state.json.gz", *g.ARCHIVE)],
        "catalogue": [entry(g.ROOT + "catalogue/" + n, *v) for n, v in g.CATALOGUE.items()]}
    return {"head": {"ref": "refs/heads/main", "object": {"type": "commit", "sha": M}},
            "current": current, "prior": copy.deepcopy(current)}


class Replay:
    def __init__(self, data):
        self.data = copy.deepcopy(data)
        self.head_reads = 0
        self.raw_reads = 0
        self.move_at = 0
        self.requests = []

    def head(self):
        self.head_reads += 1
        r = copy.deepcopy(self.data["head"])
        if self.move_at and self.head_reads >= self.move_at:
            r["object"]["sha"] = "0" * 40
        return r

    def contents(self, commit, path):
        key = { "private-dashboard": "dashboard", g.ROOT.rstrip("/"): "history",
                g.ROOT + "catalogue": "catalogue",
                ".github/workflows/deploy-private-dashboard.yml": "workflow"}[path]
        self.requests.append((commit, path))
        return copy.deepcopy(self.data["current" if commit == M else "prior"][key])

    def raw(self, *args):
        self.raw_reads += 1
        raise AssertionError("unexpected Git network read")


class PinTests(unittest.TestCase):
    def make(self):
        return Replay(fixtures())

    def test_fresh_current_source_plan(self):
        r = self.make()
        p = g.resolve(r, M, M, V)
        self.assertEqual(p["template"]["git_blob"], "50e90d27d0da50f352ee3bada403aa77f8dad20a")
        self.assertEqual(r.head_reads, 2)
        self.assertEqual(r.raw_reads, 0)
        self.assertTrue(p["source_only"])
        for k in ("host_acceptance", "canonical_admission", "production_writes",
                  "independent_release_review", "provider_readback_verified", "compilation_verified"):
            self.assertIs(p[k], False)

    def test_same_dashboard_across_different_source_commits(self):
        r = self.make()
        p = g.resolve(r, M, P, V)
        self.assertEqual(p["operator_reported_deployed_source"], P)
        self.assertEqual(sum(path == "private-dashboard" for _, path in r.requests), 2)

    def test_changed_deployed_template_stops(self):
        r = self.make()
        r.data["prior"]["dashboard"][2]["sha"] = "1" * 40
        with self.assertRaisesRegex(ValueError, "deployed/current source mismatch"):
            g.resolve(r, M, P, V)

    def test_auth_test_workflow_drift(self):
        for i in (0, 1):
            r = self.make()
            r.data["current"]["dashboard"][i]["sha"] = "1" * 40
            with self.subTest(i=i), self.assertRaisesRegex(ValueError, "source review expired"):
                g.resolve(r, M, M, V)
        r = self.make()
        r.data["current"]["workflow"]["sha"] = "1" * 40
        with self.assertRaisesRegex(ValueError, "deployment workflow changed"):
            g.resolve(r, M, M, V)

    def test_archive_and_each_calendar_quarter_stop(self):
        for key, idx in [("history", 0)] + [("catalogue", i) for i in range(4)]:
            r = self.make()
            r.data["current"][key][idx]["sha"] = "1" * 40
            with self.subTest(key=key, idx=idx), self.assertRaisesRegex(ValueError, "source review expired"):
                g.resolve(r, M, M, V)

    def test_unexpected_or_duplicate_tree_entries(self):
        for extra in (entry("private-dashboard/extra.mjs", "1"*40, 2),
                      fixtures()["current"]["dashboard"][0]):
            r = self.make()
            r.data["current"]["dashboard"].append(extra)
            with self.subTest(extra=extra["name"]), self.assertRaises(ValueError):
                g.resolve(r, M, M, V)

    def test_moved_head_start_and_end(self):
        for i in (1, 2):
            r = self.make()
            r.move_at = i
            with self.subTest(i=i), self.assertRaisesRegex(ValueError, "main moved"):
                g.resolve(r, M, M, V)

    def test_wrong_ref_and_invalid_commit_before_transport(self):
        r = self.make()
        r.data["head"]["ref"] = "refs/heads/other"
        with self.assertRaisesRegex(ValueError, "main moved"):
            g.resolve(r, M, M, V)
        r = self.make()
        with self.assertRaisesRegex(ValueError, "exact source"):
            g.resolve(r, "main", M, V)
        self.assertEqual(r.head_reads, 0)

    def test_wrong_cached_bytes_never_admitted(self):
        with tempfile.TemporaryDirectory() as d:
            cache = Path(d) / "x"
            cache.write_bytes(b"wrong")
            r = self.make()
            with self.assertRaisesRegex(AssertionError, "unexpected Git network read"):
                g.exact_bytes(r, M, "x", g.git_blob(b"right"), 10, cache, 5)
            self.assertEqual(r.raw_reads, 1)
            cache.write_bytes(b"right")
            self.assertEqual(g.exact_bytes(r, M, "x", g.git_blob(b"right"), 10, cache, 5), b"right")


@unittest.skipUnless(os.environ.get("NPX_EXACT_READBACK_REPLAY"), "requires actual retained readback")
class ExactReadbackTests(unittest.TestCase):
    def setUp(self):
        self.cache = Path(os.environ["NPX_EXACT_READBACK_REPLAY"])
        self.data = json.loads((self.cache / "fixture.json").read_text())

    def execute(self, r, path):
        with contextlib.redirect_stdout(io.StringIO()):
            return g.build_source(r, M, M, V, self.cache / "retained-pins.json",
                                  self.cache / "prepare.py", path, cache=self.cache)

    def test_exact_current_template_and_reader_full_reconstruction(self):
        r = Replay(self.data)
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "source"
            p = self.execute(r, out)
            self.assertEqual(r.raw_reads, 0)
            self.assertEqual(r.head_reads, 3)
            self.assertEqual(p["template"]["sha256"], "50e26a86d2b9d3573f0f71aa4b3ec2c1cb4d80dec8fbb504a899bee65f406bb2")
            self.assertEqual(p["source_receipt"]["reader.sqlite"]["sha256"], "d641989b8581a8b2f8400688ee4518236a9138f960a501c60179593eba6fa204")
            self.assertEqual(p["source_receipt"]["worker.mjs"]["sha256"], "856fb5d89738caa585cb9b6864c841543325ac6534e037209cf03ef2f8a3fdbb")
            self.assertEqual(p["source_receipt"]["original-candidate.mjs"]["sha256"], "4c51c1953f2704f1d8e4b8931742e84f8731f747d901b4ecf0ac4e8d8d967444")
            self.assertTrue((out / "source-refresh-receipt.json").is_file())
            self.assertIn('synthetic-dry-run-only', (out / "wrangler.dry-run.toml").read_text())
            self.assertFalse(p["provider_readback_verified"])
            print("NPX_REAL_SOURCE_REPLAY " + json.dumps(p, sort_keys=True))

    def test_final_head_race_after_actual_reconstruction_leaves_no_source(self):
        r = Replay(self.data)
        r.move_at = 3
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "source"
            with self.assertRaisesRegex(ValueError, "main moved"):
                self.execute(r, out)
            self.assertFalse(out.exists())
            self.assertEqual(list(Path(d).iterdir()), [])
            self.assertEqual(r.raw_reads, 0)

    def test_postcompile_source_recheck_and_forged_receipt(self):
        r = Replay(self.data)
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "source"
            p = self.execute(r, out)
            r2 = Replay(self.data)
            self.assertEqual(g.verify_existing(r2, M, M, V, out), p)
            self.assertEqual(r2.raw_reads, 0)
            self.assertEqual(r2.head_reads, 3)
            # A modified file plus a matching forged receipt is not a trust root.
            file = out / "worker.mjs"
            b = file.read_bytes()
            bad = b[:-1] + bytes([b[-1] ^ 1])
            file.write_bytes(bad)
            p["source_receipt"]["worker.mjs"]["sha256"] = g.digest(bad)
            (out / "source-refresh-receipt.json").write_text(json.dumps(p))
            with self.assertRaisesRegex(ValueError, "prepared source digest mismatch"):
                g.verify_existing(Replay(self.data), M, M, V, out)

    def test_postcompile_template_and_fresh_head_guard(self):
        r = Replay(self.data)
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "source"
            self.execute(r, out)
            r2 = Replay(self.data)
            r2.move_at = 3
            with self.assertRaisesRegex(ValueError, "main moved"):
                g.verify_existing(r2, M, M, V, out)
            f = out / "dashboard-template.mjs"
            b = f.read_bytes()
            f.write_bytes(b[:-1] + bytes([b[-1] ^ 1]))
            with self.assertRaisesRegex(ValueError, "prepared template Git digest mismatch"):
                g.verify_existing(Replay(self.data), M, M, V, out)

    def test_tampered_prepare_or_pins_refused(self):
        for file in ("prepare.py", "retained-pins.json"):
            r = Replay(self.data)
            with tempfile.TemporaryDirectory() as d:
                out = Path(d) / "source"
                tmp = Path(d) / file
                tmp.write_bytes((self.cache / file).read_bytes() + b"# tamper")
                with self.assertRaisesRegex(ValueError, "retained helper or pins altered"):
                    g.build_source(r, M, M, V,
                                   tmp if file.endswith(".json") else self.cache / "retained-pins.json",
                                   tmp if file.endswith(".py") else self.cache / "prepare.py",
                                   out, self.cache)
                self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
