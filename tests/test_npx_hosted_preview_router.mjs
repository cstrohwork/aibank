import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import {makeNpxPreviewRouter,isNpxPreviewPath} from "../CapitalSignal/corpgov/hosted-preview-router.mjs";
const root=new URL("../CapitalSignal/corpgov/",import.meta.url);
const staticText=Object.fromEntries(["research.html","research.js","research.css","opposition.css","range-client.mjs"].map(n=>[n,fs.readFileSync(new URL(n,root),"utf8")]));
const index={name:"serving-index.json",bytes:4,sha256:"a".repeat(64)},assets=[index];
const host="https://dashboard.ainvestmentbank.ai",prefix="/CapitalSignal/corpgov/";
let authCalls=0,originCalls=0,forwarded;
const origin=async(_url,opts)=>{originCalls++;forwarded=opts;return new Response("abcd",{status:206,headers:{"Content-Range":"bytes 0-3/4","Content-Length":"4"}})};
const route=makeNpxPreviewRouter({releaseTag:"npx-serving-candidate-1-1",assets,staticText,authorize:async r=>{authCalls++;return r.headers.get("X-Test-Entitled")==="yes";}},origin);
const req=(path,init={})=>new Request(host+path,init);
const trusted={"X-Test-Entitled":"yes"};
test("same-host explicit paths, unchanged unrelated existing product",async()=>{
  for(const p of ["/","/investorprofiles/","/api/ownership/v1/positions","/CapitalSignal/corpgov-evil/"])assert.equal(await route(req(p)),null);
  assert.equal(isNpxPreviewPath(new Request("https://www.ainvestmentbank.ai"+prefix)),false);
  assert.equal(await route(new Request("https://dashboard.ainvestmentbank.ai:444"+prefix)),null);
});
test("all static and range data require existing entitlement, no fallback pilot exposure",async()=>{
  for(const p of [prefix,prefix+"range-client.mjs",prefix+"range-release-pin.mjs","/api/npx/v1/asset/serving-index.json"]){
    const res=await route(req(p));assert.equal(res.status,403);assert.match(res.headers.get("Cache-Control"),/no-store/);
  }
  assert.equal(originCalls,0);
});
test("exact source-backed research page replaces pilot route only inside opted-in preview",async()=>{
  for(const path of [prefix,prefix.slice(0,-1),prefix+"index.html",prefix+"research.html"]){
    const res=await route(req(path,{headers:trusted}));
    assert.equal(res.status,200);assert.equal(await res.text(),staticText["research.html"]);
    assert.match(res.headers.get("Content-Security-Policy"),/script-src 'self'/);
    assert.doesNotMatch(res.headers.get("Content-Security-Policy"),/unsafe-inline/);
    assert.equal(res.headers.get("Access-Control-Allow-Origin"),null);
  }
  for(const name of ["research.js","research.css","opposition.css","range-client.mjs"]){
    const res=await route(req(prefix+name,{headers:trusted}));assert.equal(await res.text(),staticText[name]);assert.equal(res.status,200);
  }
  const pin=await route(req(prefix+"range-release-pin.mjs",{headers:trusted}));
  assert.equal(await pin.text(),'export const RELEASE_PIN=Object.freeze('+JSON.stringify({sha256:index.sha256,bytes:4})+');\n');
  for(const name of ["opposition-pilot.json","range-relay.mjs","hosted-preview-router.mjs","research.html?extra=1","%72esearch.html"])assert.equal((await route(req(prefix+name,{headers:trusted}))).status,404);
});
test("range is bounded, no identity forwarding and no writes",async()=>{
  const path="/api/npx/v1/asset/serving-index.json";
  const res=await route(req(path,{headers:{...trusted,Range:"bytes=0-3",Authorization:"never-forward","Cf-Access-Jwt-Assertion":"never-forward",Cookie:"never-forward"}}));
  assert.equal(res.status,206);assert.equal(await res.text(),"abcd");
  assert.deepEqual(Object.keys(forwarded.headers).sort(),["Accept-Encoding","Range"]);
  for(const range of [undefined,"bytes=0-4","bytes=0-3,7-8","bytes=-3"]){
    const r=await route(req(path,{headers:{...trusted,...(range?{Range:range}:{})}}));assert.equal(r.status,416);
  }
  assert.equal((await route(req(path,{method:"POST",headers:trusted}))).status,405);
  assert.equal((await route(req(path+"?origin=evil",{headers:trusted}))).status,404);
  assert.equal((await route(req("/api/npx/v1/asset/npx-range-proposals-security.json",{headers:trusted}))).status,404);
  assert.equal(originCalls,1);
});
test("no authorized configuration or failed authorization cannot serve",async()=>{
  assert.throws(()=>makeNpxPreviewRouter({releaseTag:"npx-serving-candidate-1-1",assets,staticText}));
  assert.throws(()=>makeNpxPreviewRouter({releaseTag:"npx-serving-candidate-1-1",assets:[],staticText,authorize:()=>true}));
  assert.throws(()=>makeNpxPreviewRouter({releaseTag:"npx-serving-candidate-1-1",assets,staticText:{},authorize:()=>true}));
  const fail=makeNpxPreviewRouter({releaseTag:"npx-serving-candidate-1-1",assets,staticText,authorize:()=>{throw Error("test failure")}});
  assert.equal((await fail(req(prefix))).status,403);
  const falseish=makeNpxPreviewRouter({releaseTag:"npx-serving-candidate-1-1",assets,staticText,authorize:()=>({allowed:true})});
  assert.equal((await falseish(req(prefix))).status,403);
});
test("upstream Content-Length header is not sufficient; fixed-byte response prevents Workers chunked transport",async()=>{
  const req4=req("/api/npx/v1/asset/serving-index.json",{headers:{...trusted,Range:"bytes=0-3"}});
  const responseFor=bytes=>new Response(new ReadableStream({start(controller){for(const b of bytes)controller.enqueue(Uint8Array.from(b));controller.close();}}),{status:206,headers:{"Content-Range":"bytes 0-3/4","Content-Length":"4"}});
  for(const [parts,status] of [[[[1,2],[3,4]],206],[[[1,2]],502],[[[1,2,3,4,5]],502]]) {
    const candidate=makeNpxPreviewRouter({releaseTag:"npx-serving-candidate-1-1",assets,staticText,authorize:()=>true},async()=>responseFor(parts));
    const result=await candidate(req4);assert.equal(result.status,status);
    if(status===206){assert.equal(result.headers.get("Content-Length"),"4");assert.match(result.headers.get("Cache-Control"),/no-transform/);assert.deepEqual([...new Uint8Array(await result.arrayBuffer())],[1,2,3,4]);}
  }
});
test("already aborted client range does not continue fetching origin data",async()=>{
  const c=new AbortController();c.abort();
  const r=req("/api/npx/v1/asset/serving-index.json",{signal:c.signal,headers:{...trusted,Range:"bytes=0-3"}});
  const candidate=makeNpxPreviewRouter({releaseTag:"npx-serving-candidate-1-1",assets,staticText,authorize:()=>true},async(_u,opts)=>{
    assert.equal(opts.signal.aborted,true);throw Error("aborted upstream");
  });
  assert.equal((await candidate(r)).status,502);
});
