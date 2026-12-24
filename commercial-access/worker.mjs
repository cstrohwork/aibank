// Isolated customer API gateway. Never deploy before private backend and provider review.
import {decodeJwt,decodeProtectedHeader,jwtVerify} from 'jose';
const routes = new Map([
  // The current checked-in D1 ownership and SQLite fundamentals read contracts.
  // These are shared licensed research datasets, never tenant-specific records.
  ['/v1/ownership/coverage', ['ownership', 'OWNERSHIP', '/ownership/v1/coverage', ['release_id','include_counts']]],
  ['/v1/ownership/reporters', ['ownership', 'OWNERSHIP', '/ownership/v1/reporters', ['release_id','lane','q']]],
  ['/v1/ownership/positions', ['ownership', 'OWNERSHIP', '/ownership/v1/positions', ['ticker','reporter_id','lane','limit','release_id','cursor']]],
  ['/v1/fundamentals/coverage', ['fundamentals', 'FUNDAMENTALS', '/v1/fundamentals/coverage', []]],
  ['/v1/fundamentals/search', ['fundamentals', 'FUNDAMENTALS', '/v1/fundamentals/search', ['q','limit']]],
  ['/v1/fundamentals/filed', ['fundamentals', 'FUNDAMENTALS', '/v1/fundamentals/filed', ['cik','frequency','asof','period_end']]],
  ['/v1/fundamentals/normalized', ['fundamentals', 'FUNDAMENTALS', '/v1/fundamentals/normalized', ['cik','frequency','asof','period_end']]],
  ['/v1/fundamentals/history', ['fundamentals', 'FUNDAMENTALS', '/v1/fundamentals/history', ['cik','metric','frequency','asof','limit']]],
  ['/v1/fundamentals/summary', ['fundamentals', 'FUNDAMENTALS', '/v1/fundamentals/summary', ['cik','frequency','asof','period_end']]],
  ['/v1/fundamentals/multiples', ['fundamentals', 'FUNDAMENTALS', '/v1/fundamentals/multiples', ['cik','frequency','asof','price_date']]],
]);
const headers = {'Content-Type':'application/json; charset=utf-8','Cache-Control':'private, no-store','Pragma':'no-cache','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'none'; frame-ancestors 'none'",'Vary':'Origin'};
const json = (data,status=200,extra={}) => new Response(JSON.stringify(data),{status,headers:{...headers,...extra}});
const validId = s => typeof s==='string' && s.length>0 && s.length<=256 && !/[\u0000-\u0020\u007f]/.test(s);
const MAX_DATA_BYTES=2*1024*1024;
async function boundedRead(response,max) {
  const length=response.headers.get('Content-Length');
  if(length!==null && (!/^\d+$/.test(length)||Number(length)>max))throw Error('size');
  if(!response.body)throw Error('body');
  const reader=response.body.getReader(), chunks=[];let total=0;
  try{for(;;){const {done,value}=await reader.read();if(done)break;
    total+=value.length;if(total>max)throw Error('size');chunks.push(value);}}
  catch(e){await reader.cancel().catch(()=>{});throw e;} finally{reader.releaseLock();}
  const bytes=new Uint8Array(total);let offset=0;for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.length;}
  return bytes;
}
function checkedQuery(url,product,fields){
  if(url.search.length>(product==='fundamentals'?1025:2048)||/%(?![0-9a-fA-F]{2})/.test(url.search))return null;
  const seen=new Set();
  for(const [key,value] of url.searchParams){
    if(!fields.includes(key)||seen.has(key)||!value||/[\u0000-\u001f\u007f\ufffd]/.test(value))return null;
    seen.add(key);
  }
  // Canonicalize once; no caller-selected organization or arbitrary parameters.
  const q=url.searchParams.toString();return q?'?'+q:'';
}
function config(env) {
  const issuer = new URL(env.OIDC_ISSUER);
  const host = new URL(env.API_ORIGIN);
  const app = new URL(env.APP_ORIGIN);
  if (issuer.protocol!=='https:' || issuer.pathname!=='/' || issuer.username || issuer.password || issuer.port || issuer.search || issuer.hash ||
      host.protocol!=='https:' || host.origin!==env.API_ORIGIN || app.protocol!=='https:' || app.origin!==env.APP_ORIGIN ||
      !validId(env.OIDC_AUDIENCE) || !validId(env.OIDC_CLIENT_ID) || env.OIDC_AUDIENCE===env.OIDC_CLIENT_ID ||
      !['staging','production'].includes(env.CS13_ENVIRONMENT) || !env.ENTITLEMENTS_DB || !env.READ_RATE_LIMITER?.limit) throw Error('configuration');
  return {issuer:issuer.href, host:host.origin, app:app.origin};
}
const keyCache = new Map();
const keyLoads = new Map();
async function getKey(issuer,kid,fetcher,now) {
  // Only a pinned operator-configured issuer is fetched. Ignore attacker URLs and headers.
  // No arbitrary-kid refreshes: unknown IDs fail closed until a bounded cache expires.
  let cached = keyCache.get(issuer);
  if (!cached || cached.until<=now) {
    let pending=keyLoads.get(issuer);
    if(!pending){
      pending=(async()=>{
        const res=await fetcher(new URL('.well-known/jwks.json',issuer),{redirect:'manual',signal:AbortSignal.timeout(5000)});
        if(res.status!==200)throw Error('jwks');
        const payload=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await boundedRead(res,262144)));
        if(!Array.isArray(payload.keys)||payload.keys.length>64)throw Error('jwks');
        const fresh={keys:payload.keys,until:now+60};keyCache.set(issuer,fresh);return fresh;
      })().catch(error=>{
        // Short negative cache prevents a failing issuer from being hammered
        // by subsequent requests; do not serve stale keys during failure.
        keyCache.set(issuer,{keys:[],until:now+5});throw error;
      }).finally(()=>keyLoads.delete(issuer));
      keyLoads.set(issuer,pending);
    }
    cached=await pending;
  }
  const keys=cached.keys.filter(k=>k.kid===kid && k.kty==='RSA' && (!k.alg||k.alg==='RS256') && (!k.use||k.use==='sig') && (!k.key_ops||k.key_ops.includes('verify')));
  if (keys.length!==1) throw Error('key');
  const jwk=keys[0];
  const key=await crypto.subtle.importKey('jwk',{kty:'RSA',n:jwk.n,e:jwk.e,alg:'RS256',ext:true},{name:'RSASSA-PKCS1-v1_5',hash:'SHA-256'},false,['verify']);
  if (key.algorithm.modulusLength<2048) throw Error('short key');
  return key;
}
export async function authenticate(request,env,settings,{fetcher=globalThis.fetch.bind(globalThis),now=Math.floor(Date.now()/1000)}={}) {
  const header=request.headers.get('Authorization')||'';
  const match=/^Bearer ([A-Za-z0-9_.-]+)$/.exec(header);
  if (!match || match[1].length>16384) return null;
  try {
    const compact=match[1],parts=compact.split('.');
    if(parts.length!==3) return null;
    // Decode only to reject unsuitable requests before accessing the issuer.
    // Never return an identity from these unverified claims.
    const hdr=decodeProtectedHeader(compact),claims=decodeJwt(compact);
    if(hdr.alg!=='RS256' || !validId(hdr.kid) || (hdr.typ!==undefined&&!['JWT','at+jwt'].includes(hdr.typ)) || hdr.crit!==undefined || hdr.jku!==undefined || hdr.jwk!==undefined || hdr.x5u!==undefined) return null;
    const aud=typeof claims.aud==='string'?[claims.aud]:claims.aud;
    if(claims.iss!==settings.issuer || !Array.isArray(aud) || !aud.every(x=>typeof x==='string') || !aud.includes(env.OIDC_AUDIENCE) ||
      claims.azp!==env.OIDC_CLIENT_ID || !validId(claims.sub) || claims.sub.endsWith('@clients') || claims.gty==='client-credentials' ||
      typeof claims.org_id!=='string' || !/^org_[A-Za-z0-9]{1,128}$/.test(claims.org_id) ||
      claims.org_name!==undefined ||
      !Number.isSafeInteger(claims.exp) || !Number.isSafeInteger(claims.iat) || claims.exp<=now || claims.iat>now+30 ||
      claims.exp<=claims.iat || claims.exp-claims.iat>900 ||
      (claims.nbf!==undefined&&(!Number.isSafeInteger(claims.nbf)||claims.nbf>now))) return null;
    if(typeof claims.scope!=='string'|| !claims.scope.split(' ').includes('read:capital-signal')) return null;
    const key=await getKey(settings.issuer,hdr.kid,fetcher,now);
    const {payload}=await jwtVerify(compact,key,{algorithms:['RS256'],issuer:settings.issuer,audience:env.OIDC_AUDIENCE,
      currentDate:new Date(now*1000),requiredClaims:['exp','iat','sub','azp','org_id','scope']});
    return {issuer:payload.iss, subject:payload.sub, organization:payload.org_id, expiresAt:payload.exp};
  } catch {return null;}
}
export async function entitled(db,identity,product,now=Math.floor(Date.now()/1000),environment) {
  if(!['staging','production'].includes(environment))return false;
  const primary=db.withSession('first-primary');
  const result=await primary.prepare(`SELECT 1 AS allowed FROM organizations o
    JOIN memberships m ON m.org_id=o.org_id
    JOIN product_grants g ON g.org_id=o.org_id AND g.product=?
    WHERE o.org_id=? AND o.enabled=1 AND m.issuer=? AND m.subject=? AND m.enabled=1
      AND g.enabled=1 AND g.starts_at<=? AND (g.ends_at IS NULL OR g.ends_at>?)
      AND EXISTS(SELECT 1 FROM access_environment WHERE singleton=1 AND mode=?)
      AND (g.source='manual' OR (?='staging' AND g.source='stripe' AND o.stripe_customer_id IS NOT NULL AND o.billing_state='current' AND o.billing_valid_until>?))
    LIMIT 1`).bind(product,identity.organization,identity.issuer,identity.subject,now,now,environment,environment,now).first();
  return result?.allowed===1;
}
export function makeWorker(deps={}) {
  return {async fetch(request,env) {
    let settings;try{settings=config(env);}catch{return json({error:'service unavailable'},503);}
    const url=new URL(request.url);
    if(url.origin!==settings.host) return json({error:'not found'},404);
    const route=routes.get(url.pathname);
    if(!route) return json({error:'not found'},404);
    const origin=request.headers.get('Origin');
    if(origin && origin!==settings.app) return json({error:'forbidden'},403);
    const cors=origin?{'Access-Control-Allow-Origin':settings.app}:{};
    if(request.method==='OPTIONS'){
      if(origin!==settings.app || request.headers.get('Access-Control-Request-Method')!=='GET')return json({error:'forbidden'},403);
      return new Response(null,{status:204,headers:{...headers,...cors,'Access-Control-Allow-Methods':'GET','Access-Control-Allow-Headers':'Authorization','Access-Control-Max-Age':'300'}});
    }
    if(request.method!=='GET')return json({error:'method not allowed'},405,cors);
    const clock=deps.clock??(()=>deps.now??Math.floor(Date.now()/1000));
    const identity=await authenticate(request,env,settings,{...deps,now:clock()});
    if(!identity)return json({error:'authentication required'},401,{...cors,'WWW-Authenticate':'Bearer'});
    const [product,binding,path,fields]=route;
    const query=checkedQuery(url,product,fields);
    if(query===null)return json({error:'invalid query'},400,cors);
    try{
      const now=clock();
      const limitKey=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify([identity.issuer,identity.subject,identity.organization])));
      const {success}=await env.READ_RATE_LIMITER.limit({key:Array.from(new Uint8Array(limitKey),b=>b.toString(16).padStart(2,'0')).join('')});
      if(success!==true)return json({error:'rate limit exceeded'},429,{...cors,'Retry-After':'60'});
      if(!await entitled(env.ENTITLEMENTS_DB,identity,product,now,env.CS13_ENVIRONMENT))return json({error:'subscription or membership required'},403,cors);
      // Only explicit read operations are forwarded through private Service Bindings.
      // Never forward bearer, cookies, IP, caller headers, or user-supplied destination.
      if(!env[binding]?.fetch)return json({error:'service unavailable'},503,cors);
      const upstream=await env[binding].fetch(new Request('https://internal.invalid'+path+query,{method:'GET',redirect:'manual'}));
      // Never forward a backend redirect, error body, cookie, cache metadata or Location.
      // Preserve safe contractual statuses so clients can restart stale paging and show missing data.
      if(upstream.status!==200)return json({error:'data unavailable'},[400,404,409,413].includes(upstream.status)?upstream.status:503,cors);
      if((upstream.headers.get('Content-Type')||'').split(';')[0].trim().toLowerCase()!=='application/json')return json({error:'service unavailable'},503,cors);
      const bytes=await boundedRead(upstream,MAX_DATA_BYTES);
      const body=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
      if(!body||typeof body!=='object')return json({error:'service unavailable'},503,cors);
      // Recheck on the primary immediately before returning buffered data: a
      // membership, grant or token may expire while the private backend runs.
      // This narrows (but cannot atomically eliminate) the revocation race.
      const finishedAt=clock();
      if(identity.expiresAt<=finishedAt)return json({error:'authentication required'},401,{...cors,'WWW-Authenticate':'Bearer'});
      if(!await entitled(env.ENTITLEMENTS_DB,identity,product,finishedAt,env.CS13_ENVIRONMENT))return json({error:'subscription or membership required'},403,cors);
      if(identity.expiresAt<=clock())return json({error:'authentication required'},401,{...cors,'WWW-Authenticate':'Bearer'});
      return new Response(bytes,{status:200,headers:{...headers,...cors}});
    }catch{return json({error:'service unavailable'},503,cors);}
  }};
}
export default makeWorker();
