// Candidate integration primitive only. No Worker deployment or route changes.
// The existing authenticated product router must authorize before calling this.
// Static release pins must come from independent release acceptance, not requests.
import {assetNameOK} from "./range-client.mjs";
const BASE="https://github.com/cstrohwork/aibank/releases/download/";
const NAMESPACE="/api/npx/v1/asset/";
const error=(status,message)=>new Response(JSON.stringify({error:message}),{status,headers:{"Content-Type":"application/json","Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}});
export function makeNpxRelay({releaseTag,assets},fetchOrigin=fetch){
  if(!/^npx-serving-candidate-\d+-\d+$/.test(releaseTag)||!Array.isArray(assets))throw Error("Verified immutable serving release required");
  const map=new Map();
  for(const a of assets){
    if(!assetNameOK(a.name)||!Number.isSafeInteger(a.bytes)||a.bytes<1||a.bytes>1500000000||
       !/^[a-f0-9]{64}$/.test(a.sha256)||map.has(a.name))throw Error("Invalid approved asset");
    map.set(a.name,a);
  }
  return async function relay(request,{authorized=false}={}){
    // Not a replacement for the existing security/access boundary.
    if(!authorized)return error(403,"Access not authorized");
    const u=new URL(request.url);
    if(request.method!=="GET")return error(405,"Read-only");
    if(!u.pathname.startsWith(NAMESPACE)||u.search||u.hash)return error(404,"Not found");
    const name=u.pathname.slice(NAMESPACE.length),asset=map.get(name);
    if(!asset)return error(404,"Approved asset not available");
    const range=request.headers.get("Range")||"";
    const m=/^bytes=(0|[1-9]\d{0,9})-(0|[1-9]\d{0,9})$/.exec(range);
    if(!m)return error(416,"Explicit bounded byte range required");
    const start=Number(m[1]),end=Number(m[2]),length=end-start+1;
    if(length<1||length>8e6||end>=asset.bytes)return error(416,"Range outside approved bounds");
    const headers={Range:range,"Accept-Encoding":"identity"};
    // One deadline covers both origin hops and the bounded response body.
    const controller=new AbortController(),signal=controller.signal;
    const timer=setTimeout(()=>controller.abort(),30000);
    const cancel=()=>controller.abort();
    request.signal?.addEventListener("abort",cancel,{once:true});
    if(request.signal?.aborted)cancel();
    try{
      let r=await fetchOrigin(BASE+releaseTag+"/"+name,{method:"GET",headers,redirect:"manual",signal});
      if([301,302,303,307,308].includes(r.status)){
        const loc=new URL(r.headers.get("Location"));
        if(loc.protocol!=="https:"||loc.hostname!=="release-assets.githubusercontent.com"||loc.port||loc.username||loc.password||
            !loc.pathname.startsWith("/github-production-release-asset/"))return error(502,"Release origin unavailable");
        await r.body?.cancel();
        r=await fetchOrigin(loc.toString(),{method:"GET",headers,redirect:"manual",signal});
      }
      // Neither credentials nor arbitrary request headers are forwarded. A range
      // fallback to the whole asset is rejected before any body is transmitted.
      if(r.status!==206||r.headers.get("Content-Range")!=="bytes "+start+"-"+end+"/"+asset.bytes||
         r.headers.get("Content-Length")!==String(length)||r.headers.get("Content-Encoding")&&r.headers.get("Content-Encoding")!=="identity"){
        await r.body?.cancel();return error(502,"Verified origin range unavailable");
      }
      // Cloudflare Workers ignores manually specified Content-Length for
      // ordinary ReadableStream bodies. A fixed-length TypedArray guarantees
      // the range transport contract, with the already enforced 8 MB bound.
      // Independently reject lying/mismatched upstream length before responding.
      const body=new Uint8Array(length);let filled=0;
      if(!r.body)return error(502,"Verified origin range unavailable");
      const reader=r.body.getReader();
      try{
        while(true){
          const {done,value}=await reader.read();if(done)break;
          if(!(value instanceof Uint8Array)||filled+value.byteLength>length)return error(502,"Verified origin range unavailable");
          body.set(value,filled);filled+=value.byteLength;
        }
      }finally{await reader.cancel().catch(()=>{});}
      if(filled!==length)return error(502,"Verified origin range unavailable");
      // Browser reader independently verifies frame/root SHA-256. No public
      // CORS, no shared caching, no disclosure of signed redirect URLs.
      return new Response(body,{status:206,headers:{"Content-Type":"application/octet-stream","Content-Range":r.headers.get("Content-Range"),
        "Content-Length":String(length),"Accept-Ranges":"bytes","Cache-Control":"private, no-store, no-transform","X-Content-Type-Options":"nosniff",
        "Content-Security-Policy":"default-src 'none'","Referrer-Policy":"no-referrer"}});
    }catch(_){return error(502,"Verified release origin unavailable");}
    finally{clearTimeout(timer);request.signal?.removeEventListener("abort",cancel);}
  }
}
