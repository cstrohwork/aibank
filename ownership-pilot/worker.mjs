// Read-only, bounded public SEC filing pilot. No raw archives or admin endpoints.
const securities = Object.freeze({NVDA:'cusip:67066G104',KDP:'cusip:49271V100',AAPL:'cusip:037833100'});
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
    if ([...url.searchParams.keys()].some(k=>!['ticker','lane'].includes(k)) || url.searchParams.getAll('ticker').length!==1 || url.searchParams.getAll('lane').length!==1) return reply({error:'ticker and lane required'},400);
    const ticker=url.searchParams.get('ticker'), lane=url.searchParams.get('lane');
    if (!Object.hasOwn(securities,ticker) || !['firm','fund'].includes(lane)) return reply({error:'release supports NVDA/KDP/AAPL and firm/fund'},400);
    try {
      const release = await env.OWNERSHIP_DB.prepare("SELECT release_id,report_period,published_at FROM ownership_releases WHERE status='active' LIMIT 2").all();
      if (release.results.length!==1) return reply({error:'no unique active release'},503);
      const meta=release.results[0];
      const result=await env.OWNERSHIP_DB.prepare('SELECT reporter_id,reporter_name,shares,value_usd,accession,source_row,filing_date,source_url FROM ownership_positions WHERE release_id=? AND lane=? AND security_id=? AND report_period=? ORDER BY accession,source_row LIMIT 251').bind(meta.release_id,lane,securities[ticker],meta.report_period).all();
      if (result.results.length>250) return reply({error:'pilot row bound exceeded'},503);
      return reply({ticker,lane,period:meta.report_period,release_id:meta.release_id,published_at:meta.published_at,coverage:'Selected archived normalized SEC filings; not a complete register or independently reconciled to raw SEC originals. Firm and fund rows overlap and must not be combined. Multiple source lines may represent one reporter.',positions:result.results});
    } catch {return reply({error:'ownership pilot unavailable'},503);}
  }
};
