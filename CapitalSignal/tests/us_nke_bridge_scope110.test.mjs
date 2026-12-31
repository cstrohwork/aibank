// Node 20+ tests/us_nke_bridge_scope110.test.mjs PRIOR_GZ LATEST_GZ MARKET_JSON
import {prepare,compare} from "../scripts/us_nke_bridge_scope110.mjs";
import {createHash} from "node:crypto";
import {gunzipSync} from "node:zlib";
import {readFileSync} from "node:fs";

const inputs=process.argv.slice(2,5).map(x=>readFileSync(x));
const p=prepare(...inputs);
const hash=createHash("sha256").update(JSON.stringify(p)+"\n").digest("hex");
let passed=0;
function assertThat(ok,msg) {
  if (!ok) throw new Error(msg);
  passed++;
}
function fails(f,why) {
  try { f(); } catch(e) {
    assertThat(e.message===why,"unexpected "+e.message);
    return;
  }
  throw new Error("accepted "+why);
}
assertThat(hash==="eb7b695a254522378a09aac1f545ddbe8c11632b4e0434821a319fae89696197","packet");
fails(()=>prepare(inputs[1],inputs[0],inputs[2]),"source digest");
const d=p.delta;
assertThat(d.additions.length===86 && d.unchanged===4807 && d.frameChanges.length===27,"movement");
assertThat(d.additions.every(x=>x.row[8]===p.accession && x.row[7]===p.as_of && x.row[11]==="Q2"),"new filing");
assertThat(d.additions.filter(x=>x.row[6]==="2026-11-30").length===41,"current vs comparatives");
assertThat(d.frameChanges.every(({old,next})=>old.row[12] && next.row[12]==="" &&
    old.row.every((v,i)=>i===12 || v===next.row[i])),"frame only");
assertThat(d.old.count-27+27+86===d.current.count && d.current.count===4920,"conservation");
assertThat(Object.keys(p.evidence).length===147 && Object.keys(p.choices).length===93,"lineage");
const fy=p.choices["net_income/2025-06-01/2026-05-31"];
assertThat(p.evidence[fy.selected].form==="10-K" && p.evidence[fy.rejected[0]].form==="DEF 14A","same day proxy");
const rows=p.metrics;
assertThat(rows.length===128 && rows.filter(r=>!r.reason).length===103,"decisions");
assertThat(rows.every(r=>r.input_ids.every(id=>p.evidence[id].filed<=p.as_of &&
    /^10-[QK]/.test(p.evidence[id].form)) && (r.review_value===null)===!!r.reason),"sources and holds");
assertThat(rows.every(r=>!r.exportable && r.value===null) && !p.admitted && !p.approved,"private");
function find(type,metric,calc="actual") {
  const result=rows.filter(x=>x.period_type===type && x.metric===metric && x.calculation===calc);
  if (result.length!==1) throw new Error("metric key");
  return result[0];
}
const q=(m,c)=>find("quarterly",m,c), annual=(m,c)=>find("annual",m,c), trailing=(m,c)=>find("ttm",m,c);
assertThat(q("revenue").start_date==="2026-09-01" && q("revenue").review_value===11023000000,"not H1");
assertThat(q("revenue","yoy").review_value===11023/12427-1,"exact prior Q2");
assertThat(q("revenue","qoq").review_value===11023/11213-1,"prior Q1");
assertThat(q("operating_income").review_value===820000000 && q("operating_income","qoq").reason==="missing_period","new concept");
assertThat(q("operating_cash_flow").review_value===416000000 && q("capital_expenditure").review_value===126000000,"discrete");
assertThat(q("free_cash_flow").review_value===290000000 && q("free_cash_flow","qoq").reason==="sign_change","negative Q1");
assertThat(q("net_margin","yoy").unit==="percentage_points" &&
    Math.abs(q("net_margin","yoy").review_value-100*(543/11023-792/12427))<1e-10,"margin");
assertThat(trailing("revenue").review_value===44487000000 && trailing("revenue").start_date==="2025-12-01","TTM");
assertThat(trailing("free_cash_flow").review_value===2009000000,"TTM FCF");
assertThat(trailing("free_cash_flow","yoy").review_value===2009/(3268-1194+401)-1,"TTM YoY");
assertThat(trailing("eps_diluted").reason==="nonadditive_per_share","EPS");
assertThat(annual("operating_income").reason==="missing_period","no proxy");
for (const [years,prior] of [[1,46309],[3,51217],[5,44538]])
  assertThat(Math.abs(annual("revenue","cagr_"+years+"y").review_value-((46398/prior)**(1/years)-1))<1e-11,"CAGR");
assertThat(p.market.latest_dei.end==="2015-07-17" && p.market.blocked.length===11 &&
  p.market.blocked.every(r=>r.value===null && r.reasons.includes("stale_actual_shares")),"no proxy shares");
assertThat(p.forward.length===3 && p.forward.every(x=>x.value===null && !x.vintage),"no inferred vintage");

// Independently project cache rows as query fixtures. This does not open a SQL database.
function fixture(bytes,pin) {
  const data=JSON.parse(gunzipSync(bytes));
  const r=[];
  for (const k in data.fields) for (const x of data.fields[k]) {
    r.push([data.cik,k,x.taxonomy,x.tag,x.unit,x.start??"",x.end,x.filed,x.accn,x.form,
      x.fy??null,x.fp??null,x.frame??"",x.val,data.source_url]);
  }
  return (sql,args)=>{
    if (args[0]!==data.cik || !sql.startsWith("SELECT ")) throw new Error("query");
    return sql.includes("FROM source_file") ? [[pin]] : r.slice().reverse();
  };
}
const previous=fixture(inputs[0],p.pins.prior), next=fixture(inputs[1],p.pins.latest);
assertThat(compare(inputs,[previous,next,previous]).rows.join()==="4834,4920,4834","round trip");
const damaged=(sql,args)=>{
  const rows=next(sql,args);
  if (sql.includes("FROM fact ")) {
    const index=rows.findIndex(r=>JSON.stringify(r)===JSON.stringify(d.frameChanges[0].next.row));
    if (index<0) throw new Error("missing frame");
    rows[index]=d.frameChanges[0].old.row;
  }
  return rows;
};
fails(()=>compare(inputs,[previous,damaged,previous]),"fact readback");
fails(()=>compare(inputs,[previous,next,next]),"source_file");
console.log({passed,hash});
