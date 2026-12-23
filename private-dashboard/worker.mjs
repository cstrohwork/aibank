import dashboardHtml from "./dashboard-template.mjs";
const issuer = "https://aibank-ai.cloudflareaccess.com";


function decode(s) {
  if (!/^[A-Za-z0-9_-]+$/.test(s)) throw Error("encoding");
  return Uint8Array.from(atob(s.replace(/-/g,"+").replace(/_/g,"/")), c=>c.charCodeAt(0));
}
const parse = s=>JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(decode(s)));
// Keep Cloudflare runtime fetch bound to its global receiver; preserve injected test fetchers.
const runtimeFetch = (input,init) => globalThis.fetch(input,init);
export async function authenticate(token, env, fetcher=runtimeFetch, now=Math.floor(Date.now()/1000), diagnostic=()=>{}) {
  const deny = reason => { diagnostic(reason); return false; };
  if (!env.CF_ACCESS_AUD || (!env.ADMIN_EMAIL && !env.ADMIN_EMAIL_SHA256)) return deny('configuration');
  if (!token || token.length>16384) return deny('assertion_missing_or_invalid');
  let stage="jwt_parse";
  try {
    const parts=token.split(".");
    if(parts.length!==3) return deny('format');
    const [h,p,s]=parts, header=parse(h), claims=parse(p);
    if(header.alg!=="RS256" || typeof header.kid!=="string" || header.crit!==undefined) return deny('header');
    if(claims.iss!==issuer || !Array.isArray(claims.aud) || !claims.aud.includes(env.CF_ACCESS_AUD)) return deny('issuer_or_audience');
    if(!Number.isFinite(claims.exp) || claims.exp<=now || (claims.nbf!==undefined && (!Number.isFinite(claims.nbf)||claims.nbf>now))) return deny('time');
    if(typeof claims.email!=="string" || !claims.email) return deny('identity');
    stage="identity_hash";
    if(env.ADMIN_EMAIL_SHA256) {
      const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(claims.email.toLowerCase()));
      if(Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,"0")).join("")!==env.ADMIN_EMAIL_SHA256) return deny('identity');
    } else if(claims.email.toLowerCase()!==env.ADMIN_EMAIL.toLowerCase()) return deny('identity');
    // Manual mode rejects 3xx via the non-OK check below, without requiring fetch_redirect_error.
    stage="certificate_fetch";
    const res=await fetcher(issuer+"/cdn-cgi/access/certs",{redirect:"manual"});
    if(!res.ok) return deny('certificate_fetch');
    stage="certificate_json";
    const {keys}=await res.json();
    const matches=keys.filter(k=>k.kid===header.kid && k.kty==="RSA" && (!k.alg||k.alg==="RS256") && (!k.use||k.use==="sig"));
    if(matches.length!==1) return deny('certificate_key');
    stage="key_import";
    const key=await crypto.subtle.importKey("jwk",matches[0],{name:"RSASSA-PKCS1-v1_5",hash:"SHA-256"},false,["verify"]);
    stage="signature_verify";
    return await crypto.subtle.verify("RSASSA-PKCS1-v1_5",key,decode(s),new TextEncoder().encode(h+"."+p)) || deny('signature');
  } catch {return deny('validation_exception_'+stage);}
}

const host="dashboard.ainvestmentbank.ai";
const evidencePaths = new Map([
  ["/dashboard-evidence/ownership/coverage","https://capitalsignal-ownership-pilot.cstrohwork.workers.dev/ownership/v1/coverage?include_counts=1"],
  ["/dashboard-evidence/ownership/market-manifest","https://capitalsignal-ownership-pilot.cstrohwork.workers.dev/ownership/v2/manifest"]
]);
const headers={
  "Cache-Control":"no-store",
  "Content-Type":"text/html; charset=utf-8",
  "X-Content-Type-Options":"nosniff",
  "Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self' https://api.github.com https://raw.githubusercontent.com https://www.ainvestmentbank.ai https://ainvestmentbank.ai; frame-ancestors 'none'; base-uri 'none'",
  "Referrer-Policy":"no-referrer"
};
export default {async fetch(request,env={},context) {
  const fetcher=typeof context==="function"?context:runtimeFetch;
  const url=new URL(request.url);
  if(url.hostname!==host||url.protocol!=="https:")return new Response("Not found",{status:404,headers});
  if(request.method!=="GET")return new Response("Method not allowed",{status:405,headers});
  const researchPath = /^\/investorprofiles\/(?:[0-9]{10}\/(?:profile\.json|versions\/[a-f0-9]{64}\.json)?)?$/.test(url.pathname);
  const evidenceSource=evidencePaths.get(url.pathname);
  if(url.pathname!=="/" && !researchPath && !evidenceSource)return new Response("Not found",{status:404,headers});
  if(!await authenticate(request.headers.get("Cf-Access-Jwt-Assertion"),env,fetcher,Math.floor(Date.now()/1000),reason=>console.warn("dashboard_access_denied",reason))) return new Response("Forbidden",{status:403,headers:{...headers,"Content-Type":"text/plain; charset=utf-8"}});
  if(evidenceSource) {
    const jsonHeaders={...headers,"Content-Type":"application/json; charset=utf-8"};
    if(url.search)return new Response(JSON.stringify({error:"Unexpected query"}),{status:400,headers:jsonHeaders});
    try {
      // Only these two explicitly public, fixed metadata endpoints; no forwarding caller headers or credentials.
      const source=await fetcher(evidenceSource,{redirect:"manual"});
      if(!source.ok||!source.headers.get("Content-Type")?.toLowerCase().includes("application/json"))throw Error("upstream");
      const limit=1024*1024, reader=source.body?.getReader();
      if(!reader)throw Error("missing response");
      const chunks=[];let size=0;
      try{for(;;){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>limit)throw Error("size");chunks.push(value);}}catch(e){await reader.cancel().catch(()=>{});throw e;}finally{reader.releaseLock();}
      const joined=new Uint8Array(size);let offset=0;for(const part of chunks){joined.set(part,offset);offset+=part.length;}
      const payload=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(joined));
      return new Response(JSON.stringify(payload),{status:200,headers:jsonHeaders});
    }catch{return new Response(JSON.stringify({error:"Public ownership evidence unavailable"}),{status:503,headers:jsonHeaders});}
  }
  if(researchPath) {
    const suffix=url.pathname.slice("/investorprofiles/".length);
    const path=suffix || "research.html";
    // Never follow redirects to another upstream; manual mode works with the pinned runtime date.
    const source=await fetcher("https://www.ainvestmentbank.ai/CapitalSignal/spotlight/investors/"+path,{redirect:"manual"});
    if(!source.ok)return new Response("Investor research unavailable",{status:503,headers});
    const json=path.endsWith(".json");
    let body=await source.text();
    if(!json) body=body.replaceAll('href="/CapitalSignal/', 'href="https://www.ainvestmentbank.ai/CapitalSignal/');
    return new Response(body,{status:200,headers:{...headers,"Content-Type":json?"application/json; charset=utf-8":"text/html; charset=utf-8"}});
  }
  return new Response(dashboardHtml,{status:200,headers});
}};
