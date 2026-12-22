const assert = require('node:assert/strict');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require(process.env.OWNERSHIP_PLAYWRIGHT_MODULE || 'playwright');

const pageUrl = pathToFileURL(path.join(__dirname, '../CapitalSignal/ownership/index.html')).href;
const period = '2026-09-30';
const reporterFor = lane => lane === 'fund' ? 'series:S000000001' : 'cik:0000000001';
const position = (source_row, lane, reporter = reporterFor(lane)) => ({
  reporter_name: lane === 'fund' ? '=Fund A' : '=Firm A', reporter_id: reporter,
  shares: '10.25', value_usd: '100.0001',
  accession: '0000000001-26-000001', source_row, filing_date: '2026-11-01',
  source_url: 'https://www.sec.gov/Archives/edgar/data/1/firm.txt',
});

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.OWNERSHIP_BROWSER_EXECUTABLE || undefined,
    args: ['--no-sandbox', '--disable-gpu'],
  });
  try {
    const page = await browser.newPage({acceptDownloads: true});
    const waitForStatus = text => page.waitForFunction(value =>
      document.querySelector('#db-health').textContent.includes(value), text);
    let release = 'legacy', calls = [];
    let countsEnabled = false, spgiAvailable = true;
    let stale = false, wrongCursorRelease = false, fundId = reporterFor('fund');
    await page.route('**/ownership/v1/**', route => {
      const url = new URL(route.request().url());
      const fields = Object.fromEntries(url.searchParams);
      const coverage = url.pathname.endsWith('/coverage');
      const search = url.pathname.endsWith('/reporters');
      calls.push([coverage ? 'coverage' : search ? 'reporters' : 'positions', fields]);
      const reply = (status, json) => route.fulfill({status, json, headers: {'Access-Control-Allow-Origin': '*'}});
      if (search) {
        if (release === 'legacy') return reply(404, {});
        if (fields.release_id && fields.release_id !== release) return reply(409, {});
        const reporter = position(1,fields.lane);
        return reply(200,{release_id:release,period,lane:fields.lane,
          reporters:[{reporter_id:reporter.reporter_id,reporter_name:reporter.reporter_name}],truncated:false});
      }
      if (coverage) {
        if (release === 'legacy') return reply(404, {});
        if (fields.include_counts && !countsEnabled) return reply(400, {});
        const counts = {
          firm: {position_rows:26, distinct_reporters:1, distinct_filings:1},
          fund: {position_rows:26, distinct_reporters:1, distinct_filings:1},
        };
        const issuers = ['AAPL', 'KDP', 'NVDA', 'SPGI'].map(ticker => {
          const available = ticker !== 'SPGI' || spgiAvailable;
          const empty = {position_rows:0, distinct_reporters:0, distinct_filings:0};
          const issuerCounts = available ? counts : {firm:empty, fund:empty};
          return {ticker, firm:available, fund:available, ...(fields.include_counts ? {counts:issuerCounts} : {})};
        });
        return reply(200, {release_id:release, period, issuers});
      }
      if (stale && fields.cursor) return reply(409, {});
      const {ticker, reporter_id, lane, cursor} = fields;
      const selector = reporter_id ? {reporter_id} : {ticker};
      const count = release === 'legacy' ? 2 : (cursor ? 1 : 25);
      const next_cursor = !cursor && release !== 'legacy' ?
        (wrongCursorRelease ? 'earlier-release' : release) + '/' + lane + '/' + (reporter_id ?? ticker) + '/0000000001-26-000001:25' : null;
      return reply(200, {...selector, lane, release_id: release, period, next_cursor,
        positions: Array.from({length: count}, (_, i) => ({...position(cursor ? 26 : i + 1, lane, lane === 'fund' ? fundId : reporterFor(lane)),
          ...(reporter_id ? {security_id: cursor ? 'cusip:49271V100' : 'cusip:78409V104'} : {})}))});
    });

    await page.goto(pageUrl);
    await waitForStatus('2 source lines');
    assert.equal(await page.locator('#db-rows tr').count(), 2);
    assert.equal(await page.locator('#db-ticker option[value="SPGI"]').count(), 0);
    assert.equal(await page.locator('#db-next').isDisabled(), true);
    assert.equal(await page.locator('#db-rows button').count(), 0);
    assert.deepEqual(calls.find(([kind]) => kind === 'positions')[1], {ticker: 'NVDA', lane: 'firm'});

    const submitReporter = async query => {
      await page.locator('#db-reporter-query').fill(query);
      await page.locator('#db-reporter-search button[type="submit"]').click();
    };
    await submitReporter('Firm');
    await page.getByText('Reporter search is unavailable on the current reader.').waitFor();
    assert.equal(await page.locator('#db-rows tr').count(),2);

    release = 'canonical-' + 'a'.repeat(64);
    await page.locator('#db-search button[type="submit"]').click();
    await waitForStatus('25 source lines');
    assert.deepEqual(calls.slice(-3,-1), [['coverage',{include_counts:'1'}],['coverage',{}]]);
    assert.doesNotMatch(await page.locator('#db-health').textContent(), /Audited release coverage/);
    countsEnabled = true;
    await submitReporter('Firm A');
    await page.getByRole('button', {name:'=Firm A · cik:0000000001'}).waitFor();
    assert.deepEqual(calls.at(-1), ['reporters',{lane:'firm',q:'Firm A',release_id:release}]);
    await page.getByRole('button', {name:'=Firm A · cik:0000000001'}).click();
    await waitForStatus('=Firm A · firm · Page 1');
    assert.deepEqual(calls.at(-1)[1], {reporter_id:reporterFor('firm'),lane:'firm',release_id:release,limit:'25'});
    await page.locator('#db-back').click();
    await waitForStatus('NVDA · firm · Page 1');
    await page.setViewportSize({width:390,height:844});
    const mobile = await page.locator('#db-rows').evaluate(rows => {
      const tableViewport = rows.closest('.scroll');
      return {
        pageFits: document.documentElement.scrollWidth <= document.documentElement.clientWidth,
        tableScrolls: tableViewport.scrollWidth > tableViewport.clientWidth,
      };
    });
    assert.deepEqual(mobile, {pageFits:true,tableScrolls:true});
    await page.setViewportSize({width:1280,height:720});
    await page.selectOption('#db-ticker', 'SPGI');
    await waitForStatus('SPGI · firm · Page 1');
    await waitForStatus('Audited release coverage 26 source lines, 1 reporter, 1 filing');
    await page.locator('#db-rows .db-reporter').first().click();
    await waitForStatus('=Firm A · firm · Page 1');
    assert.doesNotMatch(await page.locator('#db-health').textContent(), /Audited release coverage/);
    assert.deepEqual(calls.at(-1)[1], {reporter_id: reporterFor('firm'), lane: 'firm', release_id: release, limit: '25'});
    assert.equal(await page.locator('#db-rows tr').first().locator('td').nth(1).textContent(), 'SPGI');
    await page.locator('#db-back').click();
    await waitForStatus('SPGI · firm · Page 1');
    await page.selectOption('#db-lane', 'fund');
    await page.waitForFunction(() => !document.querySelector('#db-next').disabled);
    await page.locator('#db-next').click();
    await waitForStatus('SPGI · fund · Page 2');
    await waitForStatus('Audited release coverage 26 source lines, 1 reporter, 1 filing');
    assert.equal(await page.locator('#db-rows tr').count(), 1);
    assert.deepEqual(calls.at(-1)[1], {
      ticker: 'SPGI', lane: 'fund', release_id: release, limit: '25', cursor: release + '/fund/SPGI/0000000001-26-000001:25',
    });
    assert.equal(await page.locator('#db-rows a').getAttribute('href'), position(26).source_url);
    const downloadEvent = page.waitForEvent('download');
    await page.locator('#db-export').click();
    const download = await downloadEvent;
    const parts = [];
    for await (const part of await download.createReadStream()) parts.push(part);
    const csv = Buffer.concat(parts).toString();
    assert.equal(download.suggestedFilename(), 'SPGI-fund-ownership-page-2.csv');
    assert.ok(csv.includes('"' + release + '"'));
    assert.match(csv, /"'=Fund A"/);
    await page.locator('#db-rows .db-reporter').click();
    await waitForStatus('=Fund A · fund · Page 1');
    assert.deepEqual(calls.at(-1)[1], {reporter_id: reporterFor('fund'), lane: 'fund', release_id: release, limit: '25'});
    await page.locator('#db-next').click();
    await waitForStatus('=Fund A · fund · Page 2');
    assert.deepEqual(calls.at(-1)[1], {reporter_id: reporterFor('fund'), lane: 'fund', release_id: release,
      limit: '25', cursor: release + '/fund/series:S000000001/0000000001-26-000001:25'});
    assert.equal(await page.locator('#db-rows td').nth(1).textContent(), 'KDP');

    for (const id of ['fund:lei:549300KR7BCWAQBKVZ78', 'fund:registrant:0000005094']) {
      fundId = id;
      await page.locator('#db-back').click();
      await waitForStatus('SPGI · fund · Page 1');
      await page.locator('#db-rows .db-reporter').first().click();
      await waitForStatus('=Fund A · fund · Page 1');
      assert.deepEqual(calls.at(-1)[1], {reporter_id: id, lane: 'fund', release_id: release, limit: '25'});
      await page.locator('#db-next').click();
      await waitForStatus('=Fund A · fund · Page 2');
      assert.deepEqual(calls.at(-1)[1], {reporter_id: id, lane: 'fund', release_id: release,
        limit: '25', cursor: release + '/fund/' + id + '/0000000001-26-000001:25'});
      const downloadEvent = page.waitForEvent('download');
      await page.locator('#db-export').click();
      const download = await downloadEvent;
      assert.equal(download.suggestedFilename(), id.replaceAll(':', '-') + '-fund-ownership-page-2.csv');
    }

    await page.locator('#db-back').click();
    await waitForStatus('SPGI · fund · Page 1');
    const displayedRelease = release;
    release = 'canonical-' + 'b'.repeat(64);
    fundId = reporterFor('fund');
    await submitReporter('Fund A');
    await waitForStatus('release changed');
    assert.deepEqual(calls.at(-1), ['reporters',{lane:'fund',q:'Fund A',release_id:displayedRelease}]);
    assert.equal(await page.locator('#db-reporter-results li').count(), 0);
    assert.equal(await page.locator('#db-rows tr').count(), 0);
    assert.equal(await page.locator('#db-next').isDisabled(), true);
    assert.equal(await page.locator('#db-export').isDisabled(), true);

    await page.locator('#db-search button[type="submit"]').click();
    await waitForStatus(release);
    await submitReporter('Fund A');
    await page.getByRole('button', {name:'=Fund A · series:S000000001'}).click();
    await waitForStatus('=Fund A · fund · Page 1');
    assert.deepEqual(calls.at(-1)[1], {reporter_id:reporterFor('fund'),lane:'fund',release_id:release,limit:'25'});

    wrongCursorRelease = true;
    await page.locator('#db-back').click();
    await waitForStatus('Live pilot unavailable');
    assert.equal(await page.locator('#db-rows tr').count(), 0);
    assert.equal(await page.locator('#db-next').isDisabled(), true);
    wrongCursorRelease = false;
    stale = true;
    await page.locator('#db-search button[type="submit"]').click();
    await waitForStatus('SPGI · fund · Page 1');
    await page.locator('#db-rows .db-reporter').first().click();
    await waitForStatus('=Fund A · fund · Page 1');
    await page.locator('#db-next').click();
    await waitForStatus('release changed');
    assert.doesNotMatch(await page.locator('#db-health').textContent(), /Audited release coverage/);
    assert.equal(await page.locator('#db-rows tr').count(), 0);
    assert.equal(await page.locator('#db-export').isDisabled(), true);
    assert.equal(await page.locator('#db-next').isDisabled(), true);

    release = displayedRelease;
    stale = false;
    spgiAvailable = false;
    const firstRollbackCall = calls.length;
    await page.locator('#db-search button[type="submit"]').click();
    await waitForStatus('NVDA · fund · Page 1');
    await waitForStatus(displayedRelease);
    assert.equal(await page.locator('#db-ticker').inputValue(), 'NVDA');
    assert.equal(await page.locator('#db-ticker option[value="SPGI"]').count(), 0);
    assert.deepEqual(calls.slice(firstRollbackCall), [
      ['coverage', {include_counts:'1'}],
      ['positions', {ticker:'NVDA', lane:'fund', release_id:displayedRelease, limit:'25'}],
    ]);
    assert.equal(await page.locator('#db-rows tr').count(), 25);
    assert.equal(await page.locator('#db-export').isEnabled(), true);
    console.log('Ownership browser checks passed for legacy, pinned issuer and firm/fund pages, CSV, a stale release and rollback.');
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
