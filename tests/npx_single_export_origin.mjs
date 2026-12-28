import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import {promisify} from 'node:util';
import {execFile} from 'node:child_process';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {makeNpxRelay} from '../CapitalSignal/corpgov/range-relay.mjs';
import {createRangeClient} from '../CapitalSignal/corpgov/range-client.mjs';
import {pathToFileURL} from 'node:url';
const run=promisify(execFile),sha=b=>createHash('sha256').update(b).digest('hex');
const [candidate,metadata]=process.argv.slice(2);assert(candidate&&metadata);
const release=JSON.parse(await fs.readFile(metadata,'utf8'));
assert.equal(release.id,499930384);assert.equal(release.tag_name,'npx-serving-candidate-52160609707-1');
const events=[];
async function origin(url,init){
 const u=new URL(url);assert.equal(u.protocol,'https:');assert.ok(['github.com','release-assets.githubusercontent.com'].includes(u.hostname));
 assert.deepEqual(Object.keys(init.headers).sort(),['Accept-Encoding','Range']);
 const dir=await fs.mkdtemp(path.join(os.tmpdir(),'npx-probe-'));
 try{
  const h=path.join(dir,'h'),b=path.join(dir,'b'),start=performance.now();
  await run('curl',['-sS','--max-time','25','--max-filesize','8000000','-D',h,'-o',b,'-H','Range: '+init.headers.Range,'-H','Accept-Encoding: identity','--url',url],{maxBuffer:4000});
  const lines=(await fs.readFile(h,'utf8')).trim().split(/\r?\n\r?\n/).at(-1).split(/\r?\n/),status=Number(/^HTTP\/\S+\s+(\d+)/.exec(lines.shift())[1]),headers=new Headers();
  for(const line of lines){const i=line.indexOf(':');if(i>0)headers.append(line.slice(0,i),line.slice(i+1).trim());}
  const body=await fs.readFile(b);events.push({origin:u.hostname,status,bytes:body.length,ms:Math.round(performance.now()-start)});
  return new Response(body,{status,headers});
 }finally{await fs.rm(dir,{recursive:true,force:true});}
}
const {PREVIEW_CANDIDATE}=await import(pathToFileURL(path.resolve(candidate)));
assert.equal(PREVIEW_CANDIDATE.releaseTag,release.tag_name);assert.equal(PREVIEW_CANDIDATE.assets.length,45);
for(const a of PREVIEW_CANDIDATE.assets){const m=release.assets.find(x=>x.name===a.name);assert.equal(m.size,a.bytes);assert.equal(m.digest,'sha256:'+a.sha256);}
const relay=makeNpxRelay(PREVIEW_CANDIDATE,origin);
const readEvents=[];
async function read(name,offset,length,total){
 const req=new Request('https://dashboard.ainvestmentbank.ai/api/npx/v1/asset/'+name,{headers:{Range:'bytes='+offset+'-'+(offset+length-1)}});
 const res=await relay(req,{authorized:true});
 assert.equal(res.status,206);assert.equal(res.headers.get('Content-Range'),'bytes '+offset+'-'+(offset+length-1)+'/'+total);
 const b=new Uint8Array(await res.arrayBuffer());assert.equal(b.byteLength,length);readEvents.push({name,length,embedded:Object.hasOwn(PREVIEW_CANDIDATE.bootstrap,name)});return b;
}
const indexAsset=PREVIEW_CANDIDATE.assets.find(a=>a.name==='serving-index.json');
const b=await read(indexAsset.name,0,indexAsset.bytes,indexAsset.bytes);
const pin='6d8afd854434b2449f12bb85ce6d950cf1d61718c37eab00448903a484646efc',client=await createRangeClient(b,pin,read);
const started=performance.now(),args={kind:'proposals',security:'cusip:49271V100',period:'2026-06-30'},first=await client.query({...args,limit:100,offset:0});
assert.equal(first.total_observed_rows,4446);const firstMs=Math.round(performance.now()-started);
const d=await client.exportRows(args),rows=d.rows;
assert.equal(d.total_observed_rows,4446);assert.equal(d.next_offset,null);assert.equal(d.coverage.held_error_accessions,419);
assert(rows.every(r=>r.security_id===args.security&&/^[a-f0-9]{64}$/.test(r.source_raw_sha256)&&r.source_url.startsWith('https://www.sec.gov/Archives/')));
assert.equal(rows.length,4446);const sequence=sha(JSON.stringify(rows));assert.equal(sequence,'3c9e80df895cacb8a8f234612857b0680fa0549eb9b991f6f9e4e0fc424ea244');
assert.equal(events.filter(e=>e.status===206).length,3);
console.log(JSON.stringify({scope:'Actual GitHub release-origin redirected ranges through local pinned relay and complete bounded export, not hosted Cloudflare/API performance',release_tag:release.tag_name,index_sha256:pin,first_page_ms:firstMs,total_ms:Math.round(performance.now()-started),complete_KDP_rows:rows.length,range_requests:events.filter(e=>e.status===206).length,range_bytes:events.filter(e=>e.status===206).reduce((s,e)=>s+e.bytes,0),exact_row_sequence_sha256:sequence,client_ranges:readEvents.length,embedded_ranges:readEvents.filter(x=>x.embedded).length,readEvents,events},null,2));
