// Every exact range group through the actual JavaScript query implementation.
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import {createRangeClient,digest} from "../CapitalSignal/corpgov/range-client.mjs";
const [root]=process.argv.slice(2),pin="174d77d9dced5bb678b6e21375e8babae67131710c6e844994ca959d907a1827";
const b=await fs.readFile(path.join(root,"serving-index.json"));assert.equal(await digest(b),pin);
const index=JSON.parse(b),list=[...index.routes.flatMap(r=>r.assets),...index.search.assets];
const bytes=new Map();for(const a of list){const x=await fs.readFile(path.join(root,a.name));assert.equal(x.length,a.bytes);assert.equal(await digest(x),a.sha256);bytes.set(a.name,x);}
let ranges=0,rangeBytes=0;const client=await createRangeClient(b,pin,async(name,offset,length,total)=>{const x=bytes.get(name);assert.equal(x.length,total);ranges++;rangeBytes+=length;return x.subarray(offset,offset+length);});
const tests=JSON.parse(await fs.readFile(path.join(root,"sql-query-reference.json"),"utf8"));let checked=0;const start=performance.now();
for(const {args,rows} of tests){
 const d=await client.query(args);
 assert.equal(d.total_observed_rows,rows.length);assert.equal(d.next_offset,null);assert.deepEqual(d.rows,rows,args.kind+":"+JSON.stringify(args));
 assert.equal(d.processing_coverage_complete,false);assert.equal(d.release_scope.accession,"0001903883-26-000002");
 assert.equal(d.source_commit,index.source_commit);assert.equal(d.archive_commit,index.archive_commit);assert.equal(d.serving_index_sha256,pin);
 checked+=rows.length;
}
assert.equal(tests.length,944);assert.equal(checked,2746);
const inv="cik:0001903883",period="2026-06-30";
for(const {args,rows} of tests.filter(t=>t.args.kind==="proposals"&&t.args.security)){
 const result=await client.query({...args,investor:inv});
 assert.deepEqual(result.rows,rows);
}
console.log(JSON.stringify({scope:"Local JS query of exact pinned assets vs independent physical SQL, no hosted acceptance",groups:tests.length,route_row_instances:checked,compound_investor_security_checks:tests.filter(t=>t.args.kind==="proposals"&&t.args.security).length,local_wall_ms:Math.round(performance.now()-start),range_requests:ranges,range_bytes:rangeBytes,canonical_admission:false},null,2));
