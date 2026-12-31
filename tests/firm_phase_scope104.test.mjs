// Node 20+ tests/firm_phase_scope104.test.mjs transition.json DATA RECEIPTS
// The three phases below are mutation fixtures only. They are never exported.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {compare} from "../scripts/firm_clock_transition_scope103.mjs";
import {prepare} from "../scripts/firm_phase_scope104.mjs";

const [file,root,source]=process.argv.slice(2);
const p=JSON.parse(readFileSync(file));
const sha=x=>createHash("sha256").update(JSON.stringify(x)+"\n").digest("hex");
const actual=prepare(file,root,source);
assert.equal(sha(actual),"893c4aa9ad92f6dce769d606bd05778153282c192cb4870d5082eb0deaea7349");
assert.deepEqual(actual.ranges.map(x=>x.native.position_clocks),[0,14,84]);
assert.equal(new Set(actual.hits.map(x=>x.id)).size,98);
assert.equal(actual.denied,9606);
assert.equal(actual.plan[0].expected_rows_sha256,actual.plan[2].expected_rows_sha256);
assert.notEqual(actual.plan[1].expected_rows_sha256,actual.plan[2].expected_rows_sha256);
assert.equal(actual.admitted,0);
const original=[0,1,2].map(sha);
const staged=[original[0],sha(4),sha(5)];
function fixture() {
  const phases=[];
  for(const [i,phase] of ["before","clocked","restored"].entries()) {
    const rows=p.review.map(x=>i===1?[...x.row]:[...x.row.slice(0,11),null,null,null,null,null]);
    phases.push({
      domain:"firm",generation:p.current.tuple,phase,mode:"disclosure_only",packet_sha256:actual.tx,
      capture:sha([phase]),previous:i?sha(phases[i-1]):null,range_sha256:[...(i===1?staged:original)],
      rollback_sha256:sha(original),range_rows:[1140519,1142838,1143055],
      disclosures:i===1?[0,14,84]:[0,0,0],negative_sha256:p.files["99/out/negative.json"],
      checked_by_range:[9606,9606,9606],denied_present:0,
      query_sha256:{by_security:sha([i,"s"]),by_reporter:sha([i,"r"]),source_key:sha([i,"k"])},
      by_security:rows,by_reporter:structuredClone(rows).reverse()
    });
  }
  return phases;
}
const phases=fixture(),pins=phases.map(sha);
assert.deepEqual(compare(p,phases,pins),{scope:"clock-only equality",rows:98,approved:false,admitted:0});
assert.throws(()=>compare(p,phases),/detached pins/);
assert.throws(()=>compare(p,Array(3).fill(phases[1]),pins),/phases/);
assert.throws(()=>compare(p,[phases[1],phases[0],phases[2]],pins));
assert.throws(()=>compare(p,phases,pins.slice().reverse()),/receipt pin/);
assert.throws(()=>compare({...p,approved:true},phases,pins),/packet/);
const negatives=[
  x=>x[2]=structuredClone(x[0]),x=>x[2].domain="fund",x=>x[2].generation=p.old.tuple,
  x=>x[2].phase="before",x=>x[2].rollback_sha256=sha(staged),x=>x[2].denied_present=1,
  x=>x[2].capture=x[0].capture,x=>x[2].previous=null,x=>x[2].mode="full_generation",
  x=>x[2].range_sha256=staged,x=>x[2].range_rows.reverse(),x=>x[2].checked_by_range[2]--,
  x=>x[2].negative_sha256=sha([]),x=>x[2].query_sha256=x[1].query_sha256,
  x=>x[2].approved=true,x=>x[2].disclosures[1]=14,x=>x[1].range_sha256=original
];
for(const axis of ["by_security","by_reporter"]) {
  negatives.push(x=>x[1][axis].pop(),x=>x[1][axis][3][13]="2026-12-28",
    x=>x[1][axis][1]=x[1][axis][0],x=>x[1][axis][1]=p.veto[0].row,
    x=>x[1][axis][1][7]++,x=>x[2][axis]=x[1][axis],x=>x[0][axis]=x[1][axis]);
}
for(const change of negatives) {
  const copy=fixture();
  change(copy);
  // Rechain and repin even invalid metadata. Structural checks must still reject it.
  if(copy[2].previous!==null)copy[2].previous=sha(copy[1]);
  assert.throws(()=>compare(p,copy,copy.map(sha)));
}
console.log({sha:sha(actual),mutation_rejections:negatives.length,physical_phases_verified:0});
