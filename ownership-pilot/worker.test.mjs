import test from 'node:test';
import assert from 'node:assert/strict';
import worker from './worker.mjs';
const calls=[];
const env={OWNERSHIP_DB:{prepare(sql){calls.push(sql);return {all:async()=>({results:[{release_id:'a',report_period:'2026-09-30',published_at:'2026-12-19'}]}),bind(...args){calls.push(args);return {all:async()=>({results:[{reporter_id:'source',source_row:4}]})}}}}}};
const req=(suffix='',init={})=>new Request('https://example.invalid/ownership/v1/positions'+suffix,init);
const coverageReq=(suffix='',init={})=>new Request('https://example.invalid/ownership/v1/coverage'+suffix,init);
test('parameterized firm and fund queries preserve separate lanes and coverage',async()=>{for(const [ticker,lane,id] of [['NVDA','firm','67066G104'],['KDP','fund','49271V100'],['AAPL','firm','037833100']]){const r=await worker.fetch(req('?ticker='+ticker+'&lane='+lane,{headers:{Origin:'https://ainvestmentbank.ai'}}),env);assert.equal(r.status,200);assert.equal(r.headers.get('Access-Control-Allow-Origin'),'https://ainvestmentbank.ai');const v=await r.json();assert.equal(v.lane,lane);assert.equal(v.positions.length,1);assert.match(v.coverage,/not a complete register/);assert.equal(v.next_cursor,null);assert.deepEqual(calls.at(-1),['a',lane,'cusip:'+id,'2026-09-30',251]);}});
test('rejects unbounded queries, duplicate parameters, unknown origin and writes',async()=>{for(const [suffix,init,status] of [['?ticker=BAD&lane=firm',{},400],['?ticker=NVDA&ticker=KDP&lane=firm',{},400],['?ticker=NVDA&lane=firm&sql=1',{},400],['?ticker=NVDA&lane=firm',{headers:{Origin:'https://evil.invalid'}},403],['?ticker=NVDA&lane=firm',{method:'POST'},405]]){assert.equal((await worker.fetch(req(suffix,init),env)).status,status);}});
test('fails closed without unique active release',async()=>{for(const results of [[],[{},{}]]){const db={OWNERSHIP_DB:{prepare:()=>({all:async()=>({results})})}};assert.equal((await worker.fetch(req('?ticker=NVDA&lane=firm'),db)).status,503)}});

test('continues on the same release with accession and numeric row ordering', async () => {
  const first = '0000000001-26-000001';
  const second = '0000000002-26-000001';
  const source = [{accession:first,source_row:2},{accession:first,source_row:10},
    {accession:second,source_row:1}];
  const select = [];
  let activeRelease = 'active-1';
  const fixtures = {OWNERSHIP_DB:{prepare(sql) {return {
    all: async () => ({results:[{release_id:activeRelease,report_period:'2026-09-30'}]}),
    bind(...args) {
      select.push([sql,args]);
      const boundary = args.length === 7 ? args.slice(4,6) : null;
      return {all:async()=>({results:source.filter(row=>!boundary ||
        row.accession>boundary[0] || row.accession===boundary[0] && row.source_row>boundary[1]
      ).slice(0,args.at(-1))})};
    }
  };}}};
  const page1 = await worker.fetch(req('?ticker=NVDA&lane=firm&limit=2'),fixtures);
  assert.equal(page1.status,200);
  const start = await page1.json();
  assert.deepEqual(start.positions,source.slice(0,2));
  assert.equal(start.next_cursor,'active-1/firm/NVDA/'+first+':10');
  const query = new URLSearchParams({ticker:'NVDA',lane:'firm',limit:'2',release_id:start.release_id,cursor:start.next_cursor});
  const page2 = await worker.fetch(req('?'+query),fixtures);
  assert.equal(page2.status,200);
  const end = await page2.json();
  assert.deepEqual(end.positions,source.slice(2));
  assert.equal(end.next_cursor,null);
  assert.match(select[1][0],/\(accession, source_row\) > \(\?, \?\).*ORDER BY accession,source_row LIMIT \?/);
  assert.deepEqual(select[1][1],['active-1','firm','cusip:67066G104','2026-09-30',first,10,3]);
  activeRelease = 'active-2';
  assert.equal((await worker.fetch(req('?'+query),fixtures)).status,409);
  query.set('release_id', activeRelease);
  assert.equal((await worker.fetch(req('?'+query),fixtures)).status,400);
  activeRelease = 'active-1';
  query.set('release_id', activeRelease);
  query.set('ticker', 'KDP');
  assert.equal((await worker.fetch(req('?'+query),fixtures)).status,400);
  assert.equal(select.length,2);
  query.set('ticker', 'NVDA');
  const restored = await worker.fetch(req('?'+query),fixtures);
  assert.equal(restored.status,200);
  assert.deepEqual(await restored.json(), end);
  assert.equal(select.length,3);
});

test('validates limits, ordering keys and release pins before reading', async () => {
  const base = '?ticker=NVDA&lane=firm';
  for (const query of ['&limit=251','&limit=0','&limit=1.5','&limit=2&limit=3',
    '&cursor=0000000001-26-000001:1','&release_id=a&cursor=bad',
    '&release_id=a&cursor=a/firm/NVDA/0000000001-26-000001:0',
    '&release_id=a&cursor=firm/NVDA/0000000001-26-000001:1','&release_id=',
    '&release_id=a&release_id=b']) {
    assert.equal((await worker.fetch(req(base+query),{})).status,400,query);
  }
});

test('reads exact firm or fund reporter scope and returns security identifiers', async () => {
  for (const [lane, reporter] of [
    ['firm', 'cik:0000009631'],
    ['fund', 'series:S000007877'],
    ['fund', 'fund:lei:549300KR7BCWAQBKVZ78'],
    ['fund', 'fund:registrant:0000005094'],
  ]) {
    const response = await worker.fetch(req('?' + new URLSearchParams({lane, reporter_id: reporter})), env);
    assert.equal(response.status, 200);
    const body = await response.json();
    assert.equal(body.reporter_id, reporter);
    assert.equal(body.lane, lane);
    assert.equal(body.ticker, undefined);
    assert.match(calls.at(-2), /^SELECT security_id,.*lane=\? AND reporter_id=\? AND report_period=\?/);
    assert.deepEqual(calls.at(-1), ['a', lane, reporter, '2026-09-30', 251]);
  }
});

test('rejects mixed selection, wrong lane and a cursor from another reporter before reading', async () => {
  const invalid = [
    {lane: 'firm'},
    {lane: 'firm', ticker: 'NVDA', reporter_id: 'cik:0000009631'},
    {lane: 'firm', reporter_id: 'series:S000007877'},
    {lane: 'firm', reporter_id: 'fund:registrant:0000005094'},
    {lane: 'firm', reporter_id: 'fund:lei:549300KR7BCWAQBKVZ78'},
    {lane: 'firm', reporter_id: 'cik:0000000000'},
    {lane: 'fund', reporter_id: 'series:S000000000'},
    {lane: 'fund', reporter_id: 'fund:registrant:0000000000'},
    {lane: 'fund', reporter_id: 'fund:lei:00000000000000000000'},
    {lane: 'fund', reporter_id: 'fund:lei:549300kr7bcwaqbkvz78'},
    {lane: 'fund', reporter_id: 'fund:registrant:0000005094', release_id: 'a',
      cursor: 'a/fund/series:S000007877/0000000001-26-000001:4'},
    {lane: 'fund', reporter_id: 'cik:0000009631'},
    {lane: 'firm', reporter_id: 'cik:0000009631', release_id: 'a',
      cursor: 'a/firm/cik:0000002230/0000000001-26-000001:4'},
  ];
  for (const params of invalid) {
    assert.equal((await worker.fetch(req('?' + new URLSearchParams(params)), {})).status, 400);
  }
});

test('coverage checks the active release and period for each approved issuer and lane', async () => {
  const meta = {release_id: 'active-1', report_period: '2026-09-30'};
  const lookups = [];
  const db = {OWNERSHIP_DB: {prepare(sql) {
    return {
      all: async () => ({results: [meta]}),
      bind(...args) {
        lookups.push({sql, args});
        return {all: async () => ({results: [
          {ticker: 'KDP', security_id: 'cusip:49271V100', firm: 1, fund: 1},
          {ticker: 'SPGI', security_id: 'cusip:78409V104', firm: 0, fund: 0},
        ]})};
      },
    };
  }}};
  const response = await worker.fetch(coverageReq('?release_id=active-1'), db);
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), {release_id: 'active-1', period: '2026-09-30', issuers: [
    {ticker: 'KDP', security_id: 'cusip:49271V100', firm: true, fund: true},
    {ticker: 'SPGI', security_id: 'cusip:78409V104', firm: false, fund: false},
  ]});
  assert.equal(lookups.length, 1);
  assert.deepEqual(lookups[0].args, [
    'AAPL', 'cusip:037833100', 'KDP', 'cusip:49271V100', 'NVDA', 'cusip:67066G104',
    'SPGI', 'cusip:78409V104', meta.release_id, meta.report_period,
  ]);
  assert.equal([...lookups[0].sql.matchAll(/EXISTS\s*\(/g)].length, 2);
  assert.equal((await worker.fetch(coverageReq('?release_id=retired'), db)).status, 409);
  assert.equal(lookups.length, 1);
});

test('coverage rejects selectors, duplicate pins, unapproved origins and writes', async () => {
  for (const [suffix, init, status] of [
    ['?ticker=NVDA', {}, 400],
    ['?release_id=a&release_id=b', {}, 400],
    ['?release_id=', {}, 400],
    ['', {headers: {Origin: 'https://evil.invalid'}}, 403],
    ['', {method: 'POST'}, 405],
  ]) {
    assert.equal((await worker.fetch(coverageReq(suffix, init), {})).status, status);
  }
});

test('opt-in coverage counts preserve distinct filings and reporters within each lane', async () => {
  const data = [
    {ticker: 'KDP', security_id: 'cusip:49271V100', lane: 'firm',
      position_rows: 12, distinct_reporters: 3, distinct_filings: 4},
    {ticker: 'KDP', security_id: 'cusip:49271V100', lane: 'fund',
      position_rows: 7, distinct_reporters: 7, distinct_filings: 7},
  ];
  const db = {OWNERSHIP_DB: {prepare(sql) {
    return {
      all: async () => ({results: [{release_id: 'active-1', report_period: '2026-09-30'}]}),
      bind(...params) {
        assert.match(sql, /COUNT\(DISTINCT p\.reporter_id\)/);
        assert.match(sql, /COUNT\(DISTINCT p\.accession\)/);
        assert.deepEqual(params.slice(-2), ['active-1', '2026-09-30']);
        return {all: async () => ({results: data})};
      },
    };
  }}};
  const response = await worker.fetch(coverageReq('?include_counts=1&release_id=active-1'), db);
  assert.equal(response.status, 200);
  const body = await response.json();
  assert.deepEqual(body.issuers.find(row => row.ticker === 'KDP'), {
    ticker: 'KDP', security_id: 'cusip:49271V100', firm: true, fund: true,
    counts: {firm: {position_rows: 12, distinct_reporters: 3, distinct_filings: 4},
             fund: {position_rows: 7, distinct_reporters: 7, distinct_filings: 7}},
  });
  assert.equal((await worker.fetch(coverageReq('?include_counts=0'), {})).status, 400);
  assert.equal((await worker.fetch(coverageReq('?include_counts=1&include_counts=1'), {})).status, 400);
  assert.equal((await worker.fetch(coverageReq('?include_counts=1&release_id=retired'), db)).status, 409);
});

test('reporter search is release-pinned, literal, deduplicated by query and bounded', async () => {
  const data=Array.from({length:26},(_,i)=>({reporter_id:'cik:'+String(i+1).padStart(10,'0'),reporter_name:'Manager '+i}));
  const db={OWNERSHIP_DB:{prepare(sql) {
    return {
      all:async()=>({results:[{release_id:'active-1',report_period:'2026-09-30'}]}),
      bind(...params) {
        assert.match(sql,/GROUP BY reporter_id/);
        assert.match(sql,/instr\(lower\(reporter_name\), lower\(\?\)\)/);
        assert.deepEqual(params,['active-1','firm','2026-09-30','%North_','%North_',26]);
        return {all:async()=>({results:data})};
      }
    };
  }}};
  const query = suffix => new Request('https://example.invalid/ownership/v1/reporters' + suffix);
  const response=await worker.fetch(query('?lane=firm&q=%25North_&release_id=active-1'),db);
  assert.equal(response.status,200);
  assert.deepEqual(await response.json(),{release_id:'active-1',period:'2026-09-30',lane:'firm',
    reporters:data.slice(0,25),truncated:true});
  assert.equal((await worker.fetch(query('?lane=firm&q=JPM&release_id=retired'),db)).status,409);
  for(const suffix of ['?lane=fund&q=x','?lane=fund&q=%20%20','?lane=other&q=North',
    '?lane=fund&q=two&q=three','?lane=fund&q=North&limit=250','?lane=fund&q=A%00B',
    '?lane=fund&q='+'x'.repeat(81)]) {
    assert.equal((await worker.fetch(query(suffix),{})).status,400);
  }
});
