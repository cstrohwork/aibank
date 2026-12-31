// Node 20+ tests/firm_review_turnover_scope102.test.mjs OLD NEW DIR
import {turnover,verify,probe,verifyPlacement} from "../scripts/firm_review_turnover_scope102.mjs";
import {createHash} from "node:crypto";

const inputs = process.argv.slice(2,5);
let passed = 0;
function expect(b,s) {
  if (!b) throw new Error(s);
  passed++;
}
function reject(fn,message) {
  try { fn(); } catch (e) {
    expect(e.message===message,message+" got "+e.message);
    return;
  }
  throw new Error("missing failure "+message);
}
const p = turnover(...inputs);
const hash = createHash("sha256").update(JSON.stringify(p)+"\n").digest("hex");
expect(hash==="9ec13d67551231d8a1bdc5082fd84fff5a7c2aa21dac364ba55be432beea528c","packet");
expect(p.links.length===175 && p.links.filter(x=>x.masked).length===18,"masked routes");
const apple = p.links.find(x=>x.id==="cusip:037833100");
expect(apple.lost.join()==="0001509550-26-000013/6" && apple.gained.join()==="0002170497-26-000004/5","AAPL swap");
const etf = p.links.find(x=>x.id==="cusip:464287200");
expect(etf.lost.length===1 && etf.gained.length===2 && !etf.masked,"two independent reporters");
expect(p.deny.every(x=>!x.trade_date && !x.effective_date && !x.position_update),"dates");
expect(p.oldCount-1438+98===p.target && p.admitted===0,"denominator");
const oldRows = p.deny.map(x=>x.row);
const currentRows = p.current.map(x=>x.row);
const ranges = [[],currentRows.slice(0,14),currentRows.slice(14)];
verifyPlacement(p,ranges);
expect(ranges.map(a=>a.length).join()==="0,14,84","partitions");
reject(()=>verifyPlacement(p,[[],ranges[2],ranges[1]]),"review projection");
reject(()=>verifyPlacement(p,[oldRows,ranges[1],ranges[2]]),"review projection");
const stale = ranges[2].slice();
stale[4] = oldRows[5];
expect(stale[4][0]===ranges[2][4][0],"counts and security agree");
reject(()=>verifyPlacement(p,[[],ranges[1],stale]),"review projection");
reject(()=>verify(inputs,"wrong","wrong",{},[]),"source digest");

// Simulate query responses from the normalized batch only. No native SQL claim.
function reader(mutate) {
  return (sql,args)=>{
    if (!sql.startsWith("SELECT ")) throw new Error("writes forbidden");
    let result;
    if (sql.endsWith(" FROM generation")) result = [[...p.oldMarket.tuple,"firm-review-"+p.oldMarket.tuple[1]]];
    else if (sql.includes("count(*)")) result = [[p.oldCount]];
    else if (sql.includes("by_security")) result = oldRows.filter(x=>x[0]===args[0] && args.slice(1).includes(x[2]));
    else if (sql.includes("source_key")) result = oldRows.filter(x=>x[6]===args[0]);
    else if (sql.includes("by_reporter")) result = oldRows.filter(x=>x[2]===args[0]);
    else throw new Error(sql);
    return mutate(sql,result);
  };
}
expect(probe(inputs,reader((sql,r)=>r)).length===97,"legacy");
for (const [axis,error] of [["by_reporter","reporter mismatch"],["source_key","reporter mismatch"],["by_security","security mismatch"]])
  reject(()=>probe(inputs,reader((s,r)=>s.includes(axis) ? [] : r)),error);
reject(()=>probe(inputs,reader((s,r)=>s.includes("count(*)") ? [[3435920]] : r)),"review generation");
reject(()=>probe(inputs,reader((s,r)=>s.includes("generation") ? [p.oldMarket.tuple] : r)),"review generation");
reject(()=>probe(inputs,reader((s,r)=>r.map(x=>x.length===11 ? [...x.slice(0,4),"0",...x.slice(5)] : x))),"review rows");
console.log({passed,hash});
