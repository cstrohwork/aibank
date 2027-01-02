from concurrent.futures import ThreadPoolExecutor
from datetime import date
import hashlib
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

try:
    from ownership_store import candidate_digest, load_filing, open_store
    from read_ownership_shadow import read_page
    from probe_ownership_reader import probe_selection
    from serve_ownership_shadow import make_server
    from switch_ownership_checkpoint import switch_checkpoint
except ModuleNotFoundError as error:
    if error.name != "duckdb":
        raise
    raise unittest.SkipTest("DuckDB is required for shadow HTTP reads") from error


class OwnershipShadowHTTPTests(unittest.TestCase):
    def test_http_reader_bounds_connection_io(self):
        configured_timeouts = []
        setup = BaseHTTPRequestHandler.setup

        def observe_connection(handler):
            setup(handler)
            configured_timeouts.append(handler.connection.gettimeout())

        with make_server(Path("unused.duckdb"), {"a" * 64}) as server:
            connection = HTTPConnection(*server.server_address, timeout=3)
            try:
                with patch.object(BaseHTTPRequestHandler, "setup", observe_connection):
                    connection.request("GET", "/unknown")
                    server.handle_request()
                    self.assertEqual(connection.getresponse().status, 404)
            finally:
                connection.close()

        self.assertEqual(configured_timeouts, [5.0])

    def test_approved_switch_rejects_old_cursor_and_restores_original_page(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            active = root / "active.duckdb"
            prior, candidate, unapproved = [root / f"{n}.duckdb" for n in ("prior", "candidate", "unapproved")]
            digests = []
            for index, path in enumerate((prior, candidate, unapproved), 1):
                with open_store(path) as db:
                    for n in range(1, 3):
                        load_filing(db, {
                            "accession": f"{n:010}-26-000001", "manager_cik": str(n), "form": "13F-HR",
                            "report_date": "2026-09-30", "filing_date": "2026-10-05",
                            "source": f"https://www.sec.gov/Archives/edgar/data/{n}/{n:010}-26-000001.txt",
                            "holdings": [{"cusip": "49271V100", "shares": index, "value_usd": 10}],
                        }, str(index))
                digests.append(hashlib.sha256(path.read_bytes()).hexdigest())
            active.symlink_to(prior)
            with make_server(active, frozenset(digests[:2]), memory_mb=64, threads=1) as server:
                def request(fields=None, host=None):
                    query = {"lane": "firm", "period": "2026-09-30", "cusip": "49271V100", "limit": 1}
                    query.update(fields or {})
                    connection = HTTPConnection(*server.server_address, timeout=5)
                    try:
                        connection.request("GET", "/ownership/v1/positions?" + urlencode(query),
                                           headers={"Host": host} if host else {})
                        response = connection.getresponse()
                        return response.status, json.loads(response.read())
                    finally:
                        connection.close()

                def readiness(path="/ownership/v1/ready", host=None):
                    connection = HTTPConnection(*server.server_address, timeout=5)
                    try:
                        connection.request("GET", path, headers={"Host": host} if host else {})
                        response = connection.getresponse()
                        self.assertEqual(response.getheader("Cache-Control"), "no-store")
                        return response.status, json.loads(response.read())
                    finally:
                        connection.close()

                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    settings = []

                    def measured_read(db, *args, **kwargs):
                        settings.append(db.execute(
                            "SELECT current_setting('memory_limit'), current_setting('threads')"
                        ).fetchone())
                        return read_page(db, *args, **kwargs)

                    self.assertEqual(readiness(), (200, {"status": "ready", "database_sha256": digests[0]}))
                    self.assertEqual(readiness("/ownership/v1/ready?lane=firm")[0], 400)
                    self.assertEqual(readiness(host="example.org")[0], 403)
                    with patch("serve_ownership_shadow.read_page", side_effect=measured_read):
                        code, page = request()
                    self.assertEqual(settings, [("61.0 MiB", 1)])
                    self.assertEqual(code, 200)
                    self.assertEqual(request({"cursor": page["next"]})[0], 400)
                    pinned = {"cursor": page["next"], "database_sha256": digests[0]}
                    self.assertEqual(request(pinned)[0], 200)
                    connection = HTTPConnection(*server.server_address, timeout=5)
                    try:
                        self.assertEqual(probe_selection(
                            connection, digests[0], date(2026, 9, 30), "firm", "49271V100", limit=1
                        ), 2)
                    finally:
                        connection.close()

                    reading_prior = Event()
                    continue_read = Event()

                    def paused_page(*args, **kwargs):
                        reading_prior.set()
                        if not continue_read.wait(timeout=5):
                            raise RuntimeError("timed out waiting for the checkpoint switch")
                        return read_page(*args, **kwargs)

                    with patch("serve_ownership_shadow.read_page", side_effect=paused_page):
                        with ThreadPoolExecutor(max_workers=1) as pool:
                            in_flight = pool.submit(request, pinned)
                            try:
                                self.assertTrue(reading_prior.wait(timeout=5))
                                switch_checkpoint(active, candidate, *digests[:2])
                            finally:
                                continue_read.set()
                            code, previous_page = in_flight.result(timeout=5)
                    self.assertEqual(code, 200)
                    self.assertEqual(previous_page["database_sha256"], digests[0])
                    self.assertEqual(previous_page["positions"][0]["quantity"], "1.000000000000")
                    self.assertEqual(request(pinned)[0], 409)
                    self.assertEqual(readiness(), (200, {"status": "ready", "database_sha256": digests[1]}))
                    self.assertEqual(request()[1]["positions"][0]["quantity"], "2.000000000000")
                    switch_checkpoint(active, prior, digests[1], digests[0])
                    self.assertEqual(readiness(), (200, {"status": "ready", "database_sha256": digests[0]}))
                    self.assertEqual(request(), (200, page))
                    def digest_with_pending_wal(db):
                        wal = prior.with_suffix(".duckdb.wal")
                        wal.touch()
                        try:
                            return candidate_digest(db)
                        finally:
                            wal.unlink()

                    with patch("serve_ownership_shadow.candidate_digest", side_effect=digest_with_pending_wal):
                        self.assertEqual(request(), (503, {"error": "ownership checkpoint unavailable"}))
                        self.assertEqual(readiness()[0], 503)
                    self.assertEqual(request(), (200, page))
                    switch_checkpoint(active, unapproved, digests[0], digests[2])
                    self.assertEqual(request()[0], 503)
                    self.assertEqual(request(host="example.org")[0], 403)
                    self.assertEqual(readiness()[0], 503)
                finally:
                    server.shutdown()
                    thread.join()
