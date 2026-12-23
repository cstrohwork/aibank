// Isolated customer API gateway. Never deploy before private backend and provider review.
const routes = new Map([
  ['/v1/ownership/coverage', ['ownership', 'OWNERSHIP', '/ownership/v1/coverage']],
  ['/v1/ownership/reporters', ['ownership', 'OWNERSHIP', '/ownership/v1/reporters']],
  ['/v1/ownership/positions', ['ownership', 'OWNERSHIP', '/ownership/v1/positions']],
  ['/v1/fundamentals/coverage', ['fundamentals', 'FUNDAMENTALS', '/v1/fundamentals/coverage']],
  ['/v1/fundamentals/search', ['fundamentals', 'FUNDAMENTALS', '/v1/fundamentals/search']],
  ['/v1/fundamentals/filed', ['fundamentals', 'FUNDAMENTALS', '/v1/fundamentals/filed']],
  ['/v1/fundamentals/normalized', ['fundamentals', 'FUNDAMENTALS', '/v1/fundamentals/normalized']],
  ['/v1/fundamentals/history', ['fundamentals', 'FUNDAMENTALS', '/v1/fundamentals/history']],
  ['/v1/fundamentals/summary', ['fundamentals', 'FUNDAMENTALS', '/v1/fundamentals/summary']],
  ['/v1/fundamentals/multiples', ['fundamentals', 'FUNDAMENTALS', '/v1/fundamentals/multiples']],
]);
const headers = {'Content-Type':'application/json; charset=utf-8','Cache-Control':'private, no-store','Pragma':'no-cache','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'none'; frame-ancestors 'none'",'Vary':'Origin'};
const json = (data,status=200,extra={}) => new Response(JSON.stringify(data),{status,headers:{...headers,...extra}});
const validId = s => typeof s==='string' && s.length>0 && s.length<=256 && !/[\u0000-\u0020\u007f]/.test(s);
const decode = s => {
  if (!/^[a-zA-Z0-9_-]+$/.test(s) || s.length%4===1) throw Error('encoding');
  return Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0));
};
const parse = s => JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(decode(s)));
function config(env) {
  const issuer = new URL(env.OIDC_ISSUER);
  const host = new URL(env.API_ORIGIN);
  const app = new URL(env.APP_ORIGIN);
  if (issuer.protocol!=='https:' || issuer.pathname!=='/' || issuer.username || issuer.password || issuer.port || issuer.search || issuer.hash ||
      host.protocol!=='https:' || host.origin!==env.API_ORIGIN || app.protocol!=='https:' || app.origin!==env.APP_ORIGIN ||
      !validId(env.OIDC_AUDIENCE) || !validId(env.OIDC_CLIENT_ID) || env.OIDC_AUDIENCE===env.OIDC_CLIENT_ID ||
      !env.ENTITLEMENTS_DB || !env.READ_RATE_LIMITER?.limit) throw Error('configuration');
  return {issuer:issuer.href, host:host.origin, app:app.origin};
}
const keyCache = new Map();
async function getKey(issuer,kid,fetcher,now) {
  // Only a pinned operator-configured issuer is fetched. Ignore attacker URLs and headers.
  // No arbitrary-kid refreshes: unknown IDs fail closed until a bounded cache expires.
  let cached = keyCache.get(issuer);
  if (!cached || cached.until<=now) {
    const res=await fetcher(new URL('.well-known/jwks.json',issuer),{redirect:'manual',signal:AbortSignal.timeout(5000)});
    if (!res.ok) throw Error('jwks');
    const raw=await res.text();
    if (raw.length>262144) throw Error('jwks size');
    const payload=JSON.parse(raw);
    if (!Array.isArray(payload.keys) || payload.keys.length>64) throw Error('jwks');
    cached={keys:payload.keys,until:now+60}; keyCache.set(issuer,cached);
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
    const parts=match[1].split('.');
    if(parts.length!==3) return null;
    const [h,p,s]=parts, hdr=parse(h), claims=parse(p);
    if(hdr.alg!=='RS256' || !validId(hdr.kid) || hdr.crit!==undefined || hdr.jku!==undefined || hdr.jwk!==undefined || hdr.x5u!==undefined) return null;
    const aud=typeof claims.aud==='string'?[claims.aud]:claims.aud;
    if(claims.iss!==settings.issuer || !Array.isArray(aud) || !aud.every(x=>typeof x==='string') || !aud.includes(env.OIDC_AUDIENCE) ||
      claims.azp!==env.OIDC_CLIENT_ID || !validId(claims.sub) || claims.sub.endsWith('@clients') ||
      typeof claims.org_id!=='string' || !/^org_[A-Za-z0-9]{1,128}$/.test(claims.org_id) ||
      !Number.isSafeInteger(claims.exp) || !Number.isSafeInteger(claims.iat) || claims.exp<=now || claims.iat>now+30 ||
      claims.exp<=claims.iat || claims.exp-claims.iat>3600 ||
      (claims.nbf!==undefined&&(!Number.isSafeInteger(claims.nbf)||claims.nbf>now))) return null;
    if(typeof claims.scope!=='string'|| !claims.scope.split(' ').includes('read:capital-signal')) return null;
    const key=await getKey(settings.issuer,hdr.kid,fetcher,now);
    if(!await crypto.subtle.verify('RSASSA-PKCS1-v1_5',key,decode(s),new TextEncoder().encode(h+'.'+p))) return null;
    return {issuer:claims.iss, subject:claims.sub, organization:claims.org_id};
  } catch {return null;}
}
export async function entitled(db,identity,product,now=Math.floor(Date.now()/1000)) {
  const primary=db.withSession('first-primary');
  const result=await primary.prepare(`SELECT 1 AS allowed FROM organizations o
    JOIN memberships m ON m.org_id=o.org_id
    JOIN product_grants g ON g.org_id=o.org_id AND g.product=?
    WHERE o.org_id=? AND o.enabled=1 AND m.issuer=? AND m.subject=? AND m.enabled=1
      AND g.enabled=1 AND g.starts_at<=? AND (g.ends_at IS NULL OR g.ends_at>?)
      AND (g.source='manual' OR (g.source='stripe' AND o.billing_state='current' AND o.billing_valid_until>?))
    LIMIT 1`).bind(product,identity.organization,identity.issuer,identity.subject,now,now,now).first();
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
    if(url.search.length>2048 || [...url.searchParams.keys()].length>12)return json({error:'invalid query'},400,cors);
    const identity=await authenticate(request,env,settings,deps);
    if(!identity)return json({error:'authentication required'},401,{...cors,'WWW-Authenticate':'Bearer'});
    const [product,binding,path]=route;
    try{
      const now=deps.now??Math.floor(Date.now()/1000);
      const limitKey=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify([identity.issuer,identity.subject,identity.organization])));
      const {success}=await env.READ_RATE_LIMITER.limit({key:Array.from(new Uint8Array(limitKey),b=>b.toString(16).padStart(2,'0')).join('')});
      if(success!==true)return json({error:'rate limit exceeded'},429,{...cors,'Retry-After':'60'});
      if(!await entitled(env.ENTITLEMENTS_DB,identity,product,now))return json({error:'subscription or membership required'},403,cors);
      // Only explicit read operations are forwarded through private Service Bindings.
      // Never forward bearer, cookies, IP, caller headers, or user-supplied destination.
      if(!env[binding]?.fetch)return json({error:'service unavailable'},503,cors);
      const upstream=await env[binding].fetch(new Request('https://internal.invalid'+path+url.search,{method:'GET'}));
      if(!upstream.ok) return json({error:'data unavailable'},upstream.status===400?400:503,cors);
      if(!(upstream.headers.get('Content-Type')||'').toLowerCase().startsWith('application/json'))return json({error:'service unavailable'},503,cors);
      return new Response(upstream.body,{status:200,headers:{...headers,...cors}});
    }catch{return json({error:'service unavailable'},503,cors);}
  }};
}
export default makeWorker();
