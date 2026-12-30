"""Exact Chromium/SQLite parity. Default loopback fixture; opt-in private hosted adapter."""
import argparse,asyncio,csv,hashlib,io,json,os,sqlite3,time
from pathlib import Path
from contextlib import closing
from playwright.async_api import async_playwright,expect
SITE="/CapitalSignal/corpgov/"
PIN="174d77d9dced5bb678b6e21375e8babae67131710c6e844994ca959d907a1827"
INV="cik:0001903883"
def verify_csv(text,expected,offset=None,*,kind="proposals",investor=INV,security="",topic="",observed=205):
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
        assert got["_investor_filter"]==investor and got["_observed_matching_rows"]==str(observed)
        assert got["_kind"]==kind and got["_security_filter"]==security and got["_topic_filter"]==topic
        assert got["_report_period"]=="2026-06-30"
        assert got["_source_commit"]=="2da90c74c596dacc09481d019dd32cb9615f2004"
        assert got["_archive_commit"]=="8ffcad2f488153fa2b8068db7af43de501e5a5d4"
        if offset is not None:
            assert got["_page_offset"]==str(offset) and got["_page_rows"]==str(len(rows))
    return len(rows)
async def main(origin,reader,chrome,out,*,route_handler=None,expected_version="33333333-3333-3333-3333-333333333333"):
    assert origin.startswith('http://127.0.0.1:') if route_handler is None else origin=="https://dashboard.ainvestmentbank.ai"
    assert hashlib.sha256(reader.read_bytes()).hexdigest()=='d641989b8581a8b2f8400688ee4518236a9138f960a501c60179593eba6fa204'
    with closing(sqlite3.connect(reader.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        assert db.execute('pragma integrity_check').fetchone()==('ok',)
        db.row_factory=sqlite3.Row
        expected=[dict(r) for r in db.execute("SELECT * FROM proposal ORDER BY reporting_investor_id,report_type,security_id,meeting_date,accession,ordinal")]
        kdp_security="cusip:49271V100"; nvda_security="cusip:67066G104"; topic="SECTION 14A SAY-ON-PAY VOTES"
        kdp=[x for x in expected if x["security_id"]==kdp_security]
        nvda=[x for x in expected if x["security_id"]==nvda_security]
        kdp_summary=[dict(r) for r in db.execute("SELECT * FROM security_summary WHERE security_id=?",(kdp_security,))]
        kdp_topic=[dict(r) for r in db.execute("SELECT * FROM topic_summary WHERE security_id=? AND category=?",(kdp_security,topic))]
        investor=[dict(r) for r in db.execute("SELECT * FROM investor_summary WHERE reporting_investor_id=?",(INV,))]
        assert all(len(v)==1 for v in (kdp,nvda,kdp_summary,kdp_topic,investor))
        assert kdp[0]["ordinal"]==175 and nvda[0]["ordinal"]==183
        assert db.execute("pragma foreign_key_check").fetchall()==[]
    assert len(expected)==205 and len(expected[0])==37
    async with async_playwright() as pw:
        browser=await pw.chromium.launch(executable_path=chrome,args=["--no-sandbox","--disable-dev-shm-usage","--disable-background-networking","--no-first-run"])
        context=await browser.new_context(accept_downloads=True,service_workers='block',extra_http_headers={'x-npx-fixture-identity':'signed'} if route_handler is None else {})
        async def restrict(route):
            if route_handler is not None:await route_handler(route)
            elif route.request.url.startswith(origin+'/'):await route.continue_()
            else:await route.abort()
        await context.route('**/*',restrict)
        page=await context.new_page();errors=[];downloads=[]
        page.on("pageerror",lambda e:errors.append(str(e)));page.on("download",lambda d:downloads.append(d.suggested_filename))
        start=time.monotonic()
        response=await page.goto(origin+SITE)
        assert response.status==200 and (await response.header_value('x-npx-worker-version'))==expected_version
        load_ms=round((time.monotonic()-start)*1000,1)
        await page.select_option("#kind","proposals");await page.fill("#security","");await page.fill("#investor","1903883")
        async def hit():await page.locator("#search button[type=submit]").click()
        async def wait_rows(n):await expect(page.locator("#results tbody tr")).to_have_count(n,timeout=10000)
        async def download(id):
            async with page.expect_download(timeout=15000) as info:await page.click(id)
            d=await info.value;return Path(await d.path()).read_text()
        start=time.monotonic();await hit();await wait_rows(100)
        first_ms=round((time.monotonic()-start)*1000,1)
        assert "one complete accession" in await page.locator("#coverage").inner_text()
        assert "205 observed" in await page.locator("#status").inner_text()
        page_rows=verify_csv(await download("#csv"),expected[:100],0)
        await page.click("#next");await wait_rows(100)
        await expect(page.locator("#pages")).to_contain_text("101")
        page_rows+=verify_csv(await download("#csv"),expected[100:200],100)
        await page.click("#next");await wait_rows(5)
        page_rows+=verify_csv(await download("#csv"),expected[200:],200)
        start=time.monotonic();full=verify_csv(await download("#full-csv"),expected);export_ms=round((time.monotonic()-start)*1000,1)
        print("NPX_CHROMIUM_CSV_PARITY "+json.dumps({"page_rows":page_rows,"full_rows":full,"sql_fields":(page_rows+full)*37,"local_load_ms":load_ms,"local_first_100_ms":first_ms,"local_full_export_ms":export_ms}),flush=True)
        # Export in-flight while changing to KDP must never download stale data.
        started=asyncio.Event();release=asyncio.Event();finished=asyncio.Event();pending=[]
        async def delayed(route):
            if not started.is_set():
                pending.append(route.request);started.set();await release.wait()
            await route.fallback()
        def mark_terminal(req):
            if pending and req==pending[0]:finished.set()
        page.on("requestfinished",mark_terminal);page.on("requestfailed",mark_terminal)
        await page.route("**/npx-range-proposals-investor.bin",delayed)
        prior=len(downloads);await page.click("#full-csv");await asyncio.wait_for(started.wait(),10)
        await page.click("#kdp");await wait_rows(1)
        await expect(page.locator("#status")).to_contain_text("49271V100")
        await expect(page.locator("#results tbody")).to_contain_text("Keurig Dr Pepper Inc.")
        # Issuer summary intentionally has no per-filing source_url. The ballot
        # drilldown below, not this aggregate, is where the exact link belongs.
        assert await page.locator("#results a").count()==0
        release.set();await asyncio.wait_for(finished.wait(),10)
        await page.wait_for_timeout(500);assert len(downloads)==prior and await page.locator("#full-csv").is_enabled()
        await page.unroute("**/npx-range-proposals-investor.bin",delayed)
        print("NPX_CHROMIUM_STALE_EXPORT "+json.dumps({"stale_download_rejected":True,"delayed_request_terminal":True,"kdp_summary_count":1}),flush=True)
        summary_count=verify_csv(await download("#csv"),kdp_summary,0,kind="security",investor="",security=kdp_security,observed=1)
        # Explicit proposal query for KDP, not the aggregate shortcut.
        await page.select_option("#kind","proposals");await hit();await wait_rows(1)
        await expect(page.locator("#results tbody")).to_contain_text(kdp[0]["description"])
        link=page.locator("#results a")
        await expect(link).to_have_attribute("href",kdp[0]["source_url"])
        await expect(link).to_contain_text("row 175")
        assert await link.get_attribute("rel")=="noopener noreferrer"
        kdp_count=verify_csv(await download("#csv"),kdp,0,investor="",security=kdp_security,observed=1)
        # Changing unsent form controls must not relabel an in-flight accepted query.
        await page.fill("#security","67066G104");await page.fill("#investor","")
        started=asyncio.Event();release=asyncio.Event();finished=asyncio.Event();pending=[]
        await page.route("**/npx-range-proposals-security.bin",delayed)
        await hit();await asyncio.wait_for(started.wait(),10)
        assert await page.locator("#csv").is_disabled() and not await page.locator("#results tbody tr").count()
        await page.select_option("#kind","investor");release.set();await wait_rows(1)
        await expect(page.locator("#result-title")).to_have_text("Ballot evidence")
        await expect(page.locator("#status")).to_contain_text("67066G104")
        await expect(page.locator("#results tbody")).to_contain_text(nvda[0]["description"])
        await expect(page.locator("#results a")).to_have_attribute("href",nvda[0]["source_url"])
        await expect(page.locator("#results a")).to_contain_text("row 183")
        nvda_count=verify_csv(await download("#csv"),nvda,0,investor="",security=nvda_security,observed=1)
        await page.unroute("**/npx-range-proposals-security.bin",delayed)
        print("NPX_CHROMIUM_ISSUER_LINKS "+json.dumps({"kdp_ordinal":175,"nvda_ordinal":183,"source_url":kdp[0]["source_url"],"source_url_replayed_from_sql":True,"pending_query_title_scope_preserved":True}),flush=True)
        # Actual investor aggregate and topic query, each exact machine fields.
        await page.fill("#investor","1903883");await hit();await wait_rows(1)
        await expect(page.locator("#status")).to_contain_text(INV)
        investor_count=verify_csv(await download("#csv"),investor,0,kind="investor",observed=1)
        await page.select_option("#kind","topic");await page.fill("#security","49271V100");await page.fill("#topic",topic);await hit();await wait_rows(1)
        await expect(page.locator("#status")).to_contain_text(topic)
        topic_count=verify_csv(await download("#csv"),kdp_topic,0,kind="topic",security=kdp_security,topic=topic,observed=1)
        additional_cells=sum(len(v[0]) for v in (kdp_summary,kdp,nvda,investor,kdp_topic))
        print("NPX_CHROMIUM_SUMMARY_PARITY "+json.dumps({"security_count":summary_count,"kdp_ballots":kdp_count,"nvda_ballots":nvda_count,"investor_count":investor_count,"topic_count":topic_count,"additional_sql_fields":additional_cells}),flush=True)
        assert not errors,errors
        version=browser.version
        await browser.close()
    result={'chromium_version':version,'page_rows_exact':page_rows,'full_export_rows_exact':full,'sql_cells_compared':(page_rows+full)*37,'additional_query_rows':summary_count+kdp_count+nvda_count+investor_count+topic_count,'additional_sql_cells':additional_cells,'csv_provenance_per_row':True,'download_race_rejected':True,'pending_query_title_scope_preserved':True,'stale_rows_cleared':True,'NVDA_KDP_source_link_verified':True,'browser_errors':errors,'browser_load_ms':load_ms,'first_100_rows_wall_ms':first_ms,'full_export_wall_ms':export_ms,'canonical_admission':False,'hosted_acceptance':False}
    if out is not None:out.write_text(json.dumps(result))
    print('NPX_CHROMIUM_RECEIPT '+json.dumps(result))
    return result
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument('--origin',required=True);p.add_argument('--reader',type=Path,required=True);p.add_argument('--chrome',required=True);p.add_argument('--out',type=Path,required=True)
    asyncio.run(main(**vars(p.parse_args())))

