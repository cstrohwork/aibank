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

const historicalFields = [...queryFields, 'portfolio_date', 'view', 'known_through'];
const historicalColumns = [
  'lane', 'security_id', 'reporter_id', 'reporter_name', 'portfolio_date', 'release_id',
  'view', 'source_cutoff_date', 'source_database_sha256', 'audit_sha256', 'archive_evidence_sha256', 'coverage',
  'shares', 'value_usd', 'accession', 'source_row', 'public_filing_date', 'source_url',
  'accepted_at', 'knowledge_date', 'source_revision', 'normalized_sha256', 'initial_public_filing_date',
  'initial_public_filing_accession', 'last_position_update_filing_date',
];
const historicalCoverage = 'Reviewed bounded historical slice. Missing verified dates are null. Firm and fund disclosures overlap.';
const digestPattern = /^[a-f0-9]{64}$/;
const accessionPattern = /^[0-9]{10}-[0-9]{2}-[0-9]{6}$/;
const acceptancePattern = /^(\d{4}-\d{2}-\d{2})T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)$/;
const secDay = new Intl.DateTimeFormat('en-US', {
  timeZone:'America/New_York', calendar:'iso8601', numberingSystem:'latn',
  year:'numeric', month:'2-digit', day:'2-digit',
});
const evidenceEncoder = new TextEncoder();

function calendarDate(value) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value ?? '')) return false;
  const ms = Date.parse(value);
  return Number.isFinite(ms) && new Date(ms).toISOString().slice(0, 10) === value;
}

async function evidenceDigest(fields) {
  const bytes = await crypto.subtle.digest('SHA-256', evidenceEncoder.encode(JSON.stringify(fields)));
  return Array.from(new Uint8Array(bytes), byte => byte.toString(16).padStart(2,'0')).join('');
}

async function validHistoryRow(row, meta, metadata) {
  const {lane,security_id,reporter_id,reporter_name,shares,value_usd,accession,source_row,
    public_filing_date,source_url,accepted_at,knowledge_date,source_revision,normalized_sha256,
    initial_public_filing_date:initial,initial_public_filing_accession:initialAccession,
    last_position_update_filing_date:last,position_evidence_sha256} = row;
  const {portfolio_date,source_cutoff_date} = meta;
  const acceptance = acceptancePattern.exec(accepted_at ?? '');
  const instant = Date.parse(accepted_at);
  if (!acceptance || !calendarDate(acceptance[1]) || !Number.isFinite(instant) ||
      !calendarDate(public_filing_date) || public_filing_date < portfolio_date ||
      !['original','replace','add','unknown'].includes(source_revision) ||
      !digestPattern.test(normalized_sha256 ?? '') ||
      (initial === null ? initialAccession !== null :
        !calendarDate(initial) || initial < portfolio_date || initial > public_filing_date ||
        !accessionPattern.test(initialAccession ?? '') ||
        (initialAccession === accession && initial !== public_filing_date)) ||
      (last !== null && (!calendarDate(last) || last < (initial ?? portfolio_date) ||
        last > public_filing_date))) return false;
  const parts = Object.fromEntries(secDay.formatToParts(instant).map(({type,value}) => [type,value]));
  const acceptedDay = [parts.year.padStart(4,'0'), parts.month, parts.day].join('-');
  if (knowledge_date !== (public_filing_date > acceptedDay ? public_filing_date : acceptedDay) ||
      knowledge_date > source_cutoff_date) return false;
  return position_evidence_sha256 === await evidenceDigest([
    metadata, lane, security_id, reporter_id, reporter_name, portfolio_date, shares, value_usd,
    accession, source_row, public_filing_date, source_url, accepted_at, knowledge_date, source_revision,
    normalized_sha256, initial, initialAccession, last,
  ]);
}

function exportCell(value) {
  return '"' + String(value ?? '').replace(/^[\s]*[=+\-@\t\r]/, "'$&").replaceAll('"','""') + '"';
}

async function historyResponse(url, db, headers, reply, {latestReported = false} = {}) {
  const params = url.searchParams;
  if ([...params.keys()].some(key => !historicalFields.includes(key) || params.getAll(key).length !== 1) ||
      (latestReported && (params.has('view') || params.has('known_through')))) {
    return reply({error:'invalid history query'},400);
  }
  const pin = params.get('release_id'), portfolio = params.get('portfolio_date');
  const view = latestReported ? 'latest_restated' : params.get('view'), known = params.get('known_through');
  const position = positionRequest(params, pin);
  const resolve = latestReported && pin === null;
  if ((!resolve && !/^canonical-[a-f0-9]{64}$/.test(pin ?? '')) || !calendarDate(portfolio) || portfolio < '2025-12-31' ||
      !position || !['knowledge_as_of','latest_restated'].includes(view) ||
      (view === 'knowledge_as_of' ? !calendarDate(known) || known < portfolio : known !== null)) {
    return reply({error:'invalid historical scope'},400);
  }

  const {ticker, reporterId, lane, scope, cursor, limit} = position;
  const scopeType = ticker === null ? 'reporter' : 'security';
  const scopeId = ticker === null ? reporterId : securities[ticker];
  const filter = scopeType + '_id';
  const after = cursor ? 'WHERE (p.accession,p.source_row) > (?,?)' : '';
  const scopeValues = [lane, scopeType, scopeId];
  const bound = [...(resolve ? [] : [pin]), portfolio, view, known, known,
    ...(resolve ? scopeValues : []), ...scopeValues];
  const releaseGuard = resolve ? '' : 'r.release_id=? AND';
  const scopeGuard = resolve ? `AND EXISTS (SELECT 1 FROM ownership_history_scopes s
    WHERE s.release_id=r.release_id AND s.lane=? AND s.scope_type=? AND s.scope_id=?)` : '';
  if (cursor) bound.push(cursor[1], Number(cursor[2]));

  // Compare the whole scope and read its page in the same database snapshot.
  try {
    const found = await db.prepare(`
      WITH released AS (
        SELECT r.release_id,r.report_period AS portfolio_date,r.source_database_sha256,r.audit_sha256,
               h.view_name AS view,h.cutoff_date AS source_cutoff_date,h.metadata_sha256,h.archive_evidence_sha256
        FROM ownership_releases r JOIN ownership_history_releases h USING (release_id)
        WHERE ${releaseGuard} r.report_period=? AND h.view_name=?
          AND (? IS NULL OR h.cutoff_date=?) AND h.enabled=1 AND r.status<>'active'
          ${scopeGuard}
        LIMIT 2
      ), identified AS (
        SELECT COUNT(*) AS release_matches FROM released
      ), selected_scope AS (
        SELECT s.release_id,s.lane,s.scope_id,s.position_rows AS scope_expected_rows,s.scope_evidence_sha256,
               (SELECT COUNT(*) FROM ownership_positions p
                WHERE p.release_id=s.release_id AND p.report_period=r.portfolio_date
                  AND p.lane=s.lane AND p.${filter}=s.scope_id) AS scope_observed_rows
        FROM released r JOIN ownership_history_scopes s USING (release_id)
        WHERE s.lane=? AND s.scope_type=? AND s.scope_id=?
      ), page AS (
        SELECT p.lane,p.security_id,p.reporter_id,p.reporter_name,p.shares,p.value_usd,
               p.accession,p.source_row,p.filing_date AS public_filing_date,p.source_url,
               s.accepted_at,s.knowledge_date,s.source_revision,s.normalized_sha256,s.initial_public_filing_date,
               s.initial_public_filing_accession,s.last_position_update_filing_date,s.position_evidence_sha256
        FROM released r JOIN ownership_positions p
          ON p.release_id=r.release_id AND p.report_period=r.portfolio_date
        JOIN identified i ON i.release_matches=1
        JOIN selected_scope proof
          ON proof.release_id=p.release_id AND proof.lane=p.lane AND proof.scope_id=p.${filter}
        LEFT JOIN ownership_history_source_dates s
          ON s.release_id=p.release_id AND s.lane=p.lane AND s.accession=p.accession AND s.source_row=p.source_row
        ${after}
        ORDER BY p.accession,p.source_row LIMIT ?
      )
      SELECT released.*, identified.release_matches, selected_scope.scope_expected_rows, selected_scope.scope_observed_rows,
             selected_scope.scope_evidence_sha256, page.*
      FROM released CROSS JOIN identified LEFT JOIN selected_scope USING (release_id) LEFT JOIN page ON 1
      ORDER BY page.accession,page.source_row
    `).bind(...bound,limit + 1).all();
    if (!found.results.length) return reply({error:'historical release unavailable'},404);
    if (found.results[0].release_matches !== 1) return reply({error:'multiple reviewed releases require a release_id'},409);
    const {release_id,portfolio_date,view: resolvedView,source_cutoff_date,source_database_sha256,audit_sha256,
      archive_evidence_sha256,metadata_sha256,scope_expected_rows,scope_observed_rows,
      scope_evidence_sha256} = found.results[0];
    if (scope_expected_rows === null) return reply({error:'historical scope unavailable'},404);
    const meta = {release_id,portfolio_date,view:resolvedView,source_cutoff_date,source_database_sha256,audit_sha256,
      archive_evidence_sha256,coverage:historicalCoverage};
    if (!calendarDate(source_cutoff_date) || source_cutoff_date < portfolio ||
        !/^canonical-[a-f0-9]{64}$/.test(release_id) || audit_sha256 !== release_id.slice('canonical-'.length) ||
        !digestPattern.test(source_database_sha256 ?? '') ||
        !digestPattern.test(archive_evidence_sha256 ?? '') ||
        metadata_sha256 !== await evidenceDigest([release_id,portfolio,resolvedView,source_cutoff_date,
          source_database_sha256,audit_sha256,archive_evidence_sha256]) ||
        !Number.isSafeInteger(scope_expected_rows) || scope_expected_rows < 0 ||
        scope_expected_rows !== scope_observed_rows ||
        scope_evidence_sha256 !== await evidenceDigest([metadata_sha256,lane,scopeType,scopeId,scope_expected_rows]) ||
        (await Promise.all(found.results.filter(row => row.accession !== null)
          .map(row => validHistoryRow(row,meta,metadata_sha256)))).includes(false)) {
      return reply({error:'historical provenance incomplete'},503);
    }
    const page = found.results.filter(row => row.accession !== null).slice(0,limit);
    const last = page.at(-1);
    const next_cursor = found.results.length > limit ? release_id + '/' + scope + last.accession + ':' + last.source_row : null;
    if (url.pathname.endsWith('.csv')) {
      const csvHeaders = {...headers,'Content-Type':'text/csv; charset=utf-8',
        'Content-Disposition':'attachment; filename="ownership-history.csv"',
        'Access-Control-Expose-Headers':'X-Ownership-Next-Cursor'};
      if (latestReported) {
        csvHeaders['X-Ownership-Release-Id'] = release_id;
        csvHeaders['Access-Control-Expose-Headers'] += ', X-Ownership-Release-Id';
      }
      if (next_cursor) csvHeaders['X-Ownership-Next-Cursor'] = next_cursor;
      return new Response([historicalColumns.join(','),...page.map(row =>
        historicalColumns.map(key => exportCell(meta[key] ?? row[key])).join(','))].join('\r\n') + '\r\n',
        {headers:csvHeaders});
    }
    const positions = page.map(row => {
      const {release_id,portfolio_date,view,source_cutoff_date,source_database_sha256,audit_sha256,
        archive_evidence_sha256,metadata_sha256,position_evidence_sha256,scope_expected_rows,scope_observed_rows,
        scope_evidence_sha256,release_matches,...fields} = row;
      return fields;
    });
    const selection = ticker === null ? {reporter_id:reporterId} : {ticker};
    return reply({...meta,...selection,lane,positions,next_cursor});
  } catch {
    return reply({error:'ownership history unavailable'},503);
  }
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
    if (url.pathname === '/ownership/v1/history' || url.pathname === '/ownership/v1/history.csv') {
      return historyResponse(url,env.OWNERSHIP_DB,headers,reply);
    }
    if (url.pathname === '/ownership/v1/latest-reported' || url.pathname === '/ownership/v1/latest-reported.csv') {
      return historyResponse(url,env.OWNERSHIP_DB,headers,reply,{latestReported:true});
    }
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
