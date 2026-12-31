// Firm-only #75 offline review turnover. Scope101 compares unfiltered market totals.
// This adapter instead checks #593 review and the restricted Scope96/99 ranges.
// Node 20+ scripts/firm_review_turnover_scope102.mjs OLD NEW DIR OUT [NEGATIVE VETO]
// Use private paths. No database is created, changed or opened here.
import {build as sourceBatch} from "./firm_generation_delta_scope101.mjs";
import {createHash} from "node:crypto";
import {gunzipSync} from "node:zlib";
import {readFileSync, writeFileSync} from "node:fs";
import {pathToFileURL} from "node:url";

function check(value, reason) {
  if (!value) throw new Error(reason);
}
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const line = data => JSON.stringify(data)+"\n";
function pinned(raw, pin, compressed=false) {
  check(sha(raw) === pin, "source digest");
  return JSON.parse(compressed ? gunzipSync(raw) : raw);
}

const seq = "0001509550-26-000013";
const seqPin = "29edb6e5e8c528fa816ba0ae9f2338b852d7f4951f897290ff3b508421dbb33c";
const negativePin = "50706942273142efa68603a0babeebdc31c4a75996b4abb01383223c9b3f1621";
const vetoPin = "10f81b281e417b58983dd21d370875433eff6a2a20d968872be385460724348d";
const reviewPin = "960d5724d9bf79aff631fd828613221109f0b73ba1c17af46a9d1e69a2619545";
const before = "11b5a13a194c4b1af143fb15efda45ee17e2273b179aa1edfe429493b44bc327";
const proposed = "19bb0cb26ef672ad66d74a7ec6d1db6de9e91e3d33384f1fb8c12bf572fe1167";
const rowKey = r => r[6]+"/"+r[7];
const digest = r => sha(line(r));
const same = (a,b) => line(a)===line(b);
const ordered = rows => rows.map(line).sort();
const unique = xs => [...new Set(xs)].sort();

function attribution(dir) {
  const d = pinned(readFileSync(dir+"/"+seq+".json.gz"),seqPin,true);
  check(d.accession===seq && d.manager_cik==="0001509550" && d.form==="13F-HR" &&
    !d.amendment_type && d.value_unit==="USD" && d.filing_date==="2026-12-28" &&
    d.report_date==="2026-09-30" && d.holdings.length===97 &&
    d.holdings.reduce((s,h)=>s+h.value_usd,0)===243115155,"Sequent");
  return d.holdings.map((h,i)=>{
    check(h.share_type==="SH" && !h.put_call && h.class && /^[1-9][0-9]*$/.test(h.shares) &&
      Number.isSafeInteger(h.value_usd) && h.value_usd>0,"instrument");
    const row = ["cusip:"+h.cusip,h.issuer,"cik:"+d.manager_cik,d.manager_name,
      h.shares+".000000000000",h.value_usd+".000000000000",seq,i+1,d.filing_date,d.source,d.report_date];
    return {row,reported_class:h.class,row_sha256:digest(row),revision:"original",
      status:"deny_attribution",effective_date:null,trade_date:null,position_update:null};
  });
}

// Historical artifact expectations are observations to test, never permission to serve.
export function turnover(oldPath,newPath,dir) {
  const src = sourceBatch(oldPath,newPath,dir);
  check(digest(src)==="de1e7a009bd39ab2b55cdd9e23548387788d86929d91a17b110b2ab884c3de75","source batch");
  const deny = attribution(dir), oldRows = deny.map(x=>x.row);
  const current = src.rows.map((row,i)=>({row,...src.lineage[i],status:"restricted_review_only"}));
  const all = oldRows.concat(src.rows);
  const securities = unique(all.map(r=>r[0]));
  const reporters = unique(all.map(r=>r[2]));
  const filings = unique(all.map(r=>r[6]));
  check(securities.length===175 && reporters.length===3 && filings.length===3 &&
    unique(all.map(rowKey)).length===195,"identity denominator");
  const links = securities.map(id=>{
    const keys = rows=>rows.filter(r=>r[0]===id).map(rowKey);
    const lost = keys(oldRows), gained = keys(src.rows);
    return {id,lost,gained,masked:lost.length>0 && lost.length===gained.length};
  });
  const oldCount = src.old.counts.position_rows-8168;
  const target = src.current.counts.position_rows-9606;
  check(oldCount===3427752 && target===3426412 &&
    oldCount-deny.length-1341+current.length===target,"review conservation");
  return {version:102,domain:"firm",production_approved:false,admitted:0,physical_observed:false,
    oldMarket:src.old,currentMarket:src.current,oldReview:reviewPin,oldCount,target,
    columns:src.columns,reporters,filings,links,deny,current,
    dependency:{negativePin,vetoPin,seqPin,clockPin:src.clockPin,sourceLedger:src.ledger,
      attributionEvidence:"https://github.com/cstrohwork/aibank/issues/75#issuecomment-8208665576",
      raw_sha256:"7b9681f98ad6fa0267a0531f00ea34b418687adea4712cf1c8c45d1ee7c31baf",
      raw_replayed:false,clock_joined:false},
    excluded:{previous:8168,additional_attribution:97,additional_additive:1341,current:9606}};
}

// Veto uses Python ASCII escapes, Scope99 hashes actual UTF-8. Compare shared keys/reasons
// and verify each encoding separately on old physical rows.
function holds(p,negative,veto) {
  const rows = pinned(negative,negativePin);
  check(sha(veto)===vetoPin,"veto pin");
  const add = new Map();
  for (const s of veto.toString().trimEnd().split("\n")) {
    const [a,n,reason,h] = JSON.parse(s);
    add.set(a+"/"+n,{reason,h});
  }
  const denied = new Map(p.deny.map(x=>[rowKey(x.row),x]));
  const out = new Map();
  for (const [a,n,security,reporter,reason,h] of rows) {
    const k = a+"/"+n, extra = add.get(k), item = denied.get(k);
    check(!out.has(k) && !(extra && item),"overlap");
    if (extra) check(extra.reason===reason,"additive reason");
    if (item) check(item.row_sha256===h && security===item.row[0] && reporter===item.row[2],"held tuple");
    out.set(k,{a,n,security,reporter,reason,h,ascii:extra?.h,expectedOld:!!(extra||item)});
  }
  check(out.size===9606 && add.size===1341 && [...add.keys(),...denied.keys()].every(k=>out.has(k)) &&
    p.current.every(x=>!out.has(rowKey(x.row))),"negative join");
  return out;
}

// Query callback contract: synchronous read-only (sql, positionalValues) => arrays.
// Callers must obtain hashes by reading the same immutable files used for queries.
function verifyPart(p,read,expected,generation,count) {
  const q = (sql,...args)=>read(sql,args);
  const cols = p.columns.join(",");
  const header = "SELECT domain,tag,period,source_sha256"+(generation.length===5?",review_id":"")+" FROM generation";
  check(same(q(header),[generation]) && same(q("SELECT count(*) FROM positions"),[[count]]),"review generation");
  const get = (axis,where,...args)=>q("SELECT "+cols+" FROM positions INDEXED BY "+axis+" WHERE "+where,...args);
  const byAcc = p.filings.flatMap(a=>get("source_key","accession=?",a));
  const byRep = p.reporters.flatMap(r=>get("by_reporter","reporter_id=?",r));
  check(same(ordered(byAcc),ordered(byRep)),"reporter mismatch");
  const bySecurity = p.links.flatMap(x=>get("by_security","security_id=? AND reporter_id IN (?,?,?)",x.id,...p.reporters));
  check(same(ordered(byAcc),ordered(bySecurity)),"security mismatch");
  if (expected) check(same(ordered(byAcc),ordered(expected)),"review rows");
  return byAcc;
}

export function verifyPlacement(p,parts) {
  check(parts.length===3,"ranges");
  for (const [i,a] of [null,"0001398344-26-022269","0002170497-26-000004"].entries()) {
    const expected = p.current.filter(x=>x.row[6]===a).map(x=>x.row);
    check(same(ordered(parts[i]),ordered(expected)),"review projection");
  }
}

function checkExclusions(p,read,index,old) {
  const sql = "SELECT "+p.columns.join(",")+" FROM positions INDEXED BY source_key WHERE accession=? AND source_row=?";
  let found = 0;
  for (const x of index.values()) {
    const rows = read(sql,[x.a,x.n]);
    check(rows.length===Number(old && x.expectedOld),"veto membership");
    if (!rows.length) continue;
    const r = rows[0];
    check(r[0]===x.security && r[2]===x.reporter && r[6]===x.a && r[7]===x.n && digest(r)===x.h,"held row drift");
    if (x.ascii) check(sha(line(r).replace(/[^\x20-\x7e\n]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0")))===x.ascii,"veto value");
    found++;
  }
  return found;
}

// Compare retained old #593 review independently from the three current range phases.
// Restoring the clock proposal must never reinstate Sequent or remove the 98.
export function verify(inputs,negative,veto,legacy,phases) {
  const p = turnover(...inputs), index = holds(p,negative,veto);
  check(legacy.sha256===reviewPin && phases.length===3,"review artifacts");
  verifyPart(p,legacy.read,p.deny.map(x=>x.row),[...p.oldMarket.tuple,"firm-review-"+p.oldMarket.tuple[1]],p.oldCount);
  check(checkExclusions(p,legacy.read,index,true)===1438,"old negative population");
  const observations = [];
  for (const [i,phase] of phases.entries()) {
    const m = pinned(phase.manifest,i===1 ? proposed : before);
    check(m.domain==="firm" && m.period==="2026-09-30" && m.source_sha256===p.currentMarket.tuple[3] &&
      m.ranges.length===3 && phase.parts.length===3,"phase manifest");
    const parts = phase.parts.map(({sha256,read},j)=>{
      check(sha256===m.ranges[j].sha256,"range hash");
      const result = verifyPart(p,read,null,["firm",m.physical_tag,m.period,m.source_sha256],
        [1140519,1142838,1143055][j]);
      check(checkExclusions(p,read,index,false)===0,"held leak");
      return result;
    });
    verifyPlacement(p,parts);
    observations.push(digest(parts.map(ordered)));
  }
  check(unique(observations).length===1,"range drift");
  return {legacy:97,phases:[98,98,98],absent_per_phase:index.size,approved:false};
}

export function probe(inputs,read) {
  const p = turnover(...inputs);
  return verifyPart(p,read,p.deny.map(x=>x.row),[...p.oldMarket.tuple,"firm-review-"+p.oldMarket.tuple[1]],p.oldCount);
}

if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  const [a,b,dir,out,n,v,...rest] = process.argv.slice(2);
  check(out && !!n===!!v && !rest.length,"OLD NEW DIR OUT [NEGATIVE VETO]");
  const p = turnover(a,b,dir);
  if (n) check(holds(p,readFileSync(n),readFileSync(v)).size===9606,"holds");
  const bytes = line(p);
  writeFileSync(out,bytes,{mode:0o600,flag:"wx"});
  console.log(sha(bytes));
}
