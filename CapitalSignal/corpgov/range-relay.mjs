// Candidate integration primitive only. No Worker deployment or route changes.
// The existing authenticated product router must authorize before calling this.
// Static release pins must come from independent release acceptance, not requests.
import {assetNameOK} from "./range-client.mjs";
const BASE="https://github.com/cstrohwork/aibank/releases/download/";
const NAMESPACE="/api/npx/v1/asset/";
const error=(status,message)=>new Response(JSON.stringify({error:message}),{status,headers:{"Content-Type":"application/json","Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}});
export function makeNpxRelay({releaseTag,assets,bootstrap,embeddedSlice},fetchOrigin=fetch){
  const sliceMode=/^npx-serving-slice-\d{8}-\d+$/.test(releaseTag);
  if((!sliceMode&&!/^npx-serving-candidate-\d+-\d+$/.test(releaseTag))||sliceMode!==(embeddedSlice!==undefined)||!Array.isArray(assets))throw Error("Verified immutable serving release required");
  const map=new Map();
  for(const a of assets){
    if(!assetNameOK(a.name)||!Number.isSafeInteger(a.bytes)||a.bytes<1||a.bytes>1500000000||
       !/^[a-f0-9]{64}$/.test(a.sha256)||map.has(a.name))throw Error("Invalid approved asset");
    map.set(a.name,a);
  }
  // Optional build-time immutable bootstrap: only the accepted index, every
  // route root, and the name directory. No row packs, credentials, redirects,
  // network cache, customer state or new storage. If present, require the
  // complete exact roster; an invalid embedded asset fails closed.
  const embedded=new Map();
  if(sliceMode){
    if(bootstrap!==undefined||!embeddedSlice||map.size!==45||Object.keys(embeddedSlice).length!==45)throw Error("Exact bounded slice asset roster required");
    let total=0;for(const [n,a] of map){const b=embeddedSlice[n];if(typeof b!=="string"||b.length!==4*Math.ceil(a.bytes/3)||a.bytes>300000)throw Error("Invalid bounded embedded slice asset");total+=a.bytes;embedded.set(n,b);}
    if(total>1500000)throw Error("Bounded embedded slice exceeds limit");
  }
  if(bootstrap!==undefined){
    const allowed=[...map.keys()].filter(n=>n==="serving-index.json"||n==="npx-search.bin"||n.endsWith(".root.json"));
    if(!bootstrap||Object.keys(bootstrap).length!==17||allowed.length!==17||allowed.some(n=>!Object.hasOwn(bootstrap,n)))throw Error("Exact bootstrap roster required");
    let total=0;
    for(const n of allowed){
      const a=map.get(n),b=bootstrap[n];
      if(typeof b!=="string"||a.bytes>(n==="npx-search.bin"?1500000:256001)||b.length!==4*Math.ceil(a.bytes/3))throw Error("Invalid embedded metadata");
      total+=a.bytes;embedded.set(n,b);
    }
    if(total>2500000)throw Error("Bootstrap size exceeds bound");
  }
  const byteResponse=(body,start,end,total)=>new Response(body,{status:206,headers:{"Content-Type":"application/octet-stream","Content-Range":"bytes "+start+"-"+end+"/"+total,
    "Content-Length":String(body.length),"Accept-Ranges":"bytes","Cache-Control":"private, no-store, no-transform","X-Content-Type-Options":"nosniff",
    "Content-Security-Policy":"default-src 'none'","Referrer-Policy":"no-referrer"}});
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
    if(embedded.has(name)){
      try{
        if(request.signal?.aborted)return error(502,"Verified embedded metadata unavailable");
        // Decode only the requested immutable metadata asset, validate the
        // complete pinned hash before returning even a partial range. This
        // is not an auth cache, network cache or unverified fallback.
        const encoded=embedded.get(name);
        let bytes;
        if(typeof Uint8Array.fromBase64==="function")bytes=Uint8Array.fromBase64(encoded);
        else{
          const raw=atob(encoded);bytes=new Uint8Array(raw.length);
          if(raw.length!==asset.bytes)return error(502,"Verified embedded metadata unavailable");
          for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i);
        }
        if(bytes.byteLength!==asset.bytes)return error(502,"Verified embedded metadata unavailable");
        const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),x=>x.toString(16).padStart(2,"0")).join("");
        if(digest!==asset.sha256||request.signal?.aborted)return error(502,"Verified embedded metadata unavailable");
        return byteResponse(bytes.slice(start,end+1),start,end,asset.bytes);
      }catch(_){return error(502,"Verified embedded metadata unavailable");}
    }
    if(sliceMode)return error(502,"Bounded embedded slice asset unavailable");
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
      return byteResponse(body,start,end,asset.bytes);
    }catch(_){return error(502,"Verified release origin unavailable");}
    finally{clearTimeout(timer);request.signal?.removeEventListener("abort",cancel);}
  }
}
