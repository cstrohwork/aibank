"""Loopback Chromium against reconstructed, exact pinned N-PX assets.
Local only. No actual hosting/entitlement, WAN or production claim.
"""
import argparse,asyncio,csv,hashlib,io,json,os,re,sqlite3,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from contextlib import closing
SITE="/CapitalSignal/corpgov/"
API="/api/npx/v1/asset/"
PIN="174d77d9dced5bb678b6e21375e8babae67131710c6e844994ca959d907a1827"
INV="cik:0001903883"
def digest(b):return hashlib.sha256(b).hexdigest()
def server(assets,static):
    raw=(assets/"serving-index.json").read_bytes();assert digest(raw)==PIN
    index=json.loads(raw);names={a["name"]:a for r in index["routes"] for a in r["assets"]}
    names.update({a["name"]:a for a in index["search"]["assets"]});names["serving-index.json"]={"bytes":len(raw),"sha256":PIN}
    assert len(names)==45
    for name,a in names.items():
        b=(assets/name).read_bytes();assert len(b)==a["bytes"] and digest(b)==a["sha256"]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send(self,status,b,mime,headers={}):
            self.send_response(status);self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(b)))
            self.send_header("Cache-Control","no-store")
            for k,v in headers.items():self.send_header(k,v)
            self.end_headers();self.wfile.write(b)
        def do_GET(self):
            path=self.path
            if path.startswith(API) and path[len(API):] in names:
                b=(assets/path[len(API):]).read_bytes();m=re.fullmatch(r"bytes=(\d+)-(\d+)",self.headers.get("Range",""))
                if not m:return self.send(416,b"","text/plain")
                lo,hi=map(int,m.groups())
                if not 0<=lo<=hi<len(b):return self.send(416,b"","text/plain")
                return self.send(206,b[lo:hi+1],"application/octet-stream",{"Content-Range":f"bytes {lo}-{hi}/{len(b)}","Accept-Ranges":"bytes"})
            if path.startswith(SITE):
                n=path[len(SITE):] or "research.html"
                if n=="range-release-pin.mjs":return self.send(200,f'export const RELEASE_PIN={{sha256:"{PIN}",bytes:{len(raw)}}};'.encode(),"application/javascript")
                types={"research.html":"text/html","research.js":"application/javascript","range-client.mjs":"application/javascript","research.css":"text/css","opposition.css":"text/css"}
                if n in types:return self.send(200,(static/n).read_bytes(),types[n])
            self.send(404,b"","text/plain")
    return ThreadingHTTPServer(("127.0.0.1",0),Handler)
def verify_csv(text,expected,offset=None):
    r=csv.DictReader(io.StringIO(text));rows=list(r)
    assert len(rows)==len(expected) and len(r.fieldnames)==len(set(r.fieldnames))
    for got,want in zip(rows,expected):
        for key,value in want.items():
            actual=got[key]
            if value is None:assert actual=="",(key,actual)
            elif isinstance(value,float):assert float(actual)==value,(key,actual,value)
            else:assert actual==str(value),(key,actual,value)
        assert got["_release_slice_accession"]=="0001903883-26-000002" and got["_release_slice_source_rows"]=="205"
        assert got["_calendar_accessions_known"]=="12306" and got["_processing_coverage_complete"]=="false"
        assert got["_canonical_rows_released"]=="0" and got["_serving_index_sha256"]==PIN
        assert got["_investor_filter"]==INV and got["_observed_matching_rows"]=="205"
        assert got["_source_commit"]=="2da90c74c596dacc09481d019dd32cb9615f2004"
        assert got["_archive_commit"]=="8ffcad2f488153fa2b8068db7af43de501e5a5d4"
        if offset is not None:
            assert got["_page_offset"]==str(offset) and got["_page_rows"]==str(len(rows))
    return len(rows)
async def main(assets,reader,static):
    from playwright.async_api import async_playwright
    srv=server(assets,static);thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start()
    url=f"http://127.0.0.1:{srv.server_port}"+SITE
    with closing(sqlite3.connect(reader.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        db.row_factory=sqlite3.Row
        expected=[dict(r) for r in db.execute("SELECT * FROM proposal ORDER BY reporting_investor_id,report_type,security_id,meeting_date,accession,ordinal")]
    assert len(expected)==205
    try:
      async with async_playwright() as pw:
        browser=await pw.chromium.launch(executable_path=os.environ.get("NPX_CHROMIUM_EXECUTABLE"),args=["--no-sandbox","--disable-dev-shm-usage"])
        page=await browser.new_page(accept_downloads=True);errors=[];downloads=[]
        page.on("pageerror",lambda e:errors.append(str(e)));page.on("download",lambda d:downloads.append(d.suggested_filename))
        await page.goto(url)
        await page.select_option("#kind","proposals");await page.fill("#security","");await page.fill("#investor","1903883")
        async def hit():await page.locator("#search button[type=submit]").click()
        async def wait_rows(n):await page.wait_for_function(f"document.querySelectorAll('#results tbody tr').length === {n}")
        async def download(id):
            async with page.expect_download() as info:await page.click(id)
            d=await info.value;return Path(await d.path()).read_text()
        await hit();await wait_rows(100)
        assert "one complete accession" in await page.locator("#coverage").inner_text()
        assert "205 observed" in await page.locator("#status").inner_text()
        page_rows=verify_csv(await download("#csv"),expected[:100],0)
        await page.click("#next");await wait_rows(100)
        await page.wait_for_function("document.querySelector('#pages').textContent.includes('101')")
        page_rows+=verify_csv(await download("#csv"),expected[100:200],100)
        await page.click("#next");await wait_rows(5)
        page_rows+=verify_csv(await download("#csv"),expected[200:],200)
        full=verify_csv(await download("#full-csv"),expected)
        # Start a genuine export, delay the data frame and submit a new search.
        started=asyncio.Event();release=asyncio.Event()
        async def delayed(route):
            if "npx-range-proposals-investor.bin" in route.request.url and not started.is_set():
                started.set();await release.wait()
            await route.continue_()
        await page.route("**/npx-range-proposals-investor.bin",delayed)
        prior=len(downloads);await page.click("#full-csv");await asyncio.wait_for(started.wait(),10)
        await page.click("#kdp");await wait_rows(1)
        assert "49271V100" in await page.locator("#status").inner_text()
        release.set();await page.wait_for_timeout(500);assert len(downloads)==prior and await page.locator("#full-csv").is_enabled()
        await page.unroute("**/npx-range-proposals-investor.bin",delayed)
        # Changing unsent form controls must not relabel the accepted query.
        await page.select_option("#kind","proposals");await page.fill("#security","67066G104");await page.fill("#investor","")
        started=asyncio.Event();release=asyncio.Event()
        async def delayed_nv(route):
            if not started.is_set():started.set();await release.wait()
            await route.continue_()
        await page.route("**/npx-range-proposals-security.bin",delayed_nv)
        await hit();await asyncio.wait_for(started.wait(),10)
        assert await page.locator("#csv").is_disabled() and not await page.locator("#results tbody tr").count()
        await page.select_option("#kind","investor");release.set();await wait_rows(1)
        assert "Ballot evidence"==await page.locator("#result-title").inner_text()
        assert "67066G104" in await page.locator("#status").inner_text()
        a=page.locator("#results a");assert await a.get_attribute("href")=="https://www.sec.gov/Archives/edgar/data/1903883/0001903883-26-000002.txt"
        assert not errors,errors
        await browser.close()
        print(json.dumps({"scope":"Loopback Chromium exact existing range assets; patched static source, not hosted deployment","page_rows_exact":page_rows,"full_export_rows_exact":full,"csv_provenance_per_row":True,"download_race_rejected":True,"pending_query_title_scope_preserved":True,"stale_rows_cleared":True,"source_link_verified":True,"browser_errors":errors,"canonical_admission":False},indent=2))
    finally:srv.shutdown();srv.server_close();thread.join()
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for a in ("assets","reader","static"):p.add_argument("--"+a,type=Path,required=True)
    asyncio.run(main(**vars(p.parse_args())))
