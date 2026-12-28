// Isolated candidate integration. Not a deployed route, not new authentication.
// Call only within an existing owner-approved authenticated product Worker.
// The dashboard's current administrator-only predicate may be used for a
// private readiness preview; this does not grant public/customer entitlements.
import {makeNpxRelay} from "./range-relay.mjs";
const SITE="/CapitalSignal/corpgov/", API="/api/npx/v1/asset/";
const HOST="dashboard.ainvestmentbank.ai";
const files=new Map([
  ["research.html","text/html; charset=utf-8"],
  ["research.js","application/javascript; charset=utf-8"],
  ["research.css","text/css; charset=utf-8"],
  ["opposition.css","text/css; charset=utf-8"],
  ["range-client.mjs","application/javascript; charset=utf-8"],
]);
const secureHeaders={
  "Cache-Control":"private, no-store",
  "Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
  "Referrer-Policy":"no-referrer",
  "X-Content-Type-Options":"nosniff",
  "X-Frame-Options":"DENY",
  "Cross-Origin-Resource-Policy":"same-origin",
};
const response=(body,status,type="text/plain; charset=utf-8")=>new Response(body,{status,headers:{...secureHeaders,"Content-Type":type}});
export function isNpxPreviewPath(request){
  const u=new URL(request.url);
  if(u.protocol!=="https:"||u.host!==HOST)return false;
  return u.pathname===SITE.slice(0,-1)||u.pathname.startsWith(SITE)||u.pathname.startsWith(API);
}
// staticText is generated from the exact reviewed candidate files; releaseIndex
// is immutable and independently byte/read-back accepted, not request-supplied.
export function makeNpxPreviewRouter({releaseTag,assets,staticText,authorize,bootstrap,embeddedSlice},fetchOrigin=globalThis.fetch.bind(globalThis)){
  if(typeof authorize!=="function")throw new Error("Existing verified authorization predicate required");
  const list=Object.keys(staticText||{}).sort();
  if(JSON.stringify(list)!==JSON.stringify([...files.keys()].sort())||list.some(k=>typeof staticText[k]!=="string"||!staticText[k]||staticText[k].length>200000))
    throw new Error("Exact bounded static preview roster required");
  const index=assets.find(x=>x.name==="serving-index.json");
  if(!index||!/^[a-f0-9]{64}$/.test(index.sha256)||!Number.isInteger(index.bytes)||index.bytes<1||index.bytes>256001)
    throw new Error("Accepted serving index pin required");
  const text=new Map(Object.entries(staticText));
  const relay=makeNpxRelay({releaseTag,assets,bootstrap,embeddedSlice},fetchOrigin);
  const releaseModule="export const RELEASE_PIN=Object.freeze("+JSON.stringify({sha256:index.sha256,bytes:index.bytes})+");\n";
  return async function routeNpxPreview(request){
    if(!isNpxPreviewPath(request))return null; // delegate the unrelated existing product
    const u=new URL(request.url);
    if(request.method!=="GET")return response("Method not allowed",405);
    if(u.search||u.hash)return response("Not found",404);
    // The router may use the existing validated Access assertion, never a raw
    // header or a request-controlled role. Fail closed on an exception.
    let allowed=false;try{allowed=(await authorize(request))===true;}catch{}
    if(!allowed)return response("Forbidden",403);
    if(u.pathname.startsWith(API))return relay(request,{authorized:true});
    const name=u.pathname===SITE.slice(0,-1)||u.pathname===SITE||u.pathname===SITE+"index.html"?"research.html":u.pathname.slice(SITE.length);
    if(name==="range-release-pin.mjs")return response(releaseModule,200,"application/javascript; charset=utf-8");
    if(!text.has(name))return response("Not found",404);
    return response(text.get(name),200,files.get(name));
  };
}
