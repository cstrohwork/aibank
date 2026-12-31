// Run with Node 20+, passing the three source paths in producer order.
// Use main 1838cabe102c994b4947ed2bbe03b4d5cb256ea3 CapitalSignal/data/fundamentals
// companyfacts/0001045810.json.gz and filed_statements/0001045810.json, then
// private Scope107 out/holds.json. Phase fixtures are not host evidence.
import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";
import {prepare,validate,compare} from "../scripts/us_ttm_exceptions_scope108.mjs";

const args=process.argv.slice(2,5).map(x=>readFileSync(x));
const packet=prepare(...args);
let tests=0;
function test(ok) {if (!ok) throw new Error("failed "+(tests+1));tests++;}
function rejects(fn,msg) {
  try { fn(); } catch(e) {test(e.message===msg);return;}
  throw new Error("accepted invalid evidence");
}
test(validate(packet).length===64);
test(packet.checks.map(x=>x.index).join()==="432,434,443,445,447,454");
const all=Object.values(packet.linked).flatMap(x=>Object.values(x));
test(all.length===30 && all.filter(x=>x.history!==null).length===18 &&
  all.filter(x=>x.cell).length===12);
test(packet.deltas.cost_of_revenue.join()==="-1000000,1000000" &&
  packet.deltas.revenue.join()==="-1000000,0" &&
  packet.deltas.gross_profit.join()==="0,-1000000");
for (let i=0;i<3;i++) {
  const changed=args.slice();
  changed[i]="{}";
  rejects(()=>prepare(...changed),"source digest");
}

function fixture(mutate=()=>{}) {
  const pins=[],seen=[];
  for(const phase of ["before","proposed","inverse"]) {
    const generation=(phase==="proposed"?"a":"b").repeat(64);
    const {cik,end,asOf}=packet;
    const summary={cik,period_end:end,as_of:asOf,frequency:"quarterly",
      derived:{ttm_revenue:null,ttm_operating_income:null,gross_margin:0.5}};
    const history={schema_version:1,periods:[end],
      derived:{ttm_revenue:[null],ttm_operating_income:[null]}};
    const observations=packet.checks.map(({key,reason})=>
      ({key,reason,denied:true,value:null,exportable:false,fallback:false}));
    if(phase==="proposed") mutate(summary,history,observations);
    const bytes=JSON.stringify({schema_version:1,issuer:{cik},generation:{sha256:generation},as_of:asOf,
      views:{quarterly:{summary,statement_history:history}}});
    const bundle=createHash("sha256").update(bytes).digest("hex");
    const context={phase,role:"test-only",selection:"c".repeat(64),generation,bundle};
    pins.push(context);
    seen.push({...context,observations,bytes});
  }
  return [pins,seen];
}
test(compare(packet,...fixture()).denials===18);
for (let i=0;i<6;i++)
  rejects(()=>compare(packet,...fixture((s,h,r)=>{r[i].value=0;})),"metric exposure or missing denial");
rejects(()=>compare(packet,...fixture((s,h,r)=>{r[0].fallback=true;})),"metric exposure or missing denial");
rejects(()=>compare(packet,...fixture((s,h,r)=>{r[5]=r[4];})),"metric exposure or missing denial");
rejects(()=>compare(packet,...fixture((s,h,r)=>r.pop())),"observation coverage");
rejects(()=>compare(packet,...fixture(s=>{s.derived.ttm_revenue=0;})),"summary fallback");
rejects(()=>compare(packet,...fixture((s,h)=>{h.derived.ttm_operating_income[0]=[0];})),"history fallback");
rejects(()=>compare(packet,...fixture((s,h)=>{delete h.derived.ttm_revenue;})),"history fallback");
rejects(()=>compare(packet,...fixture((s,h)=>{h.periods.push(packet.end);})),"projection context");
const [pins,seen]=fixture();
const changed=JSON.parse(seen[1].bytes);
changed.generation=seen[1].generation;
const badBytes=JSON.stringify(changed);
const digest=createHash("sha256").update(badBytes).digest("hex");
rejects(()=>compare(packet,pins.map((p,i)=>i===1?{...p,bundle:digest}:p),
  seen.map((s,i)=>i===1?{...s,bytes:badBytes,bundle:digest}:s)),"projection context");
seen[2].role="other";
rejects(()=>compare(packet,pins,seen),"binding");
seen[2].role=pins[2].role;
pins[2].selection=seen[2].selection="d".repeat(64);
rejects(()=>compare(packet,pins,seen),"transition or rollback");
packet.checks[0].value=0;
rejects(()=>validate(packet),"exception digest");
console.log(tests+" checks passed");
