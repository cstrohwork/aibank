// Run against a source-backed local serving candidate plus independent SQLite
// expectations. No production binding or network calls.
import assert from "node:assert/strict";
import {readFile,open,stat} from "node:fs/promises";
import path from "node:path";
import {performance} from "node:perf_hooks";
import {createRangeClient,digest,assetTransport,ScopeLimit} from "../CapitalSignal/corpgov/range-client.mjs";
import {makeNpxRelay} from "../CapitalSignal/corpgov/range-relay.mjs";
const dir=process.argv[2];if(!dir)throw Error("Candidate fixture directory required");
const bytes=new Uint8Array(await readFile(path.join(dir,"serving-index.json"))),pin=await digest(bytes),index=JSON.parse(new TextDecoder().decode(bytes));
const assets=[...index.routes.flatMap(r=>r.assets),...index.search.assets,{name:"serving-index.json",sha256:pin,bytes:bytes.length}].filter(a=>!a.name.endsWith(".json")||a.name.endsWith(".root.json")||a.name==="serving-index.json");
const map=new Map(assets.map(a=>[a.name,a])),calls=[];
async function local(name,offset,length,total){
  const a=map.get(name);assert(a);assert.equal(total,a.bytes);assert(length>0&&length<=8e6&&offset+length<=total);
  const f=await open(path.join(dir,name),"r"),buf=new Uint8Array(length);try{const got=await f.read(buf,0,length,offset);assert.equal(got.bytesRead,length);}finally{await f.close();}
  calls.push({name,offset,length});return buf;
}
const tag="npx-serving-candidate-123-1";
let originCalls=[];
const fetchOrigin=async(url,init)=>{
  originCalls.push({url,init});
  const u=new URL(url),name=decodeURIComponent(u.pathname.split("/").at(-1)),asset=map.get(name);
  assert(asset);assert.equal(init.redirect,"manual");assert.equal(init.headers["Accept-Encoding"],"identity");assert.equal(init.headers.Authorization,undefined);
  if(u.hostname==="github.com")return new Response(null,{status:302,headers:{Location:"https://release-assets.githubusercontent.com/github-production-release-asset/fixture/"+name}});
  const [,start,end]=/^bytes=(\d+)-(\d+)$/.exec(init.headers.Range),length=Number(end)-Number(start)+1;
  return new Response(await local(name,Number(start),length,asset.bytes),{status:206,headers:{"Content-Range":"bytes "+start+"-"+end+"/"+asset.bytes,"Content-Length":String(length)}});
};
const relay=makeNpxRelay({releaseTag:tag,assets},fetchOrigin);
const fetcher=(url,init)=>relay(new Request(new URL(url,"https://candidate.invalid"),init),{authorized:true});
const reader=assetTransport(fetcher),client=await createRangeClient(bytes,pin,reader);
const probes=JSON.parse(await readFile(path.join(dir,"probes.json"),"utf8")),receipt={source_commit:index.source_commit,archive_commit:index.archive_commit,partitions:index.partitions,index_sha256:pin,queries:[],search:[]};
for(const {args,expected} of probes.queries){
  const start=performance.now(),before=calls.length,actual=await client.query(args);
  for(const key of ["rows","coverage","total_observed_rows","partitions_required","partitions_available","next_offset","processing_coverage_complete"])
    assert.deepEqual(actual[key],expected[key],JSON.stringify(args)+" "+key);
  receipt.queries.push({args,rows:actual.total_observed_rows,page_rows:actual.rows.length,ms:Math.round((performance.now()-start)*100)/100,range_requests:calls.length-before});
}
for(const {kind,q,expected} of probes.search){
  const start=performance.now(),actual=await client.search(kind,q);
  assert.deepEqual(actual.rows,expected.rows,kind+" "+q);
  receipt.search.push({kind,q,rows:actual.rows.length,ms:Math.round((performance.now()-start)*100)/100});
}
const req=(name,range="bytes=0-0",method="GET")=>new Request("https://candidate.invalid/api/npx/v1/asset/"+name,{method,headers:{Range:range,Authorization:"not-forwarded"}});
assert.equal((await relay(req("serving-index.json"))).status,403);
const before=originCalls.length;
for(const [name,range,method,status] of [["https://evil.invalid/a","bytes=0-0","GET",404],["serving-index.json","bytes=0-","GET",416],["serving-index.json","bytes=0-999999999","GET",416],["serving-index.json","bytes=0-0","POST",405],["serving-index.json?q=https://evil.invalid","bytes=0-0","GET",404]])
  assert.equal((await relay(req(name,range,method),{authorized:true})).status,status);
assert.equal(originCalls.length,before);
const bad=makeNpxRelay({releaseTag:tag,assets},async()=>new Response(null,{status:302,headers:{Location:"https://evil.invalid/asset"}}));
assert.equal((await bad(req("serving-index.json"),{authorized:true})).status,502);
const ignored=makeNpxRelay({releaseTag:tag,assets},async()=>new Response("whole",{status:200}));
assert.equal((await ignored(req("serving-index.json"),{authorized:true})).status,502);
await assert.rejects(()=>createRangeClient(bytes,"0".repeat(64),reader));
const corrupt=await createRangeClient(bytes,pin,async(...args)=>{const b=await local(...args);b[0]^=1;return b;});
await assert.rejects(()=>corrupt.query(probes.queries[0].args),/pin mismatch/i);
receipt.requests=calls.length;receipt.bytes=calls.reduce((a,x)=>a+x.length,0);receipt.negative_checks=10;
console.log(JSON.stringify(receipt,null,2));
