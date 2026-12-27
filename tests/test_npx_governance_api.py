import csv,io,json,pathlib,sys,threading,unittest,urllib.error,urllib.request
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import npx_governance_api as api
# Import the module rather than a TestCase into this module's discovery namespace.
import test_npx_governance_read_model as fixtures

class PreviewApiTest(unittest.TestCase):
    def setUp(self):
        self.case=fixtures.ReadModelTest()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.server=api.create_server(self.case.models,pathlib.Path(__file__).resolve().parents[1]/"CapitalSignal"/"corpgov")
        self.addCleanup(self.server.server_close)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.server.shutdown)
        self.base=f"http://127.0.0.1:{self.server.server_port}"
    def get(self,path):
        with urllib.request.urlopen(self.base+path,timeout=5) as r:
            return r.status,r.read(),r.headers
    def test_scoped_api_and_ui(self):
        status,data,_=self.get("/api/npx/v1/query?kind=security&period=2026-06-30&security=cusip:67066G104&limit=1&offset=1")
        self.assertEqual(status,200);j=json.loads(data)
        self.assertEqual(j["total_observed_rows"],2);self.assertEqual(j["rows"][0]["against_management_rate"],1.)
        self.assertEqual(j["partitions_available"],3)
        status,data,headers=self.get("/")
        self.assertEqual(status,200);self.assertIn(b"Institutional voting research",data);self.assertIn("default-src",headers["Content-Security-Policy"])
        self.assertEqual(self.get("/CapitalSignal/corpgov/research.js")[0],200)
    def test_search_and_filing_disposition(self):
        status,data,_=self.get("/api/npx/v1/search?kind=investor&q=Filer")
        self.assertEqual(status,200)
        self.assertEqual(len(json.loads(data)["rows"]),3)
        status,data,_=self.get("/api/npx/v1/query?kind=filings&period=2026-06-30&investor=cik:0000000003")
        self.assertEqual(status,200)
        self.assertEqual(json.loads(data)["total_observed_rows"],2)
    def test_complete_filtered_export_provenance_and_formula_guard(self):
        status,body,headers=self.get("/api/npx/v1/export.csv?kind=proposals&period=2026-06-30&security=cusip:67066G104")
        rows=list(csv.DictReader(io.StringIO(body.decode())))
        self.assertEqual(status,200)
        self.assertEqual(len(rows),2)
        self.assertEqual(headers["Content-Disposition"],'attachment; filename="npx-filtered.csv"')
        self.assertTrue(all(r["_partitions_available"]=="3" and r["_partitions_required"]=="64" and r["source_url"].startswith("https://www.sec.gov/") for r in rows))
        self.assertEqual(api.csv_cell("  =CMD()"),"'  =CMD()")
        self.assertEqual(api.csv_cell("\tdata"),"'\tdata")
        self.assertEqual(api.csv_cell(-1),-1)
        with self.assertRaises(urllib.error.HTTPError) as e:self.get("/api/npx/v1/export.csv?kind=proposals&period=2026-06-30&security=cusip:67066G104&offset=1")
        self.assertEqual(e.exception.code,400)
    def test_invalid_query_and_read_only(self):
        for path in ["/api/npx/v1/query?kind=security&period=2026-06-30",
                     "/api/npx/v1/query?kind=security&kind=topic&period=2026-06-30&security=cusip:67066G104",
                     "/api/npx/v1/query?kind=security&period=2026-06-30&security=cusip:67066G104&limit=1001"]:
            with self.assertRaises(urllib.error.HTTPError) as r:self.get(path)
            self.assertEqual(r.exception.code,400)
        with self.assertRaises(urllib.error.HTTPError) as r:
            urllib.request.urlopen(urllib.request.Request(self.base+"/api/npx/v1/query",method="POST"),timeout=5)
        self.assertEqual(r.exception.code,405)
        with self.assertRaises(urllib.error.HTTPError) as r:self.get("/../../scripts/npx_voting.py")
        self.assertEqual(r.exception.code,404)
if __name__=="__main__":unittest.main()
