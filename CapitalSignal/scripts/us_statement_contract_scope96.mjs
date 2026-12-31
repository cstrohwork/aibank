// Offline #227 input contract. No network, rendering, transport or permission grants.
// Pass independently authenticated pins and exact Scope95 bytes, never an approved flag.
const RECEIPT = "ae71cadcf3ebdfb5efb0544fc347157438c68e912aaefef09a1c4df092ee3837";
const GENERATION = {
  sha256: "d09129748c9a0c5446905a2060f80cc7a537df7b2463becdfa4012d2bca719de",
  manifest_sha256: "8d32574fe91a7771a5e61fc5640a7f5a32256adc497d93477426065816b212be",
  source_revision: "663e4a09e5136c855905bc39899a6c43604364a2"
};
const PROJECTION = "b9284e23dc3b9fa234ae281fcf427959a508fbbb6618cf24f99712a3679965a5";
const metricFields = ["cik","period_type","period_end","metric","calculation","as_of","formula_version"];
const json = JSON.stringify;

function requireThat(ok, message) {
  if (!ok) throw new Error(message);
}

function immutable(x) {
  if (x && typeof x === "object" && !Object.isFrozen(x)) {
    for (const v of Object.values(x)) immutable(v);
    Object.freeze(x);
  }
  return x;
}

function exactKeys(o, keys) {
  return o && json(Object.keys(o).sort()) === json([...keys].sort());
}

function generation(g) {
  return exactKeys(g,Object.keys(GENERATION)) &&
    Object.entries(GENERATION).every(([k,v]) => g[k] === v);
}

async function read(bytes, expected) {
  const hash = new Uint8Array(await globalThis.crypto.subtle.digest("SHA-256",bytes));
  const hex = Array.from(hash,b => b.toString(16).padStart(2,"0")).join("");
  requireThat(hex === expected,"unbound bytes");
  return JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
}

function source(f, cik, cutoff, id) {
  requireThat(f?.cik === cik && f.filed <= cutoff && f.end_date <= f.filed &&
    f.accession && f.source_url,"source chronology");
  const {accession,filed,form,taxonomy,tag,start_date,end_date,unit,source_url} = f;
  return {id,accession,filed,form,taxonomy,tag,start_date,end_date,unit,source_url};
}

function resolve(view, decision, facts, cutoff) {
  const {key,path,status,reason,source_ids:ids,corroboration} = decision;
  const [cik,,end,metric] = key;
  const history = path[0] === "statement_history";
  requireThat(history || ["summary","normalized"].includes(path[0]),"statement layer");
  const item = path.reduce((node,k) => {
    requireThat(node && Object.hasOwn(node,k),"missing path");
    return node[k];
  },view);
  const h = view.statement_history;
  const name = history ? path.at(-2) : path[0] === "summary" ? path.at(-1) :
    view.normalized.statements[path[2]][path[3]].metric;
  requireThat(name === metric && end === (history ? h.periods[path.at(-1)] :
    view.summary.period_end) && decision.fallback === false,"statement key");
  if (status !== "statement_only") {
    requireThat(item === null && reason && !ids.length && !corroboration,"denied value");
    return {key,path,status,reason,value:null,sources:[],exportable:false};
  }
  const [value,unit,start,method] = history ? item :
    [item.value,item.unit,item.start_date,item.method ?? item.formula ?? "reported"];
  requireThat(Number.isFinite(value) && unit && !reason && ids.length,"invalid statement");
  const refs = history ? item[4].map(i => h.sources[i]) : (item.inputs ?? [item]);
  requireThat(refs.length === ids.length,"source cardinality");
  const sources = ids.map((id,i) => {
    const f = facts[id];
    const evidence = source(f,cik,cutoff,id);
    const expected = history ? [f.accession,f.filed,f.form,f.taxonomy,f.tag,
      f.start_date,f.end_date,f.value,f.unit,f.taxonomy==="filed_table"?f.source_url:null] : f;
    requireThat(json(refs[i])===json(expected),"source reference");
    return evidence;
  });
  return {key,path,status,value,unit,start,method,sources,exportable:false,
    corroboration:corroboration ? source(facts[corroboration],cik,cutoff,corroboration) : null};
}

function metricIndex(data) {
  const index = new Map();
  const seen = new Set();
  for (const control of data["controls.json"]) {
    const {key,layer,slot,disposition,allow_native_fallback} = control;
    const id = json(key);
    const available = disposition === "metric_only";
    const row = data[layer+".json"][slot];
    const expected = available ? metricFields.map(k => row[k]) : row.key;
    requireThat(!index.has(id) && key.length===7 && expected.every(k => typeof k==="string") &&
      id===json(expected) && !allow_native_fallback && !seen.has(layer+":"+slot) &&
      (available ? layer==="metrics" && Number.isFinite(row.value) :
        layer==="exclusions" && row.value===null && row.reason),"metric partition");
    seen.add(layer+":"+slot);
    index.set(id,immutable({key,value:null,exportable:false,
      reason:available ? "separate_metric_grant_required" : row.reason}));
  }
  requireThat(index.size===608 && data["metrics.json"].length===298 &&
    data["exclusions.json"].length===310,"metric scope");
  return index;
}

// Never use candidate objects or reserialized floating-point values as the digest input.
export async function bindStatements(entries, trust) {
  requireThat(trust?.receipt===RECEIPT && generation(trust.generation) &&
    trust.projection===PROJECTION,"untrusted generation");
  const bytes = new Map();
  let size = 0;
  for (const [name,body] of entries) {
    requireThat(typeof name==="string" && !bytes.has(name) && body instanceof Uint8Array &&
      (size+=body.byteLength)<=4290789,"invalid inventory");
    bytes.set(name,new Uint8Array(body));
  }
  requireThat(bytes.size===15 && bytes.has("receipt.json"),"missing receipt or member");
  const meta = await read(bytes.get("receipt.json"),RECEIPT);
  requireThat(meta.version==="cs227-vetoview-95.1" && meta.approved===false &&
    meta.admitted===0 && generation(meta.generation) && meta.projection===PROJECTION,"receipt");
  const data = Object.create(null);
  for (const [name,pin] of Object.entries(meta.files)) {
    requireThat(bytes.has(name),"missing bound member");
    data[name]=await read(bytes.get(name),pin);
  }
  const panels = new Map(), paths = new Map();
  for (const row of meta.views) {
    const {cik,frequency,end,history_end,available} = row;
    const doc = data[cik+".json"];
    const v = doc.views[frequency];
    const id = json([cik,frequency]);
    requireThat(!panels.has(id) && doc.cik===cik && doc.version===meta.version &&
      exactKeys(v,["summary","normalized","multiples","statement_history"]) &&
      v.normalized.cik===cik && v.summary.cik===cik && v.summary.frequency===frequency &&
      v.normalized.period_type===frequency && v.summary.period_end===end &&
      v.normalized.period_end===end && v.normalized.coverage.available===available &&
      v.statement_history.periods[0]===history_end &&
      [v.summary,v.multiples].every(x => Object.values(x.multiples).every(y => y===null)),
      "whole view");
    panels.set(id,{cik,frequency,end,history_end,available,periods:v.statement_history.periods,
      cells:[],filed:null,metrics:null,valuation:null,forward:null,exportable:false});
  }
  for (const d of data["paths.json"]) {
    const [c,f] = d.key;
    const id = json([d.key,d.path]);
    requireThat(!paths.has(id),"duplicate statement");
    const cell = resolve(data[c+".json"].views[f],d,data["sources.json"],meta.cutoff);
    panels.get(json([c,f])).cells.push(cell);
    paths.set(id,cell);
  }
  requireThat(paths.size===4004 && panels.size===8,"incomplete statements");
  for (const v of panels.values()) immutable(v);
  const metrics = metricIndex(data);
  const denied = immutable({value:null,reason:"no_layer_grant",exportable:false});
  function tokens(a,n,indices=false) {
    requireThat(Array.isArray(a) && a.length===n && n<=10,"invalid lookup");
    return Array.from(a,x => {
      requireThat(typeof x==="string" || (indices && Number.isSafeInteger(x) && x>=0),"key type");
      return x;
    });
  }
  function lookup(map,k) {
    requireThat(map.has(k),"unknown key");
    return map.get(k);
  }
  return immutable({
    schema:"cs227-statement-review-96.1",approved:false,cutoff:meta.cutoff,
    asOf:meta.projection_as_of,receipt:RECEIPT,projection:PROJECTION,generation:meta.generation,
    panel:(c,f) => lookup(panels,json(tokens([c,f],2))),
    statement:(key,path) => lookup(paths,json([tokens(key,4),tokens(path,path?.length,true)])),
    metric:key => lookup(metrics,json(tokens(key,7))),
    unavailable:() => denied
  });
}
