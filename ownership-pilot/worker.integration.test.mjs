import assert from 'node:assert/strict';
import {mkdtempSync, readFileSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {DatabaseSync} from 'node:sqlite';
import {test} from 'node:test';
import worker from './worker.mjs';

const pilot = 'pilot-20261219-07dcc223a7ab';
const expanded = 'expanded-20261219-89fa457013ac';
const securities = {
  AAPL:'cusip:037833100', KDP:'cusip:49271V100', NVDA:'cusip:67066G104', SPGI:'cusip:78409V104',
};
const tickers = Object.fromEntries(Object.entries(securities).map(([ticker, id]) => [id,ticker]));
const positionFields = ['reporter_id', 'reporter_name', 'shares', 'value_usd', 'accession',
  'source_row', 'filing_date', 'source_url'];
const data = path => readFileSync(new URL(path, import.meta.url), 'utf8');

test('deployed fixture SQL serves exact release-pinned issuer and reporter pages through rollback', async t => {
  const dir = mkdtempSync(join(tmpdir(), 'ownership-worker-'));
  t.after(() => rmSync(dir, {recursive:true,force:true}));
  const dbPath = join(dir, 'pilot.sqlite');
  const db = new DatabaseSync(dbPath);
  t.after(() => db.close());
  for (const path of ['../scripts/ownership_d1_pilot.sql', './stage-release.sql',
    './stage-positions.sql', './expanded-20261219/stage.sql']) {
    db.exec(data(path));
  }
  const env = {OWNERSHIP_DB:{prepare(sql) {
    const statement = db.prepare(sql);
    const all = async (...params) => ({results:statement.all(...params)});
    return {all, bind:(...params) => ({all:() => all(...params)})};
  }}};
  const get = (route, fields) => worker.fetch(
    new Request('https://example.invalid/ownership/v1/' + route + '?' + new URLSearchParams(fields)), env);
  async function json(route, fields) {
    const response = await get(route, fields);
    assert.equal(response.status,200);
    return response.json();
  }
  function activate(id) {
    db.prepare("UPDATE ownership_releases SET status=CASE WHEN release_id=? THEN 'active' ELSE 'retired' END").run(id);
  }

  async function verifyRelease(id, audit) {
    const coverage = await json('coverage',{release_id:id,include_counts:1});
    assert.equal(coverage.release_id,id);
    assert.equal(coverage.period,audit.period);
    assert.deepEqual(coverage.issuers.map(item => item.ticker),Object.keys(securities));
    for (const item of coverage.issuers) {
      assert.equal(item.security_id,securities[item.ticker]);
      for (const lane of ['firm','fund']) {
        const slice = audit.rows.filter(row => row[0] === lane && row[1] === item.security_id);
        assert.equal(item[lane],slice.length > 0);
        assert.deepEqual(item.counts[lane],{position_rows:slice.length,
          distinct_reporters:new Set(slice.map(row => row[2])).size,
          distinct_filings:new Set(slice.map(row => row[7])).size});
      }
    }

    let continuation;
    for (const selector of ['ticker','reporter_id']) {
      const groups = new Map();
      for (const row of audit.rows) {
        const [lane,security,reporter] = row;
        const value = selector === 'ticker' ? tickers[security] : reporter;
        const key = lane + '/' + value;
        if (!groups.has(key)) groups.set(key,[]);
        groups.get(key).push(row);
      }
      for (const [scope, rows] of groups) {
        const [lane, value] = scope.split('/');
        rows.sort((a,b) => a[7].localeCompare(b[7]) || a[8]-b[8]);
        const fields = {[selector]:value,lane,release_id:id,limit:2};
        for (let offset = 0; offset < rows.length; offset += 2) {
          const body = await json('positions',fields);
          assert.equal(body.release_id,id);
          assert.equal(body.period,audit.period);
          assert.equal(body.lane,lane);
          assert.equal(body[selector],value);
          const actual = body.positions.map(row => [row.security_id ?? securities[value], ...positionFields.map(f => row[f])]);
          const expected = rows.slice(offset,offset+2).map(row => [row[1],...row.slice(2,4),...row.slice(5)]);
          assert.deepEqual(actual,expected);
          const last = rows[offset+1];
          const cursor = offset+2 < rows.length ? id + '/' + scope + '/' + last[7] + ':' + last[8] : null;
          assert.equal(body.next_cursor,cursor);
          if (cursor) {
            fields.cursor = cursor;
            continuation = {...fields};
          }
        }
      }
    }
    for (const lane of ['firm','fund']) {
      const row = audit.rows.find(item => item[0] === lane);
      const matches = await json('reporters',{release_id:id,lane,q:row[2]});
      assert.deepEqual(matches,{release_id:id,period:audit.period,lane,
        reporters:[{reporter_id:row[2],reporter_name:row[3]}],truncated:false});
    }
    return continuation;
  }

  const before = db.prepare('SELECT * FROM ownership_positions ORDER BY release_id,lane,accession,source_row').all();
  assert.equal(before.length,58);
  activate(expanded);
  const stalePage = await verifyRelease(expanded,JSON.parse(data('./expanded-20261219/audit.json')));
  assert.ok(stalePage);
  activate(pilot);
  assert.equal((await get('positions',stalePage)).status,409);
  assert.equal((await get('reporters',{release_id:expanded,lane:'firm',q:'Nova'})).status,409);
  await verifyRelease(pilot,JSON.parse(data('./pilot-audit.json')));

  const reopened = new DatabaseSync(dbPath,{readOnly:true});
  try {
    assert.equal(reopened.prepare("SELECT release_id FROM ownership_releases WHERE status='active'").get().release_id,pilot);
    assert.deepEqual(reopened.prepare('SELECT * FROM ownership_positions ORDER BY release_id,lane,accession,source_row').all(),before);
  } finally {
    reopened.close();
  }
});
