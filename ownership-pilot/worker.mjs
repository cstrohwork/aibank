// Read-only, bounded public SEC filing pilot. No raw archives or admin endpoints.
const securities = Object.freeze({
  AAPL: 'cusip:037833100', KDP: 'cusip:49271V100',
  NVDA: 'cusip:67066G104', SPGI: 'cusip:78409V104',
});
const maxPageSize = 250;
const reporterSearchLimit = 25;
const queryFields = ['ticker', 'reporter_id', 'lane', 'limit', 'release_id', 'cursor'];
const cursorPattern = /^([0-9]{10}-[0-9]{2}-[0-9]{6}):([1-9][0-9]{0,14})$/;
const reporterPatterns = {
  firm: /^cik:(?!0{10})[0-9]{10}$/,
  fund: /^(?:series:S(?!0{9})[0-9]{9}|fund:lei:(?!0{20})[A-Z0-9]{20}|fund:registrant:(?!0{10})[0-9]{10})$/,
};
const origins = new Set(['https://ainvestmentbank.ai','https://www.ainvestmentbank.ai']);

function positionRequest(params, releasePin) {
  if (params.has('ticker') === params.has('reporter_id')) return null;
  const ticker = params.get('ticker'), reporterId = params.get('reporter_id'), lane = params.get('lane');
  if (!Object.hasOwn(reporterPatterns, lane) ||
      (ticker !== null ? !Object.hasOwn(securities, ticker) : !reporterPatterns[lane].test(reporterId))) {
    return null;
  }
  const scope = lane + '/' + (ticker ?? reporterId) + '/';
  const max = params.get('limit') ?? String(maxPageSize);
  const cursorValue = params.get('cursor');
  const cursorPrefix = releasePin + '/' + scope;
  const cursor = releasePin && cursorValue?.startsWith(cursorPrefix) ?
    cursorPattern.exec(cursorValue.slice(cursorPrefix.length)) : null;
  if (!/^[1-9][0-9]{0,2}$/.test(max) || Number(max) > maxPageSize || (cursorValue !== null && (!releasePin || !cursor))) {
    return null;
  }
  return {ticker, reporterId, lane, scope, cursor, limit: Number(max)};
}

async function releaseCoverage(db, meta) {
  const approved = Object.entries(securities);
  const placeholders = approved.map(() => '(?, ?)').join(', ');
  const hasLane = lane => `EXISTS (
    SELECT 1 FROM ownership_positions p
    WHERE p.release_id = scope.release_id AND p.report_period = scope.report_period
      AND p.security_id = approved.security_id AND p.lane = '${lane}'
  ) AS ${lane}`;
  const result = await db.prepare(`
    WITH approved(ticker, security_id) AS (VALUES ${placeholders}),
         scope(release_id, report_period) AS (VALUES (?, ?))
    SELECT ticker, security_id, ${hasLane('firm')}, ${hasLane('fund')}
    FROM approved CROSS JOIN scope ORDER BY ticker
  `).bind(...approved.flat(), meta.release_id, meta.report_period).all();
  return result.results.map(({ticker, security_id, firm, fund}) => ({
    ticker, security_id, firm: firm === 1, fund: fund === 1,
  }));
}

async function releaseCoverageCounts(db, meta) {
  const approved = Object.entries(securities);
  const placeholders = approved.map(() => '(?, ?)').join(', ');
  const result = await db.prepare(`
    WITH approved(ticker, security_id) AS (VALUES ${placeholders}),
         lanes(lane) AS (VALUES ('firm'), ('fund'))
    SELECT approved.ticker, approved.security_id, lanes.lane,
           COUNT(p.accession) AS position_rows,
           COUNT(DISTINCT p.reporter_id) AS distinct_reporters,
           COUNT(DISTINCT p.accession) AS distinct_filings
    FROM approved CROSS JOIN lanes
    LEFT JOIN ownership_positions p ON p.release_id = ? AND p.report_period = ?
       AND p.security_id = approved.security_id AND p.lane = lanes.lane
    GROUP BY approved.ticker, approved.security_id, lanes.lane
    ORDER BY approved.ticker, lanes.lane
  `).bind(...approved.flat(), meta.release_id, meta.report_period).all();
  const issuers = new Map(approved.map(([ticker, security_id]) =>
    [ticker, {ticker, security_id, firm:false, fund:false, counts:{}}]));
  for (const {ticker, lane, position_rows, distinct_reporters, distinct_filings} of result.results) {
    const issuer = issuers.get(ticker);
    issuer[lane] = position_rows > 0;
    issuer.counts[lane] = {position_rows, distinct_reporters, distinct_filings};
  }
  return [...issuers.values()].sort((a,b) => a.ticker.localeCompare(b.ticker));
}

async function searchReporters(db, meta, lane, query) {
  const result = await db.prepare(`
    SELECT reporter_id, MIN(reporter_name) AS reporter_name
    FROM ownership_positions
    WHERE release_id=? AND lane=? AND report_period=?
      AND (instr(lower(reporter_name), lower(?)) > 0 OR lower(reporter_id) = lower(?))
    GROUP BY reporter_id
    ORDER BY reporter_name COLLATE NOCASE, reporter_id LIMIT ?
  `).bind(meta.release_id, lane, meta.report_period, query, query, reporterSearchLimit + 1).all();
  return {reporters: result.results.slice(0,reporterSearchLimit), truncated: result.results.length > reporterSearchLimit};
}

// Full-market SEC read assets are immutable public release files, never arbitrary proxy destinations.
const marketRoot='https://github.com/cstrohwork/aibank/releases/download/';
const marketPointer='https://raw.githubusercontent.com/cstrohwork/aibank/main/CapitalSignal/data/ownership_market/manifest.json';
const marketTag=/^ownership-market-[0-9]{8}-[0-9a-f]{16}$/;
const marketAsset=/^(?:catalog\.json\.gz|[sr]-[0-9a-f][0-3]\.json\.gz)$/;
async function marketResponse(url,headers,reply) {
  if(url.pathname==='/ownership/v2/manifest'){
    if(url.search) return reply({error:'unexpected market manifest parameters'},400);
    try{
      const upstream=await fetch(marketPointer,{cf:{cacheTtl:60,cacheEverything:true}});
      if(!upstream.ok)return reply({error:'full-market generation not published yet'},503);
      const data=await upstream.json();
      if(data.schema_version!==1||!marketTag.test(data.tag)||!data.assets||!data.published||!data.distinct_securities)return reply({error:'invalid market manifest'},503);
      return reply(data);
    }catch{return reply({error:'market manifest unavailable'},503);}
  }
  const params=url.searchParams;
  if([...params.keys()].some(k=>!['tag','asset'].includes(k)||params.getAll(k).length!==1)||
     !marketTag.test(params.get('tag')||'')||!marketAsset.test(params.get('asset')||''))return reply({error:'invalid market asset'},400);
  try{
    const upstream=await fetch(marketRoot+params.get('tag')+'/'+params.get('asset'),{redirect:'follow'});
    if(!upstream.ok)return reply({error:'market asset unavailable'},503);
    const size=Number(upstream.headers.get('Content-Length'));
    if(size>100000000)return reply({error:'market asset exceeds bound'},503);
    return new Response(upstream.body,{headers:{...headers,'Content-Type':'application/octet-stream','Cache-Control':'public,max-age=31536000,immutable'}});
  }catch{return reply({error:'market asset unavailable'},503);}
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url), origin = request.headers.get('Origin');
    const headers = {'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Vary':'Origin'};
    if (origin && origins.has(origin)) headers['Access-Control-Allow-Origin'] = origin;
    const reply = (body,status=200) => new Response(JSON.stringify(body),{status,headers});
    if (origin && !origins.has(origin)) return reply({error:'origin not supported'},403);
    if (request.method !== 'GET') return reply({error:'method not allowed'},405);
    if (url.pathname === '/ownership/v2/manifest' || url.pathname === '/ownership/v2/asset') return marketResponse(url,headers,reply);
    const coverageRoute = url.pathname === '/ownership/v1/coverage';
    const reporterRoute = url.pathname === '/ownership/v1/reporters';
    if (!coverageRoute && !reporterRoute && url.pathname !== '/ownership/v1/positions') return reply({error:'not found'},404);
    const params = url.searchParams;
    const allowedFields = coverageRoute ? ['release_id', 'include_counts']
      : reporterRoute ? ['release_id', 'lane', 'q'] : queryFields;
    if ([...params.keys()].some(key => !allowedFields.includes(key) || params.getAll(key).length !== 1)) {
      return reply({error:'invalid ownership query'},400);
    }
    const counts = params.get('include_counts');
    if (counts !== null && counts !== '1') return reply({error:'invalid coverage count option'},400);
    const releasePin = params.get('release_id');
    if (releasePin !== null && !/^[a-z0-9-]{1,128}$/.test(releasePin)) return reply({error:'invalid release pin'},400);
    const searchLane = params.get('lane');
    const searchQuery = params.get('q')?.trim();
    if (reporterRoute && (!Object.hasOwn(reporterPatterns,searchLane) || !searchQuery ||
        searchQuery.length < 2 || searchQuery.length > 80 || /[\x00-\x1f\x7f]/.test(searchQuery))) {
      return reply({error:'invalid reporter search'},400);
    }
    const position = coverageRoute || reporterRoute ? null : positionRequest(params, releasePin);
    if (!coverageRoute && !reporterRoute && position === null) return reply({error:'invalid ownership page'},400);
    try {
      const release = await env.OWNERSHIP_DB.prepare("SELECT release_id,report_period,published_at FROM ownership_releases WHERE status='active' LIMIT 2").all();
      if (release.results.length!==1) return reply({error:'no unique active release'},503);
      const meta=release.results[0];
      if (releasePin !== null && releasePin !== meta.release_id) {
        return reply({error:'ownership release changed; restart pagination'},409);
      }
      if (coverageRoute) {
        const issuers = counts === '1' ? await releaseCoverageCounts(env.OWNERSHIP_DB, meta)
          : await releaseCoverage(env.OWNERSHIP_DB, meta);
        return reply({release_id: meta.release_id, period: meta.report_period, issuers});
      }
      if (reporterRoute) {
        const matches = await searchReporters(env.OWNERSHIP_DB, meta, searchLane, searchQuery);
        return reply({release_id:meta.release_id, period:meta.report_period, lane:searchLane, ...matches});
      }
      const {ticker, reporterId, lane, scope, cursor, limit} = position;
      const args = [meta.release_id,lane,ticker === null ? reporterId : securities[ticker],meta.report_period];
      if (cursor) args.push(cursor[1],Number(cursor[2]));
      const after = cursor ? ' AND (accession, source_row) > (?, ?)' : '';
      const filter = ticker === null ? 'reporter_id' : 'security_id';
      const security = ticker === null ? 'security_id,' : '';
      const result = await env.OWNERSHIP_DB.prepare(
        'SELECT ' + security + 'reporter_id,reporter_name,shares,value_usd,accession,source_row,filing_date,source_url ' +
        'FROM ownership_positions WHERE release_id=? AND lane=? AND ' + filter + '=? AND report_period=?' +
        after + ' ORDER BY accession,source_row LIMIT ?'
      ).bind(...args,limit + 1).all();
      const positions = result.results.slice(0,limit);
      const last = positions.at(-1);
      const next_cursor = result.results.length > limit ? meta.release_id + '/' + scope + last.accession + ':' + last.source_row : null;
      const selection = ticker === null ? {reporter_id: reporterId} : {ticker};
      return reply({...selection,lane,period:meta.report_period,release_id:meta.release_id,published_at:meta.published_at,coverage:'Selected archived normalized SEC filings; not a complete register or independently reconciled to raw SEC originals. Firm and fund rows overlap and must not be combined. Multiple source lines may represent one reporter.',positions,next_cursor});
    } catch {return reply({error:'ownership pilot unavailable'},503);}
  }
};
