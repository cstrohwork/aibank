// #227 offline evidence for #84. This adapter never fetches, authorizes or serves.
import {createHash} from "node:crypto";
import {gunzipSync} from "node:zlib";
import {readFileSync,writeFileSync} from "node:fs";
import {pathToFileURL} from "node:url";

function requireThat(value,reason) {
  if (!value) throw new Error(reason);
}
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const line = data => JSON.stringify(data)+"\n";
function pinned(raw,pin,compressed=false) {
  requireThat(sha(raw)===pin,"source digest");
  return JSON.parse(compressed?gunzipSync(raw):raw);
}

const CIK="0001045810", END="2026-10-25", ASOF="2026-12-27";
const inputs={
  companyfacts:"651673df8e957c6a9aa09a9fb4c19ef12b2fb6dcb20c1c5d4f15b2eb309bfa87",
  filed:"190425d7ab7caf64c0836319e5a6c07f2b81652f02be21c4b69d3d58af90ec9e",
  holds:"4073fbc38f6b71ce871b2163d3aa0a50cf053414731df72ffb622e55fe8ca30b"
};
const series=[
  ["revenue","Revenues","Revenue",3],
  ["cost_of_revenue","CostOfRevenue","Cost of revenue",4],
  ["gross_profit","GrossProfit","Gross profit",5],
  ["research_and_development","ResearchAndDevelopmentExpense","Research and development",7],
  ["selling_general_administrative","SellingGeneralAndAdministrativeExpense","Sales, general and administrative",8],
  ["operating_income","OperatingIncomeLoss","Operating income",10]
];
const windows=[
  ["q1","2026-01-26","2026-04-26","Q1","052","2026-05-20"],
  ["q2","2026-04-27","2026-07-26","Q2","075","2026-08-26"],
  ["h1","2026-01-26","2026-07-26","Q2","075","2026-08-26"],
  ["q3","2026-07-27",END,"Q3","101","2026-12-09"],
  ["nine","2026-01-26",END,"Q3","101","2026-12-09"]
];

function unique(rows,predicate) {
  const indexes=[];
  rows.forEach((x,i)=>{if(predicate(x)) indexes.push(i);});
  requireThat(indexes.length===1,"missing or ambiguous source");
  return indexes[0];
}

export function prepare(company,filer,denials) {
  const facts=pinned(company,inputs.companyfacts,true);
  const filed=pinned(filer,inputs.filed);
  const holds=pinned(denials,inputs.holds);
  const q=filed.periods.quarterly, h=filed.quarterly_history;
  const tab=q.statements.income_statement;
  requireThat(facts.cik===CIK && filed.cik===CIK && h.source_sha256===inputs.companyfacts &&
    h.source_url===facts.source_url && q.accession===CIK+"-26-000101" &&
    q.form==="10-Q" && q.period_end===END && q.filed==="2026-12-09" &&
    tab.rows[0][0].text.includes("USD ($)") && tab.rows[0][0].text.includes("$ in Millions") &&
    tab.rows[0][1].text==="3 Months Ended" && tab.rows[0][2].text==="9 Months Ended" &&
    [0,2].every(i=>tab.rows[1][i].text==="Oct. 25, 2026"),"filing");
  const linked={},deltas={};
  for (const [name,tag,label,row] of series) {
    const points=linked[name]={};
    const source=facts.fields[name];
    for (const [key,start,end,fp,id,date] of windows) {
      const ordinal=unique(source,r=>r.start===start && r.end===end && r.accn===CIK+"-26-000"+id);
      const r=source[ordinal];
      requireThat(r.fy===2027 && r.fp===fp && r.taxonomy==="us-gaap" && r.tag===tag &&
        r.unit==="USD" && r.form==="10-Q" && r.filed===date && r.filed<=ASOF &&
        Number.isSafeInteger(r.val),"period or unit");
      const history=key.startsWith("q")?unique(h.history[name],x=>line(x)===line(r)):null;
      const column=key==="q3"?1:key==="nine"?3:null;
      let cell=null;
      if (column!==null) {
        const raw=tab.rows[row][column].text;
        requireThat(tab.rows[row][0].text===label &&
          Number(raw.replace(/^\$ /,"").replaceAll(",",""))*1e6===r.val,"cell");
        cell={row,column,raw};
      }
      points[key]={ordinal,history,cell,fact:r};
    }
    const v=k=>points[k].fact.val;
    deltas[name]=[v("q1")+v("q2")-v("h1"),v("h1")+v("q3")-v("nine")];
  }
  for(const [key] of windows) {
    const [sales,cost,gross,research,admin,operating]=series.map(([name])=>linked[name][key].fact.val);
    requireThat(sales-cost===gross && gross-research-admin===operating,"income statement tie");
  }
  const checks=Object.entries(holds).map(([name,{index,decision,components}])=>{
    const {key,reason}=decision;
    requireThat(key[0]===CIK && key[1]==="ttm" && key[2]===END && key[3]===name &&
      key[4]==="actual" && key[5]===ASOF && reason==="hold_quarter_sum_difference" &&
      decision.value===null && decision.slot===null && decision.exportable===false &&
      components.some(m=>deltas[m]?.some(n=>n!==0)),"exception");
    return {index,key,reason,components,value:null,exportable:false};
  });
  requireThat(checks.length===6,"denial coverage");
  return {schema:"cs227-exceptions-108.1",cik:CIK,end:END,asOf:ASOF,currency:"USD",inputs,
    factsUrl:facts.source_url,statementUrl:tab.source_url,linked,
    deltaOrder:["q1+q2-h1","h1+q3-nine"],deltas,checks,admitted:0,grants:0};
}

export const outputPin="7966058ab1f6e554798394440750b7c5a8e4506ef97c1b97f3be1fc0f1e6154b";
export function validate(packet) {
  requireThat(sha(line(packet))===outputPin,"exception digest");
  return outputPin;
}

// Offline reader for independently authenticated observations only. #84 must
// supply trusted phase pins, actual role and selected payload hashes. generation is
// the SQL SHA256, selection is the independently pinned role decision SHA256,
// bundle is SHA256 of the decoded issuer JSON bytes before parsing. A denial
// means no metric payload, no export and no fallback. Do not substitute errors,
// timeouts or missing routes. A successful comparison has no approval effect.
function exactKeys(obj,names) {
  return obj && typeof obj==="object" && !Array.isArray(obj) &&
    line(Object.keys(obj).sort())===line([...names].sort());
}
function comparePhase(packet,expected,seen,phase) {
  const context=["phase","role","selection","generation","bundle"];
  requireThat(exactKeys(expected,context) && expected.phase===phase &&
    typeof expected.role==="string" && expected.role.trim() &&
    ["selection","generation","bundle"].every(k=>/^[a-f0-9]{64}$/.test(expected[k]) &&
      typeof expected[k]==="string") &&
    exactKeys(seen,[...context,"observations","bytes"]) &&
    context.every(k=>seen[k]===expected[k]) && sha(seen.bytes)===expected.bundle,"binding");
  const data=JSON.parse(seen.bytes);
  const {summary,statement_history:hist}=data.views.quarterly;
  requireThat(data.schema_version===1 && data.issuer.cik===CIK && data.generation?.sha256===expected.generation &&
    summary.cik===CIK && summary.period_end===END && summary.frequency==="quarterly" &&
    summary.as_of===data.as_of && /^2026-12-(27|28|29|30|31)$/.test(data.as_of) && hist.schema_version===1 &&
    Array.isArray(hist.periods) && hist.periods[0]===END &&
    new Set(hist.periods).size===hist.periods.length,"projection context");
  const rows=seen.observations;
  requireThat(Array.isArray(rows) && rows.length===packet.checks.length,"observation coverage");
  for (const [i,{key,reason}] of packet.checks.entries()) {
    const r=rows[i];
    requireThat(exactKeys(r,["key","reason","denied","value","exportable","fallback"]) &&
      line(r.key)===line(key) && r.reason===reason && r.denied===true && r.value===null &&
      r.exportable===false && r.fallback===false,"metric exposure or missing denial");
    // The existing native projection defines two of these six TTM aliases.
    // Preserve ordinary single-quarter margins and four-quarter net income.
    const alias="ttm_"+key[3],required=["revenue","operating_income"].includes(key[3]);
    if (required || Object.hasOwn(summary.derived,alias))
      requireThat(summary.derived[alias]===null,"summary fallback");
    if (required || Object.hasOwn(hist.derived,alias)) {
      const values=hist.derived[alias];
      requireThat(Array.isArray(values) && values.length===hist.periods.length &&
        values[0]===null,"history fallback");
    }
  }
}

export function compare(packet,pins,seen) {
  validate(packet);
  const phases=["before","proposed","inverse"];
  requireThat(Array.isArray(pins) && Array.isArray(seen) && pins.length===3 && seen.length===3,
    "phase coverage");
  phases.forEach((phase,i)=>comparePhase(packet,pins[i],seen[i],phase));
  requireThat(pins.every(p=>p.role===pins[0].role) &&
    ["selection","generation","bundle"].every(k=>pins[0][k]===pins[2][k]) &&
    (pins[0].selection!==pins[1].selection || pins[0].generation!==pins[1].generation),
    "transition or rollback");
  return {denials:18,grants:0};
}

// Usage: node us_ttm_exceptions_scope108.mjs COMPANY_GZ FILED_JSON HOLDS_JSON OUT
if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  const [company,filer,holds,out]=process.argv.slice(2);
  const packet=prepare(readFileSync(company),readFileSync(filer),readFileSync(holds));
  const pin=validate(packet);
  writeFileSync(out,line(packet),{mode:0o600,flag:"wx"});
  console.log(pin);
}
