// Read-only, bounded public SEC filing pilot. No raw archives or admin endpoints.
const securities = Object.freeze({NVDA:'cusip:67066G104',KDP:'cusip:49271V100',AAPL:'cusip:037833100'});
const maxPageSize = 250;
const queryFields = ['ticker', 'lane', 'limit', 'release_id', 'cursor'];
const cursorPattern = /^([0-9]{10}-[0-9]{2}-[0-9]{6}):([1-9][0-9]{0,14})$/;
const origins = new Set(['https://ainvestmentbank.ai','https://www.ainvestmentbank.ai']);
export default {
  async fetch(request, env) {
    const url = new URL(request.url), origin = request.headers.get('Origin');
    const headers = {'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Vary':'Origin'};
    if (origin && origins.has(origin)) headers['Access-Control-Allow-Origin'] = origin;
    const reply = (body,status=200) => new Response(JSON.stringify(body),{status,headers});
    if (origin && !origins.has(origin)) return reply({error:'origin not supported'},403);
    if (request.method !== 'GET') return reply({error:'method not allowed'},405);
    if (url.pathname !== '/ownership/v1/positions') return reply({error:'not found'},404);
    const params = url.searchParams;
    if ([...params.keys()].some(key => !queryFields.includes(key) || params.getAll(key).length !== 1) ||
        !params.has('ticker') || !params.has('lane')) return reply({error:'invalid ownership query'},400);
    const max = params.get('limit') ?? String(maxPageSize);
    const releasePin = params.get('release_id');
    const cursor = params.has('cursor') ? cursorPattern.exec(params.get('cursor')) : null;
    if (!/^[1-9][0-9]{0,2}$/.test(max) || Number(max) > maxPageSize ||
        (releasePin !== null && !/^[a-z0-9-]{1,128}$/.test(releasePin)) ||
        (params.has('cursor') && (!releasePin || !cursor))) return reply({error:'invalid ownership page'},400);
    const limit = Number(max);
    const ticker=url.searchParams.get('ticker'), lane=url.searchParams.get('lane');
    if (!Object.hasOwn(securities,ticker) || !['firm','fund'].includes(lane)) return reply({error:'release supports NVDA/KDP/AAPL and firm/fund'},400);
    try {
      const release = await env.OWNERSHIP_DB.prepare("SELECT release_id,report_period,published_at FROM ownership_releases WHERE status='active' LIMIT 2").all();
      if (release.results.length!==1) return reply({error:'no unique active release'},503);
      const meta=release.results[0];
      if (releasePin !== null && releasePin !== meta.release_id) {
        return reply({error:'ownership release changed; restart pagination'},409);
      }
      const args = [meta.release_id,lane,securities[ticker],meta.report_period];
      if (cursor) args.push(cursor[1],Number(cursor[2]));
      const after = cursor ? ' AND (accession, source_row) > (?, ?)' : '';
      const result = await env.OWNERSHIP_DB.prepare(
        'SELECT reporter_id,reporter_name,shares,value_usd,accession,source_row,filing_date,source_url ' +
        'FROM ownership_positions WHERE release_id=? AND lane=? AND security_id=? AND report_period=?' +
        after + ' ORDER BY accession,source_row LIMIT ?'
      ).bind(...args,limit + 1).all();
      const positions = result.results.slice(0,limit);
      const last = positions.at(-1);
      const next_cursor = result.results.length > limit ? last.accession + ':' + last.source_row : null;
      return reply({ticker,lane,period:meta.report_period,release_id:meta.release_id,published_at:meta.published_at,coverage:'Selected archived normalized SEC filings; not a complete register or independently reconciled to raw SEC originals. Firm and fund rows overlap and must not be combined. Multiple source lines may represent one reporter.',positions,next_cursor});
    } catch {return reply({error:'ownership pilot unavailable'},503);}
  }
};
