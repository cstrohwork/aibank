// Deterministic JavaScript DOM harness against exact existing range bytes.
// It is not a Chromium or hosted-browser pass. Chromium test is separate.
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import os from "node:os";
import {pathToFileURL} from "node:url";
import {createHash,generateKeyPairSync,sign} from "node:crypto";
const [assets,staticDir,out,localHostDir]=process.argv.slice(2);
const sha=b=>createHash("sha256").update(b).digest("hex"),indexBytes=await fs.readFile(path.join(assets,"serving-index.json"));
const PIN="174d77d9dced5bb678b6e21375e8babae67131710c6e844994ca959d907a1827";assert.equal(sha(indexBytes),PIN);
const index=JSON.parse(indexBytes),names=new Map([...index.routes.flatMap(r=>r.assets),...index.search.assets,{name:"serving-index.json",bytes:indexBytes.length,sha256:PIN}].map(a=>[a.name,a]));
const data=new Map();
for(const [name,a] of names){const b=await fs.readFile(path.join(assets,name));assert.equal(sha(b),a.sha256);assert.equal(b.length,a.bytes);data.set(name,b);}
assert.equal(data.size,45);
// Optional exact disposable host transport, with test-only key and actual
// predecessor JWT predicate. No hosted assertion/account or network needed.
let hostRequest=null,hostRequests=0,staticReadbacks=0,certificateReads=0;
if(localHostDir){
 const {default:w}=await import(new URL("worker.mjs",pathToFileURL(path.resolve(localHostDir)+"/")));
 const origin="https://dashboard.ainvestmentbank.ai",issuer="https://aibank-ai.cloudflareaccess.com",identity="test@example.invalid";
 const env={CF_ACCESS_AUD:"npx-local-test",ADMIN_EMAIL_SHA256:sha(identity),NPX_ADMIN_PREVIEW_ENABLED:"true"};
 const {privateKey,publicKey}=generateKeyPairSync("rsa",{modulusLength:2048});
 const jwk={...publicKey.export({format:"jwk"}),kid:"test",alg:"RS256",use:"sig"};
 const enc=x=>Buffer.from(JSON.stringify(x)).toString("base64url");
 const msg=enc({alg:"RS256",kid:"test"})+"."+enc({email:identity,iss:issuer,aud:[env.CF_ACCESS_AUD],exp:Math.floor(Date.now()/1000)+600});
 const token=msg+"."+sign("RSA-SHA256",Buffer.from(msg),privateKey).toString("base64url");
 const fetcher=async(url,opts)=>{assert.equal(url,issuer+"/cdn-cgi/access/certs");assert.equal(opts.redirect,"manual");certificateReads++;return Response.json({keys:[jwk]});};
 hostRequest=async(url,headers={})=>{hostRequests++;return w.fetch(new Request(new URL(url,origin),{headers:{...headers,"Cf-Access-Jwt-Assertion":token}}),env,fetcher);};
}
const cwd=await fs.mkdtemp(path.join(os.tmpdir(),"npx-dom-")),downloads=[],blobs=new Map();
class Elem{
 constructor(tag,value=""){this.tagName=tag;this.value=value;this.children=[];this.textContent="";this.handlers={};this.dataset={};this.disabled=false;}
 append(...c){this.children.push(...c);}
 replaceChildren(...c){this.children=c;}
 addEventListener(k,fn){this.handlers[k]=fn;}
 click(){if(this.download){downloads.push({name:this.download,blob:blobs.get(this.href)});return;}return this.handlers.click?.({preventDefault(){}});}
}
const ids="results coverage status pages prev next csv full-csv result-title kind security investor topic period security-matches security-list investor-list topic-list search nvda kdp".split(" ");
const els=new Map(ids.map(id=>[id,new Elem(id)])),el=id=>els.get(id);
el("kind").options=[["security","Security · reporting investors"],["investor","Reporting investor"],["filings","Filing coverage and amendments"],["topic","Proposal topics"],["proposals","Ballot evidence"],["classifications","Vote classifications"],["activism","Historical governance dissent"]].map(([value,textContent])=>({value,textContent}));
el("period").value="2026-06-30";el("kind").value="proposals";el("investor").value="1903883";
globalThis.document={getElementById:el,createElement:tag=>new Elem(tag)};
let seq=0;URL.createObjectURL=blob=>{const id="blob:test:"+seq++;blobs.set(id,blob);return id;};URL.revokeObjectURL=id=>blobs.delete(id);
let pause=null;
function hold(name){
 let signal,release;const started=new Promise(r=>signal=r),gate=new Promise(r=>release=r);
 pause={name,signal,gate};return {started,release};
}
globalThis.fetch=async function(url,init){
 const name=url.split("/").at(-1),b=data.get(name);assert.ok(b,name);const [,lo,hi]=/^bytes=(\d+)-(\d+)$/.exec(init.headers.Range),a=Number(lo),z=Number(hi);
 if(pause?.name===name){const p=pause;pause=null;p.signal();await p.gate;}
 if(hostRequest){
  const r=await hostRequest(url,init.headers);assert.equal(r.status,206);
  assert.equal(r.headers.get("Content-Range"),`bytes ${a}-${z}/${b.length}`);
  assert.equal(r.headers.get("Content-Length"),String(z-a+1));
  assert.deepEqual(Buffer.from(await r.clone().arrayBuffer()),b.subarray(a,z+1));
  return r;
 }
 return new Response(b.subarray(a,z+1),{status:206,headers:{"Content-Range":`bytes ${a}-${z}/${b.length}`,"Content-Length":String(z-a+1)}});
};
const wait=async fn=>{for(let i=0;i<400;i++){if(fn())return;await new Promise(r=>setTimeout(r,5));}throw Error("Wait timeout: "+el("status").textContent);};
const submit=()=>el("search").handlers.submit({preventDefault(){}});
const numRows=()=>el("results").children[0]?.children[1]?.children.length||0;
try{
 if(hostRequest){
  for(const n of ["research.js","range-client.mjs","range-release-pin.mjs"]){
   const r=await hostRequest("/CapitalSignal/corpgov/"+n);assert.equal(r.status,200);const b=Buffer.from(await r.arrayBuffer());
   if(n==="range-release-pin.mjs")assert.match(b.toString(),new RegExp(PIN));
   else assert.deepEqual(b,await fs.readFile(path.join(staticDir,n)));
   await fs.writeFile(path.join(cwd,n),b);staticReadbacks++;
  }
 }else{
  for(const n of ["research.js","range-client.mjs"])await fs.copyFile(path.join(staticDir,n),path.join(cwd,n));
  await fs.writeFile(path.join(cwd,"range-release-pin.mjs"),`export const RELEASE_PIN={sha256:"${PIN}",bytes:${indexBytes.length}};`);
 }
 await fs.writeFile(path.join(cwd,"package.json"),'{"type":"module"}');
 await import(pathToFileURL(path.join(cwd,"research.js")));
 submit();await wait(()=>numRows()===100);
 assert.match(el("status").textContent,/205 observed/);
 assert.match(el("coverage").textContent,/one complete accession/);
 el("csv").click();assert.equal(downloads.length,1);
 await fs.writeFile(path.join(out,"page0.csv"),await downloads.at(-1).blob.text());
 el("next").click();await wait(()=>el("pages").textContent.includes("101"));
 el("csv").click();await fs.writeFile(path.join(out,"page100.csv"),await downloads.at(-1).blob.text());
 el("next").click();await wait(()=>numRows()===5);
 el("csv").click();await fs.writeFile(path.join(out,"page200.csv"),await downloads.at(-1).blob.text());
 await el("full-csv").click();assert.equal(downloads.length,4);await fs.writeFile(path.join(out,"full.csv"),await downloads.at(-1).blob.text());
 // Delayed real export reads, followed by KDP query. Old download suppressed.
 let h=hold("npx-range-proposals-investor.bin");const pending=el("full-csv").click();await h.started;
 el("kdp").click();await wait(()=>numRows()===1&&el("status").textContent.includes("49271V100"));
 h.release();await pending;assert.equal(downloads.length,4);assert.equal(el("full-csv").disabled,false);
 // Race on form change without submission: UI must show result kind, not edited input.
 el("kind").value="proposals";el("security").value="67066G104";el("investor").value="";
 h=hold("npx-range-proposals-security.bin");submit();await h.started;
 assert.equal(numRows(),0);assert.equal(el("csv").disabled,true);
 el("kind").value="investor";h.release();await wait(()=>numRows()===1);
 assert.equal(el("result-title").textContent,"Ballot evidence");assert.match(el("status").textContent,/67066G104/);
 const source=el("results").children[0].children[1].children[0].children.at(-1).children[0];
 assert.equal(source.href,"https://www.sec.gov/Archives/edgar/data/1903883/0001903883-26-000002.txt");
 await fs.writeFile(path.join(out,"dom-receipt.json"),JSON.stringify({scope:hostRequest?"Node DOM harness, exact local integrated Worker, synthetic signed JWT, actual served JS and every response range compared to retained bytes; not browser/hosted":"Node DOM harness, actual JS and exact 45 range byte assets; not browser/hosted",local_host_requests:hostRequests,static_readbacks:staticReadbacks,synthetic_certificate_reads:certificateReads,download_events:downloads.length,stale_export_suppressed:true,pending_title_bound:true,stale_table_cleared:true,source_link_exact:true},null,2)+"\n");
}finally{await fs.rm(cwd,{recursive:true,force:true});}
