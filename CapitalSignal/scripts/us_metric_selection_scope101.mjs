// Private, offline evidence only. #84 must authenticate inputs and both decisions
// independently. Consistency never grants access, export or a release.
import {createHash} from "node:crypto";
import {prepareStatements} from "./us_statement_policy_scope98.mjs";

const source = "b0e56a1047d8b1155f66317a386feea776d250e9872b6af50306438bf69764f0";
const policy = "bb7da1b4d525f0d7bac2e78ba6e5df321b50e9748c284504e10974f0b37483af";
const history = "462c50f44d07aa8d9f50b73d0b523ef5f1793f48575ee1df357872ad638c0518";
const dimensions = ["cik","period_type","period_end","metric","calculation","as_of","formula_version"];
const encode = x => Buffer.from(JSON.stringify(x)+"\n");
const sha = x => createHash("sha256").update(x).digest("hex");

function check(ok,reason) {
  if (!ok) throw new Error(reason);
}

function copy(bytes,cap) {
  check(bytes instanceof Uint8Array && bytes.length>0 && bytes.length<=cap,"size");
  return Buffer.from(bytes);
}

function load(entries) {
  const files = new Map();
  for (const [name,bytes] of entries) {
    check(files.size<4 && !files.has(name),"duplicate or excess input");
    files.set(name,copy(bytes,250000));
  }
  function read(name,pin) {
    check(files.has(name) && sha(files.get(name))===pin,"digest "+name);
    return JSON.parse(files.get(name));
  }
  const meta = read("receipt.json",source);
  check(meta.policy===policy && meta.approved===false && meta.admitted===0,"policy");
  const payload = name => read(name,meta.files[name]);
  return {decisions:payload("decisions.json"), deps:payload("dependencies.json"),
    rows:payload("review.json")};
}

export async function prepareMetrics(pack95,entries99,trust) {
  check(trust?.dependencies===source && trust.policy===policy,"input trust");
  const {decisions,deps,rows} = load(entries99);
  const statements = await prepareStatements(pack95,trust.input);
  const bytes = statements.inventory();
  check(sha(bytes)===history,"statement inventory");
  const eligible = new Map(JSON.parse(bytes).filter(x=>x.id && x.status==="statement_only" &&
    x.path[0]==="statement_history" && x.path[1]==="statements").map(x=>[x.id,x.key]));
  const ready = new Map(), slots = new Set(), keys = new Set();
  const inventory = decisions.map(d=>{
    const {key,slot,reason} = d;
    const label = JSON.stringify(key);
    check(!keys.has(label) && d.value===null && d.exportable===false,"decision");
    keys.add(label);
    if (slot===null) {
      check(reason,"denial reason");
      return {key,reason,id:null,statements:[]};
    }
    const r = rows[slot];
    check(!reason && r && !slots.has(slot) && r.status==="available" && Number.isFinite(r.value) &&
      JSON.stringify(dimensions.map(k=>r[k]))===label && r.input_ids.length &&
      JSON.stringify(r.input_ids)===JSON.stringify(d.operand_ids),"review slot");
    slots.add(slot);
    const ids = r.input_ids.map(i=>{
      const dep = deps[i];
      check(dep && !dep.reason && dep.cik===r.cik && eligible.has(dep.statement_id) &&
        JSON.stringify(eligible.get(dep.statement_id))===JSON.stringify(dep.key),"history dependency");
      return dep.statement_id;
    });
    const {start_date,currency,unit,value,basis,method} = r;
    const row = {key,start_date,currency,unit,value,basis,method,statements:ids};
    const id = sha(encode({source,history,row}));
    check(!ready.has(id),"projection collision");
    ready.set(id,row);
    return {key,reason:null,id,statements:ids};
  });
  check(keys.size===608 && ready.size===292 && slots.size===rows.length,"coverage");
  const ledger = encode(inventory), inventoryHash = sha(ledger);

  function preview(statementSelection,statementBody,metricSelection,pins) {
    const {cik,audience,release,statementSelection:selection,statementBody:artifact,
      metricSelection:decision,inventory:pin} = pins;
    check(pin===inventoryHash && typeof cik==="string" && /^\d{10}$/.test(cik),"context");
    const chosen = copy(statementSelection,250000);
    statements.verify(chosen,copy(statementBody,4290789),
      {selection,artifact,inventory:history,audience,release});
    const raw = copy(metricSelection,32000);
    check(sha(raw)===decision,"decision digest");
    const {metrics} = JSON.parse(raw);
    check(Array.isArray(metrics) && metrics.length && metrics.length<=ready.size &&
      metrics.every((id,i)=>ready.get(id)?.key[0]===cik && (!i || metrics[i-1]<id)),"metric policy");
    const context = {cik,audience,release,inventory:inventoryHash,statementSelection:selection,
      statementBody:artifact};
    check(raw.equals(encode({schema:"cs227-metric-selection-101.1",...context,metrics})),
      "canonical metric selection");
    const projected = metrics.map(id=>ready.get(id));
    const required = [...new Set(projected.flatMap(r=>r.statements))].sort();
    check(JSON.stringify(required)===JSON.stringify(JSON.parse(chosen).cells),"dependency set");
    return encode({schema:"cs227-metric-slice-101.1",...context,metricSelection:decision,rows:projected});
  }

  function verify(statementSelection,statementBody,metricSelection,body,pins) {
    const expected = preview(statementSelection,statementBody,metricSelection,pins);
    check(sha(expected)===pins.metricBody && expected.equals(copy(body,1000000)),"metric artifact");
    return sha(expected);
  }
  return Object.freeze({inventory:()=>Buffer.from(ledger),preview,verify});
}
