// node tests/firm_generation_delta_scope101.test.mjs OLD_MANIFEST NEW_MANIFEST DIR
import {build, compare} from "../scripts/firm_generation_delta_scope101.mjs";
import {createHash} from "node:crypto";

const [oldPath,newPath,folder] = process.argv.slice(2);
const inputs = [oldPath,newPath,folder];
let passed = 0;
function requireTrue(v,label) {
  if (!v) throw new Error(label);
  passed++;
}
function denies(action, reason) {
  try { action(); } catch (e) {
    requireTrue(e.message === reason, reason+" got "+e.message);
    return;
  }
  throw new Error("expected "+reason);
}
const p = build(...inputs);
const digest = createHash("sha256").update(JSON.stringify(p)+"\n").digest("hex");
requireTrue(digest === "de1e7a009bd39ab2b55cdd9e23548387788d86929d91a17b110b2ab884c3de75","golden");
requireTrue(p.ledger.map(r=>r.selected).join() === "0,14,0,0,0,84","same-day siblings");
requireTrue(p.ledger.map(r=>r.excluded).join() === "14,0,75,73,79,0","other periods");
requireTrue(p.rows[0][2] === "cik:0001670322" && !p.rows[0][6].startsWith("0001670322"),"agent");
requireTrue(p.rows.every(r=>r[10]==="2026-09-30") && p.rows.length===98,"current");
requireTrue(p.lineage.every(r=>!r.trade_date && !r.effective_date && !r.sec_accepted_at &&
            !r.first_public_filed_on && !r.latest_public_update_on && r.revision==="original"),"clocks");
requireTrue(new Set(p.rows.map(r=>r[0])).size === 97 &&
            p.rows.filter(r=>r[0]==="cusip:464287200").map(r=>r[7]).join()==="3,29","cross-manager");
denies(()=>build(newPath,oldPath,folder),"source digest");
denies(()=>build(...inputs,newPath),"clock digest");

// Readback fixtures derived from source rows only. No physical observation.
const lookup = new Map(p.rows.map(r=>[r[6]+"/"+r[7],r]));
function fixture(g) {
  const state = {generation:[g.tuple],counts:[[g.counts.position_rows,g.counts.security_count,
                  g.counts.reporter_count,g.counts.filing_count]]};
  for (const axis of Object.keys(p.index))
    state[axis] = g===p.old ? [] : p.index[axis].map(k=>lookup.get(k).slice());
  return state;
}
function exercise(change) {
  const phases = [fixture(p.old),fixture(p.current),fixture(p.old)];
  change(phases);
  return compare(...inputs,phases);
}
requireTrue(exercise(()=>{}).compared === 98,"round trip");
for (const axis of Object.keys(p.index)) {
  denies(()=>exercise(s=>s[1][axis].pop()),axis);
  denies(()=>exercise(s=>s[1][axis][0][4]="1.0"),axis);
  denies(()=>exercise(s=>s[2][axis].push(p.rows[0])),axis);
}
denies(()=>exercise(s=>s[1].generation=[p.old.tuple]),"generation");
denies(()=>exercise(s=>s[1].generation=[["wrong",...p.current.tuple.slice(1)]]),"generation");
denies(()=>exercise(s=>s[0].counts[0][0]++),"generation");
denies(()=>exercise(s=>s[1].by_security.reverse()),"by_security");
denies(()=>exercise(s=>s.pop()),"phase count");
console.log({passed,digest});
