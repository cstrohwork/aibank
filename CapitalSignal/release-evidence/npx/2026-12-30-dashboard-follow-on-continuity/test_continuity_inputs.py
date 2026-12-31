"""Negative exact-byte tests for the read-only historical continuity replay."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

import replay_dashboard_continuity as r

class TestPinnedInputs(unittest.TestCase):
    # Explicit test fixture path: locally acquired immutable public inputs.
    base=Path(os.environ["NPX_CONTINUITY_FIXTURE"])

    def changed(self,relative):
        with tempfile.TemporaryDirectory(prefix="npx-continuity-negative-") as t:
            d=Path(t)
            for x in ("inputs","parts","prior"):
                shutil.copytree(self.base/x,d/x)
            for x in ("prepare.py","retained-pins.json","deploy-private-dashboard.yml"):
                shutil.copyfile(self.base/x,d/x)
            p=d/relative
            raw=p.read_bytes()
            p.write_bytes(bytes([raw[0]^1])+raw[1:])
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaises((ValueError,AssertionError)):
                r.main(d)

    def test_wrong_current_template(self):self.changed("inputs/dashboard-template.mjs")
    def test_wrong_prior_template(self):self.changed("prior/dashboard-template.mjs")
    def test_wrong_legacy_worker(self):self.changed("inputs/worker.mjs")
    def test_wrong_workflow(self):self.changed("deploy-private-dashboard.yml")
    def test_wrong_prepare(self):self.changed("prepare.py")
    def test_wrong_retained_pins(self):self.changed("retained-pins.json")
    def test_wrong_immutable_part(self):self.changed("parts/npx-initial-release-candidate.mjs.gz.part000")
    def test_wrong_reader_part(self):self.changed("parts/reader.sqlite.gz.part000")

if __name__=="__main__":unittest.main()
