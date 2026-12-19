const assert = require('node:assert/strict');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require(process.env.OWNERSHIP_PLAYWRIGHT_MODULE || 'playwright');

const pageUrl = pathToFileURL(path.join(__dirname, '../CapitalSignal/ownership/index.html')).href;
const period = '2026-09-30';
const position = source_row => ({
  reporter_name: '=Firm A', reporter_id: 'cik:0000000001', shares: '10.25', value_usd: '100.0001',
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
    let stale = false;
    await page.route('**/ownership/v1/**', route => {
      const url = new URL(route.request().url());
      const fields = Object.fromEntries(url.searchParams);
      const coverage = url.pathname.endsWith('/coverage');
      calls.push([coverage ? 'coverage' : 'positions', fields]);
      const reply = (status, json) => route.fulfill({status, json, headers: {'Access-Control-Allow-Origin': '*'}});
      if (coverage) return release === 'legacy' ? reply(404, {}) : reply(200, {
        release_id: release, period,
        issuers: ['AAPL', 'KDP', 'NVDA', 'SPGI'].map(ticker => ({ticker, firm: true, fund: true})),
      });
      if (stale && fields.cursor) return reply(409, {});
      const {ticker, lane, cursor} = fields;
      const count = release === 'legacy' ? 2 : (cursor ? 1 : 25);
      const next_cursor = !cursor && release !== 'legacy' ? lane + '/' + ticker + '/0000000001-26-000001:25' : null;
      return reply(200, {ticker, lane, release_id: release, period, next_cursor,
        positions: Array.from({length: count}, (_, i) => position(cursor ? 26 : i + 1))});
    });

    await page.goto(pageUrl);
    await waitForStatus('2 source lines');
    assert.equal(await page.locator('#db-rows tr').count(), 2);
    assert.equal(await page.locator('#db-ticker option[value="SPGI"]').count(), 0);
    assert.equal(await page.locator('#db-next').isDisabled(), true);
    assert.deepEqual(calls.find(([kind]) => kind === 'positions')[1], {ticker: 'NVDA', lane: 'firm'});

    release = 'canonical-reviewed';
    await page.locator('#db-search button[type="submit"]').click();
    await waitForStatus('25 source lines');
    await page.selectOption('#db-ticker', 'SPGI');
    await waitForStatus('SPGI · Page 1');
    await page.selectOption('#db-lane', 'fund');
    await page.waitForFunction(() => !document.querySelector('#db-next').disabled);
    await page.locator('#db-next').click();
    await waitForStatus('SPGI · Page 2');
    assert.equal(await page.locator('#db-rows tr').count(), 1);
    assert.deepEqual(calls.at(-1)[1], {
      ticker: 'SPGI', lane: 'fund', release_id: release, limit: '25', cursor: 'fund/SPGI/0000000001-26-000001:25',
    });
    assert.equal(await page.locator('#db-rows a').getAttribute('href'), position(26).source_url);
    const downloadEvent = page.waitForEvent('download');
    await page.locator('#db-export').click();
    const download = await downloadEvent;
    const parts = [];
    for await (const part of await download.createReadStream()) parts.push(part);
    const csv = Buffer.concat(parts).toString();
    assert.equal(download.suggestedFilename(), 'SPGI-fund-ownership-page-2.csv');
    assert.match(csv, /"canonical-reviewed"/);
    assert.match(csv, /"'=Firm A"/);

    stale = true;
    await page.locator('#db-search button[type="submit"]').click();
    await page.waitForFunction(() => !document.querySelector('#db-next').disabled);
    await page.locator('#db-next').click();
    await waitForStatus('release changed');
    assert.equal(await page.locator('#db-rows tr').count(), 0);
    assert.equal(await page.locator('#db-export').isDisabled(), true);
    assert.equal(await page.locator('#db-next').isDisabled(), true);
    console.log('Ownership browser checks passed for legacy, pinned pages, CSV and a stale release.');
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
