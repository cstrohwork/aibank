"""Real Chromium bridged exclusively to local workerd; synthetic identity only."""
import argparse,asyncio,csv,hashlib,io,json,os,sqlite3,time
from pathlib import Path
from contextlib import closing
from playwright.async_api import async_playwright
SITE="/CapitalSignal/corpgov/"
PIN="174d77d9dced5bb678b6e21375e8babae67131710c6e844994ca959d907a1827"
INV="cik:0001903883"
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
async def main(origin,reader,chrome,out):
    assert origin.startswith('http://127.0.0.1:')
    assert hashlib.sha256(reader.read_bytes()).hexdigest()=='d641989b8581a8b2f8400688ee4518236a9138f960a501c60179593eba6fa204'
    with closing(sqlite3.connect(reader.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        assert db.execute('pragma integrity_check').fetchone()==('ok',)
        db.row_factory=sqlite3.Row
        expected=[dict(r) for r in db.execute("SELECT * FROM proposal ORDER BY reporting_investor_id,report_type,security_id,meeting_date,accession,ordinal")]
    assert len(expected)==205 and len(expected[0])==37
    async with async_playwright() as pw:
        browser=await pw.chromium.launch(executable_path=chrome,args=["--no-sandbox","--disable-dev-shm-usage","--disable-background-networking","--no-first-run"])
        context=await browser.new_context(accept_downloads=True,extra_http_headers={'x-npx-fixture-identity':'signed'})
        async def restrict(route):
            if route.request.url.startswith(origin+'/'):await route.continue_()
            else:await route.abort()
        await context.route('**/*',restrict)
        page=await context.new_page();errors=[];downloads=[]
        page.on("pageerror",lambda e:errors.append(str(e)));page.on("download",lambda d:downloads.append(d.suggested_filename))
        start=time.monotonic()
        response=await page.goto(origin+SITE)
        assert response.status==200 and (await response.header_value('x-npx-worker-version'))=='33333333-3333-3333-3333-333333333333'
        load_ms=round((time.monotonic()-start)*1000,1)
        await page.select_option("#kind","proposals");await page.fill("#security","");await page.fill("#investor","1903883")
        async def hit():await page.locator("#search button[type=submit]").click()
        async def wait_rows(n):await page.wait_for_function(f"document.querySelectorAll('#results tbody tr').length === {n}",timeout=10000)
        async def download(id):
            async with page.expect_download(timeout=15000) as info:await page.click(id)
            d=await info.value;return Path(await d.path()).read_text()
        start=time.monotonic();await hit();await wait_rows(100)
        first_ms=round((time.monotonic()-start)*1000,1)
        assert "one complete accession" in await page.locator("#coverage").inner_text()
        assert "205 observed" in await page.locator("#status").inner_text()
        page_rows=verify_csv(await download("#csv"),expected[:100],0)
        await page.click("#next");await wait_rows(100)
        await page.wait_for_function("document.querySelector('#pages').textContent.includes('101')")
        page_rows+=verify_csv(await download("#csv"),expected[100:200],100)
        await page.click("#next");await wait_rows(5)
        page_rows+=verify_csv(await download("#csv"),expected[200:],200)
        start=time.monotonic();full=verify_csv(await download("#full-csv"),expected);export_ms=round((time.monotonic()-start)*1000,1)
        # Export in-flight while changing to KDP must never download stale data.
        started=asyncio.Event();release=asyncio.Event()
        async def delayed(route):
            if not started.is_set():started.set();await release.wait()
            await route.continue_()
        await page.route("**/npx-range-proposals-investor.bin",delayed)
        prior=len(downloads);await page.click("#full-csv");await asyncio.wait_for(started.wait(),10)
        await page.click("#kdp");await wait_rows(1)
        assert "49271V100" in await page.locator("#status").inner_text()
        kdp_link=await page.locator("#results a").get_attribute("href")
        assert kdp_link=="https://www.sec.gov/Archives/edgar/data/1903883/0001903883-26-000002.txt"
        release.set();await page.wait_for_timeout(500);assert len(downloads)==prior and await page.locator("#full-csv").is_enabled()
        await page.unroute("**/npx-range-proposals-investor.bin",delayed)
        # Changing unsent form controls must not relabel an in-flight accepted query.
        await page.select_option("#kind","proposals");await page.fill("#security","67066G104");await page.fill("#investor","")
        started=asyncio.Event();release=asyncio.Event()
        await page.route("**/npx-range-proposals-security.bin",delayed)
        await hit();await asyncio.wait_for(started.wait(),10)
        assert await page.locator("#csv").is_disabled() and not await page.locator("#results tbody tr").count()
        await page.select_option("#kind","investor");release.set();await wait_rows(1)
        assert "Ballot evidence"==await page.locator("#result-title").inner_text()
        assert "67066G104" in await page.locator("#status").inner_text()
        assert await page.locator("#results a").get_attribute("href")==kdp_link
        assert not errors,errors
        version=browser.version
        await browser.close()
    result={'chromium_version':version,'page_rows_exact':page_rows,'full_export_rows_exact':full,'sql_cells_compared':(page_rows+full)*37,'csv_provenance_per_row':True,'download_race_rejected':True,'pending_query_title_scope_preserved':True,'stale_rows_cleared':True,'NVDA_KDP_source_link_verified':True,'browser_errors':errors,'browser_load_ms':load_ms,'first_100_rows_wall_ms':first_ms,'full_export_wall_ms':export_ms,'canonical_admission':False,'hosted_acceptance':False}
    out.write_text(json.dumps(result));print('NPX_CHROMIUM_RECEIPT '+json.dumps(result))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument('--origin',required=True);p.add_argument('--reader',type=Path,required=True);p.add_argument('--chrome',required=True);p.add_argument('--out',type=Path,required=True)
    asyncio.run(main(**vars(p.parse_args())))
