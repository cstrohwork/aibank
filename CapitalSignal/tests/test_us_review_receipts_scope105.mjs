// Run from CapitalSignal. Only retained files and fresh private scratch.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {execFileSync} from "node:child_process";
import {mkdirSync,readFileSync,writeFileSync,unlinkSync,copyFileSync,symlinkSync,readdirSync} from "node:fs";
import {join,resolve} from "node:path";
import {verifyOffline} from "../scripts/us_review_receipts_scope105.mjs";

const [db,old,current,pack,policy,work] = process.argv.slice(2);
const sha = buf=>createHash("sha256").update(buf).digest("hex");
const hash = x=>sha(Buffer.from(JSON.stringify(x)+"\n"));
const read = (dir,name)=>JSON.parse(readFileSync(join(dir,name)));
const replay = (a,b)=>execFileSync("python",["-IB","scripts/us_review_facts_scope105.py",
  db,a,b,pack,policy],{stdio:["ignore","pipe","pipe"]});
mkdirSync(work,{mode:0o700});
const out = join(work,"out"), source = join(work,"input.json");
const begin = performance.now();
writeFileSync(source,replay(old,current));
const code = ["scripts/us_review_receipts_scope105.mjs",pack,policy,source,out];
const digest = execFileSync(process.execPath,code).toString().trim();
assert.equal(verifyOffline(out),digest);
console.error("build and readback ms",performance.now()-begin);

const meta = read(out,"receipt.json"), {issuers} = read(out,"facts.json");
assert.deepEqual([meta.approved,meta.grants,meta.admitted,meta.exports],[false,[],0,0]);
const ledger = read(out,"decisions.json");
const denied = ledger.filter(x=>x.reason);
assert.equal(ledger.length,608);
assert.equal(denied.length,316);
assert(ledger.every(x=>x.value===null && x.exportable===false &&
  (x.reason ? x.slot===null : Number.isInteger(x.slot))));
const ban = new Set(denied.map(d=>hash(d.key)));
const market = read(out,"market_holds.json").flatMap(x=>x.denied_keys);
assert.equal(market.length,56);
assert(market.every(k=>ban.has(hash(k))));
const forward = read(out,"forward_holds.json");
assert.equal(forward.length,84);
assert(forward.every(d=>d.value===null && d.reason));
const actual = read(policy,"review.json");
const deps = read(policy,"dependencies.json");
const decision = new Map(ledger.map(d=>[hash(d.key),d]));
const seen = new Set();
let edges=0, cells=0, facts=0, rejected=0;
for (const group of meta.subsets) {
  const {cik,release,audience} = group;
  const proof = issuers[cik];
  const get = tag=>read(out,cik+"."+tag+".json");
  const body = get("statement-body"), metrics = get("metric-body");
  const ids = get("statement-selection").cells;
  assert.equal(audience,"offline_issuer_review_only");
  assert.equal(proof.before.content,proof.after.content);
  assert.equal(body.release,release);
  assert.equal(metrics.release,release);
  assert.equal(metrics.cik,cik);
  const projected = [];
  for (const {cells:rows,...header} of body.panels) {
    assert.equal(header.cik,cik);
    for (const row of rows) {
      const id = hash({schema:"cs227-statement-slice-97.1",
        receipt:"ae71cadcf3ebdfb5efb0544fc347157438c68e912aaefef09a1c4df092ee3837",header,row});
      projected.push(id);
      assert.equal(proof.cells[id].length,row.sources.length);
      row.sources.forEach((ref,i)=>{
        const f = proof.facts[proof.cells[id][i]];
        assert.equal(f.cik,cik);
        assert.equal(f.metric,row.key[3]);
        for (const k of Object.keys(ref)) assert.equal(f[k],ref[k]);
      });
    }
  }
  assert.deepEqual(projected.sort(),ids);
  assert.deepEqual([...new Set(metrics.rows.flatMap(x=>x.statements))].sort(),ids);
  assert.equal(metrics.rows.length,group.review);
  cells+=ids.length;
  facts+=Object.keys(proof.facts).length;
  const computed = metrics.rows.map(row=>{
    const key = hash(row.key), d = decision.get(key);
    assert(d && !ban.has(key) && !seen.has(key) && row.key[0]===cik);
    seen.add(key);
    assert.equal(actual[d.slot].value,row.value);
    assert.deepEqual(row.statements,d.operand_ids.map(i=>deps[i].statement_id));
    edges+=row.statements.length;
    return hash({source:"b0e56a1047d8b1155f66317a386feea776d250e9872b6af50306438bf69764f0",
      history:meta.history,row});
  });
  assert.deepEqual(computed,get("metric-selection").metrics);
}
assert.deepEqual([seen.size,edges,cells,facts],[292,782,186,180]);

// Substituted caches, recipient, missing operand, mixed issuer, extra file,
// altered bytes and self-consistent replacement digests must fail closed.
assert.throws(()=>replay(old,old),/digest/);
assert.throws(()=>replay(current,current),/digest/);
rejected+=2;
const alt = join(work,"mutations");
mkdirSync(alt,{mode:0o700});
for (const f of readdirSync(out)) copyFileSync(join(out,f),join(alt,f));
const reject = ()=>{assert.throws(()=>verifyOffline(alt));rejected++;};
for (const name of Object.keys(meta.files)) {
  const path = join(alt,name);
  const original = readFileSync(path);
  writeFileSync(path,Buffer.concat([original,Buffer.from(" ")]));
  reject();
  writeFileSync(path,original);
}
const name = "0000320193.statement-selection.json";
const altered = read(alt,name);
altered.audience = "public";
altered.cells.pop();
writeFileSync(join(alt,name),JSON.stringify(altered)+"\n");
meta.files[name]=sha(readFileSync(join(alt,name)));
writeFileSync(join(alt,"receipt.json"),JSON.stringify(meta)+"\n");
reject();
copyFileSync(join(out,"receipt.json"),join(alt,"receipt.json"));
copyFileSync(join(out,name),join(alt,name));
writeFileSync(join(alt,"extra"),"");
reject();
unlinkSync(join(alt,"extra"));
unlinkSync(join(alt,name));
reject();
symlinkSync(resolve(out,name),join(alt,name));
reject();
unlinkSync(join(alt,name));
copyFileSync(join(out,name),join(alt,name));
copyFileSync(join(out,"0000320193.metric-body.json"),join(alt,"0001045810.metric-body.json"));
reject();
const result = {schema:meta.schema,receipt:digest,source:meta.proof,sql:meta.sql,current:meta.current,
  issuers:meta.subsets.map(({cik,review,held,cells,facts})=>({cik,review,held,cells,facts})),
  keys:ledger.length,review:seen.size,held:denied.length,edges,cells,facts,market:market.length,
  forward:forward.length,rejected,approved:false,grants:[],admitted:0,exports:0};
console.log(JSON.stringify(result));
