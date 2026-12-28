import { createHash } from 'node:crypto';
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


const pin = 'canonical-' + 'a'.repeat(64);
const latest = 'canonical-' + 'b'.repeat(64);
const original = '0000000001-26-000001';
const amendment = '0000000001-26-000002';
const digest = 'c'.repeat(64);
const url = 'https://www.sec.gov/Archives/edgar/data/1/document.txt';

const evidenceDigest = values => createHash('sha256').update(JSON.stringify(values)).digest('hex');
const period = '2026-03-31';
const archiveEvidence = 'e'.repeat(64);
function signedMetadata(release, view, cutoff) {
  return evidenceDigest([release,period,view,cutoff,digest,release.slice(10),archiveEvidence]);
}

function database() {
  const db = new DatabaseSync(':memory:');
  for (const script of ['ownership_d1_pilot.sql','ownership_d1_page_indexes.sql','ownership_d1_history.sql']) {
    db.exec(readFileSync(new URL('../scripts/' + script, import.meta.url), 'utf8'));
  }
  const releases = db.prepare('INSERT INTO ownership_releases VALUES (?,?,?,?,?,?)');
  for (const [id,status] of [[pin,'staged'],[latest,'staged'],['current','active']]) {
    releases.run(id,digest,id.slice(10),id === 'current' ? '2026-09-30' : '2026-03-31','2026-08-05',status);
  }
  const slices = db.prepare('INSERT INTO ownership_history_releases VALUES (?,?,?,1,?,?)');
  const metadata = new Map();
  for (const [release,view,cutoff] of [[pin,'knowledge_as_of','2026-05-27'],[latest,'latest_restated','2026-08-05']]) {
    metadata.set(release,signedMetadata(release,view,cutoff));
    slices.run(release,view,cutoff,metadata.get(release),archiveEvidence);
  }
  const positions = db.prepare('INSERT INTO ownership_positions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)');
  const evidence = db.prepare('INSERT INTO ownership_history_source_dates VALUES (?,?,?,?,?,?,?,?,?,?,?,?)');
  const add = (release,lane,reporter,acc,row,filing,previous,verified=true) => {
    const position = [lane,'cusip:49271V100',reporter,'=Example report',period,String(row),'10',acc,row,filing,url];
    const dates = [filing+'T18:00:00+00:00',filing,previous ? 'replace' : 'original',digest,
      previous ?? filing,original,previous ? filing : null];
    positions.run(release,...position);
    if (verified) evidence.run(release,lane,acc,row,...dates,evidenceDigest([metadata.get(release),...position,...dates]));
  };
  for (const ordinal of [2,10]) add(pin,'firm','cik:0000000001',original,ordinal,'2026-05-27',null);
  add(latest,'firm','cik:0000000001',amendment,10,'2026-08-05','2026-05-27');
  add(pin,'fund','series:S000000001',original,1,'2026-05-27',null);
  add(latest,'fund','series:S000000001',original,1,'2026-05-27',null);
  add(latest,'firm','cik:0000000002','0000000002-26-000001',1,'2026-05-27',null,false);
  const scopes=db.prepare('INSERT INTO ownership_history_scopes VALUES (?,?,?,?,?,?)');
  for (const [release,lane,type,id,count] of [
    [pin,'firm','security',securities.KDP,2], [pin,'firm','security',securities.SPGI,0],
    [pin,'firm','reporter','cik:0000000001',2], [pin,'fund','security',securities.KDP,1],
    [pin,'fund','reporter','series:S000000001',1],
    [latest,'firm','security',securities.KDP,2], [latest,'firm','reporter','cik:0000000001',1],
    [latest,'firm','reporter','cik:0000000002',1], [latest,'fund','security',securities.KDP,1],
    [latest,'fund','reporter','series:S000000001',1],
  ]) scopes.run(release,lane,type,id,count,evidenceDigest([metadata.get(release),lane,type,id,count]));
  const env = {OWNERSHIP_DB:{prepare(sql) {return {
    all: async () => ({results:db.prepare(sql).all()}),
    bind(...args) {return {all:async()=>({results:db.prepare(sql).all(...args)})};},
  };}}};
  return {db,env};
}

function request(options = {}, path = 'history', init = {}) {
  const params = new URLSearchParams({
    release_id:pin,portfolio_date:'2026-03-31',view:'knowledge_as_of',known_through:'2026-05-27',
    lane:'firm',ticker:'KDP',limit:'1',
  });
  for (const [key,value] of Object.entries(options)) {
    if (value === null) params.delete(key);
    else params.set(key,value);
  }
  return new Request('https://example.invalid/ownership/v1/'+path+'?'+params,init);
}

test('private history metadata preserves knowledge and latest-restated dates separately',async()=>{
  const {db,env}=database();
  try {
    const first=await worker.fetch(request(),env);
    assert.equal(first.status,200);
    const a=await first.json();
    assert.equal(a.portfolio_date,'2026-03-31');
    assert.equal(a.archive_evidence_sha256,archiveEvidence);
    assert.equal(a.positions[0].source_row,2);
    assert.equal(a.positions[0].accession,original);
    assert.equal(a.positions[0].last_position_update_filing_date,null);
    const next=await worker.fetch(request({cursor:a.next_cursor}),env);
    const b=await next.json();
    assert.equal(b.positions[0].source_row,10);
    assert.equal(b.next_cursor,null);
    const later=await worker.fetch(request({ticker:null,reporter_id:'cik:0000000001',
      release_id:latest,view:'latest_restated',known_through:null}),env);
    const c=await later.json();
    assert.equal(c.positions[0].accession,amendment);
    assert.equal(c.positions[0].initial_public_filing_date,'2026-05-27');
    assert.equal(c.positions[0].source_revision,'replace');
    assert.equal(c.positions[0].last_position_update_filing_date,'2026-08-05');
    assert.equal(c.positions[0].source_cutoff_date,undefined);
  } finally {db.close();}
});

test('history CSV exports the same fund page and isolates rollback from current',async()=>{
  const {db,env}=database();
  try {
    const options={lane:'fund',reporter_id:'series:S000000001',ticker:null};
    const csv=await worker.fetch(request(options,'history.csv'),env);
    assert.equal(csv.status,200);
    assert.match(csv.headers.get('Content-Type'),/^text\/csv/);
    const text=await csv.text();
    assert.match(text,/initial_public_filing_date/);
    assert.match(text,/archive_evidence_sha256/);
    assert.match(text,new RegExp(archiveEvidence));
    assert.match(text,/"'=Example report"/);
    assert.match(text,/series:S000000001/);
    const page=await worker.fetch(request({},'history.csv'),env);
    assert.ok(page.headers.get('X-Ownership-Next-Cursor'));
    db.prepare('UPDATE ownership_history_releases SET enabled=0 WHERE release_id=?').run(pin);
    assert.equal((await worker.fetch(request(options),env)).status,404);
    assert.equal((await worker.fetch(request({release_id:latest,known_through:null,
      view:'latest_restated',lane:'fund'}),env)).status,200);
    assert.equal(db.prepare("SELECT release_id FROM ownership_releases WHERE status='active'").get().release_id,'current');
  } finally {db.close();}
});

test('rejects cutoffs and cross-scope cursors, and holds missing row provenance',async()=>{
  const {db,env}=database();
  try {
    const first=await worker.fetch(request(),env);
    const pointer=(await first.json()).next_cursor;
    for (const options of [
      {release_id:null}, {portfolio_date:'2026-02-30'}, {known_through:null},
      {known_through:'2026-03-01'}, {lane:'fund',cursor:pointer}, {limit:'251'},
    ]) assert.equal((await worker.fetch(request(options),env)).status,400);
    assert.equal((await worker.fetch(request({known_through:'2026-05-26'}),env)).status,404);
    const incomplete=await worker.fetch(request({release_id:latest,view:'latest_restated',
      known_through:null,ticker:null,reporter_id:'cik:0000000002'}),env);
    assert.equal(incomplete.status,503);
    const empty=await worker.fetch(request({ticker:'SPGI'}),env);
    assert.equal(empty.status,200);
    assert.deepEqual((await empty.json()).positions,[]);
  } finally {db.close();}
});

test('history distinguishes reviewed empty, unsupported and incomplete scopes',async()=>{
  const {db,env}=database();
  try {
    for (const path of ['history','history.csv']) {
      const empty=await worker.fetch(request({ticker:'SPGI'},path),env);
      assert.equal(empty.status,200);
      if (path==='history') assert.deepEqual((await empty.json()).positions,[]);
      assert.equal((await worker.fetch(request({ticker:'AAPL'},path),env)).status,404);
      assert.equal((await worker.fetch(request({ticker:null,reporter_id:'cik:0000000003'},path),env)).status,404);
    }
    db.prepare('UPDATE ownership_history_scopes SET scope_evidence_sha256=? WHERE release_id=? AND scope_id=?')
      .run('f'.repeat(64),pin,securities.SPGI);
    assert.equal((await worker.fetch(request({ticker:'SPGI'}),env)).status,503);
    db.prepare('DELETE FROM ownership_history_source_dates WHERE release_id=? AND lane=? AND source_row=?').run(pin,'firm',10);
    db.prepare('DELETE FROM ownership_positions WHERE release_id=? AND lane=? AND source_row=?').run(pin,'firm',10);
    for (const path of ['history','history.csv']) {
      assert.equal((await worker.fetch(request({},path),env)).status,503);
      assert.equal((await worker.fetch(request({ticker:null,reporter_id:'cik:0000000001'},path),env)).status,503);
    }
  } finally {db.close();}
});

test('latest reported resolves only one enabled reviewed release and preserves the current pointer', async () => {
  const {db,env}=database();
  const options={release_id:null,view:null,known_through:null,lane:'fund'};
  try {
    const page=await worker.fetch(request(options,'latest-reported'),env);
    assert.equal(page.status,200);
    const first=await page.json();
    assert.equal(first.release_id,latest);
    assert.equal(first.portfolio_date,period);
    assert.equal(first.view,'latest_restated');
    assert.equal(first.positions[0].reporter_id,'series:S000000001');
    const fund=await worker.fetch(request({...options,ticker:null,reporter_id:'series:S000000001'},'latest-reported.csv'),env);
    assert.equal(fund.status,200);
    assert.equal(fund.headers.get('X-Ownership-Release-Id'),latest);
    assert.match(await fund.text(),/series:S000000001/);
    for (const invalid of [{portfolio_date:null},{view:'knowledge_as_of'},{known_through:'2026-05-27'},
      {cursor:latest+'/fund/KDP/'+original+':1'}]) {
      assert.equal((await worker.fetch(request({...options,...invalid},'latest-reported'),env)).status,400);
    }
    assert.equal((await worker.fetch(request({...options,ticker:'AAPL'},'latest-reported'),env)).status,404);
    assert.equal((await worker.fetch(request({...options,view:'latest_restated'}),env)).status,400);

    const second=['fund',securities.KDP,'series:S000000001','=Example report',period,'2','10',original,2,'2026-05-27',url];
    const dateFields=['2026-05-27T18:00:00+00:00','2026-05-27','original',digest,'2026-05-27',original,null];
    const latestMetadata=signedMetadata(latest,'latest_restated','2026-08-05');
    db.prepare('INSERT INTO ownership_positions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)').run(latest,...second);
    db.prepare('INSERT INTO ownership_history_source_dates VALUES (?,?,?,?,?,?,?,?,?,?,?,?)')
      .run(latest,'fund',original,2,...dateFields,evidenceDigest([latestMetadata,...second,...dateFields]));
    const scopeUpdate=db.prepare(`UPDATE ownership_history_scopes SET position_rows=2,scope_evidence_sha256=?
      WHERE release_id=? AND lane='fund' AND scope_type=? AND scope_id=?`);
    for (const [type,id] of [['security',securities.KDP],['reporter','series:S000000001']]) {
      scopeUpdate.run(evidenceDigest([latestMetadata,'fund',type,id,2]),latest,type,id);
    }
    const pinnedPage=await (await worker.fetch(request(options,'latest-reported'),env)).json();
    assert.equal(pinnedPage.next_cursor,latest+'/fund/KDP/'+original+':1');
    const next=await worker.fetch(request({...options,release_id:latest,cursor:pinnedPage.next_cursor},'latest-reported'),env);
    assert.equal(next.status,200);
    assert.deepEqual((await next.json()).positions.map(row=>row.source_row),[2]);

    const another='canonical-'+'d'.repeat(64);
    const anotherMetadata=signedMetadata(another,'latest_restated','2026-08-05');
    db.prepare("INSERT INTO ownership_releases VALUES (?,?,?,?,?,'staged')")
      .run(another,digest,another.slice(10),period,'2026-08-05');
    db.prepare("INSERT INTO ownership_history_releases VALUES (?,'latest_restated',?,1,?,?)")
      .run(another,'2026-08-05',anotherMetadata,archiveEvidence);
    db.prepare('INSERT INTO ownership_history_scopes VALUES (?,?,?,?,?,?)')
      .run(another,'fund','security',securities.KDP,0,evidenceDigest([anotherMetadata,'fund','security',securities.KDP,0]));
    assert.equal((await worker.fetch(request(options,'latest-reported'),env)).status,409);
    assert.equal((await worker.fetch(request({...options,release_id:latest},'latest-reported'),env)).status,200);

    db.prepare('UPDATE ownership_history_releases SET enabled=0 WHERE release_id IN (?,?)').run(latest,another);
    assert.equal((await worker.fetch(request(options,'latest-reported'),env)).status,404);
    assert.equal(db.prepare("SELECT release_id FROM ownership_releases WHERE status='active'").get().release_id,'current');
  } finally {db.close();}
});

function rehashFirstRow(db) {
  const row = db.prepare(`
    SELECT p.lane,p.security_id,p.reporter_id,p.reporter_name,p.report_period,p.shares,p.value_usd,
           p.accession,p.source_row,p.filing_date,p.source_url,s.accepted_at,s.knowledge_date,
           s.source_revision,s.normalized_sha256,s.initial_public_filing_date,
           s.initial_public_filing_accession,s.last_position_update_filing_date
    FROM ownership_positions p JOIN ownership_history_source_dates s USING (release_id,lane,accession,source_row)
    WHERE p.release_id=? AND p.lane='firm' AND p.source_row=2
  `).get(pin);
  db.prepare(`UPDATE ownership_history_source_dates SET position_evidence_sha256=?
    WHERE release_id=? AND lane='firm' AND source_row=2`).run(
    evidenceDigest([signedMetadata(pin,'knowledge_as_of','2026-05-27'),...Object.values(row)]),pin);
}

test('history JSON and CSV fail closed on inconsistent chronology, release pins and position content', async t => {
  const cases = [
    ['after knowledge cutoff', 'accepted_at', '2026-05-28T16:00:00+00:00', true],
    ['malformed timestamp', 'accepted_at', 'not-a-date', true],
    ['naive timestamp', 'accepted_at', '2026-05-27T18:00:00', true],
    ['impossible calendar day', 'accepted_at', '2026-04-31T18:00:00Z', true],
    ['unverified initial date', 'initial_public_filing_date', '2026-06-01', true],
    ['last update after cutoff', 'last_position_update_filing_date', '2026-06-01', true],
    ['last update before initial', 'last_position_update_filing_date', '2026-04-20', true],
    ['edits a plausible instant without matching evidence', 'accepted_at', '2026-05-27T18:31:00Z', false],
  ];
  for (const [name,column,value,rehash] of cases) {
    await t.test(name, async () => {
      const {db,env}=database();
      try {
        db.prepare(`UPDATE ownership_history_source_dates SET ${column}=?
          WHERE release_id=? AND lane='firm' AND source_row=2`).run(value,pin);
        if (rehash) rehashFirstRow(db);
        for (const path of ['history','history.csv']) {
          const response=await worker.fetch(request({},path),env);
          assert.equal(response.status,503);
          assert.equal((await response.json()).error,'historical provenance incomplete');
        }
      } finally {db.close();}
    });
  }
  for (const [table,column,value,scope] of [
    ['ownership_releases','audit_sha256','bad',''],
    ['ownership_releases','audit_sha256','f'.repeat(64),''],
    ['ownership_releases','source_database_sha256','f'.repeat(64),''],
    ['ownership_history_releases','archive_evidence_sha256','f'.repeat(64),''],
    ['ownership_positions','value_usd','11'," AND lane='firm' AND source_row=10"],
  ]) {
    await t.test(column+' '+value.slice(0,3),async()=>{
      const {db,env}=database();
      try {
        db.prepare(`UPDATE ${table} SET ${column}=? WHERE release_id=?${scope}`).run(value,pin);
        for (const path of ['history','history.csv']) {
          assert.equal((await worker.fetch(request({},path),env)).status,503);
        }
        assert.equal(db.prepare("SELECT release_id FROM ownership_releases WHERE status='active'").get().release_id,'current');
      } finally {db.close();}
    });
  }
});

test('history cutoff uses the New York acceptance day and the official date',async()=>{
  const {db,env}=database();
  try {
    const update=db.prepare(`UPDATE ownership_history_source_dates SET accepted_at=?
      WHERE release_id=? AND lane='firm' AND source_row=2`);
    for (const accepted of ['2026-05-28T03:59:59.999999Z','2026-05-26T21:00:00-04:00']) {
      update.run(accepted,pin);
      rehashFirstRow(db);
      const response=await worker.fetch(request(),env);
      assert.equal(response.status,200);
      const first=(await response.json()).positions[0];
      assert.equal(first.accepted_at,accepted);
      assert.equal(first.knowledge_date,'2026-05-27');
    }
    update.run('2026-05-28T04:00:00Z',pin);
    rehashFirstRow(db);
    assert.equal((await worker.fetch(request(),env)).status,503);
  } finally {db.close();}
});
