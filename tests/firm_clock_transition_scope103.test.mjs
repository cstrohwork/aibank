// node tests/firm_clock_transition_scope103.test.mjs ROOT
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {build} from "../scripts/firm_generation_delta_scope101.mjs";
import {prepare,compare,scan} from "../scripts/firm_clock_transition_scope103.mjs";

const root=process.argv[2], packet=prepare(root);
const args=["old","new","dir"].map(k=>root+"/"+k);
assert.equal(build(...args).clock_rows,0);
assert.throws(()=>build(...args,root+"/old"),/clock digest/);
assert.equal(build(...args,root+"/clocks").clock_rows,98);
assert.equal(packet.veto.length,1438);
assert.equal(packet.review.length,98);
assert.equal(packet.pilots.AAPL.removed.length,8);
assert.equal(packet.pilots.NVDA.removed.length,8);
assert.deepEqual(packet.pilots.AAPL.added,["0002170497-26-000004/5"]);
const all=packet.review.concat(packet.veto);
assert.equal(all.filter(x=>x.row[14]).length,195);
assert.ok(all.every(x=>x.row[13]===null && x.trade_date===null && x.effective_date===null));
assert.equal(packet.veto.filter(x=>x.row[14] && x.reason==="attribution_review").length,97);
assert.equal(packet.veto.filter(x=>x.row[11]==="add" && x.row[12]===null).length,828);
assert.deepEqual(new Set(packet.review.map(x=>x.row[14])),
  new Set(["2026-12-28T09:43:33-05:00","2026-12-28T13:41:42-05:00"]));
for (const axis of ["by_security","by_reporter"])
  assert.deepEqual(Object.values(packet[axis]).flat().sort(),all.map(x=>x.id).sort());
const source=packet.review.map(x=>x.row);
function phases() {
  return Array.from({length:3},()=>({by_security:structuredClone(source),by_reporter:structuredClone(source).reverse()}));
}
assert.equal(compare(packet,phases()),98);
for (const axis of ["by_security","by_reporter"]) {
  for (const mutate of [r=>r.pop(),r=>r[0][13]=r[0][8],r=>r[2][14]=null,
    r=>r[2][15]=r[90][15],r=>r[18]=packet.veto[5].row,r=>r[5]=r[6]]) {
    const test=phases();
    mutate(test[2][axis]);
    assert.throws(()=>compare(packet,test),new RegExp(axis));
  }
}
packet.baseline=scan(root,packet);
assert.equal(packet.baseline.total,3426412);
assert.equal(packet.baseline.absent,9606);
assert.equal(createHash("sha256").update(JSON.stringify(packet)+"\n").digest("hex"),
  "8a5e0f38280c76cb46bce7d3ba78a577a4026c305f1e18dceeec6d67b1657f27");
console.log("31 assertions passed",packet.baseline);
