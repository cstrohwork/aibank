import importlib.util
import json
import tempfile
import unittest
import urllib.error
import zipfile
from io import BytesIO
from pathlib import Path


MODULE_PATH = Path(__file__).parents[1] / "scripts" / "fetch_international_ownership_source.py"
SPEC = importlib.util.spec_from_file_location("international_source_fetch", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def xlsx_bytes() -> bytes:
    stream = BytesIO()
    with zipfile.ZipFile(stream, "w") as workbook:
        workbook.writestr("[Content_Types].xml", "<Types/>")
        workbook.writestr("xl/workbook.xml", "<workbook/>")
    return stream.getvalue()


class FakeHeaders:
    def __init__(self, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"):
        self.content_type = content_type

    def get_content_type(self):
        return self.content_type


class FakeResponse:
    def __init__(self, body, url=None):
        self._stream = BytesIO(body)
        self._url = url or MODULE.EAPF_2026_Q2_URL
        self.headers = FakeHeaders()

    def read(self, size=-1):
        return self._stream.read(size)

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeOpener:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error

    def open(self, request, timeout):
        if self.error:
            raise self.error
        return self.response


class FetchTests(unittest.TestCase):
    def test_rejects_non_allowlisted_url(self):
        with self.assertRaisesRegex(MODULE.AcquisitionError, "explicitly allowlisted"):
            MODULE.validate_url("https://www.eapf.org.uk/other.xlsx")

    def test_rejects_cross_host_redirect(self):
        handler = MODULE.ApprovedRedirectHandler()
        with self.assertRaisesRegex(MODULE.AcquisitionError, "approved HTTPS host"):
            handler.redirect_request(None, None, 302, "Found", {}, "https://example.com/file.xlsx")

    def test_success_is_atomic_and_records_checksum(self):
        body = xlsx_bytes()
        original = MODULE.urllib.request.build_opener
        MODULE.urllib.request.build_opener = lambda *args: FakeOpener(FakeResponse(body))
        try:
            with tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / "holding.xlsx"
                evidence = Path(tmp) / "evidence.json"
                result = MODULE.fetch(MODULE.EAPF_2026_Q2_URL, output, evidence)
                recorded = json.loads(evidence.read_text())
                self.assertEqual(output.read_bytes(), body)
                self.assertEqual(result["status"], "retrieved")
                self.assertEqual(recorded["sha256"], MODULE.hashlib.sha256(body).hexdigest())
                self.assertFalse(recorded["credentials_used"])
        finally:
            MODULE.urllib.request.build_opener = original

    def test_html_failure_writes_evidence_and_no_output(self):
        original = MODULE.urllib.request.build_opener
        MODULE.urllib.request.build_opener = lambda *args: FakeOpener(FakeResponse(b"<html>blocked</html>"))
        try:
            with tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / "holding.xlsx"
                evidence = Path(tmp) / "evidence.json"
                with self.assertRaisesRegex(MODULE.AcquisitionError, "HTML"):
                    MODULE.fetch(MODULE.EAPF_2026_Q2_URL, output, evidence)
                recorded = json.loads(evidence.read_text())
                self.assertEqual(recorded["status"], "failed")
                self.assertFalse(output.exists())
        finally:
            MODULE.urllib.request.build_opener = original

    def test_network_failure_writes_evidence(self):
        original = MODULE.urllib.request.build_opener
        MODULE.urllib.request.build_opener = lambda *args: FakeOpener(error=urllib.error.URLError("timeout"))
        try:
            with tempfile.TemporaryDirectory() as tmp:
                evidence = Path(tmp) / "evidence.json"
                with self.assertRaises(MODULE.AcquisitionError):
                    MODULE.fetch(MODULE.EAPF_2026_Q2_URL, Path(tmp) / "holding.xlsx", evidence)
                recorded = json.loads(evidence.read_text())
                self.assertEqual(recorded["error_type"], "URLError")
        finally:
            MODULE.urllib.request.build_opener = original


if __name__ == "__main__":
    unittest.main()
