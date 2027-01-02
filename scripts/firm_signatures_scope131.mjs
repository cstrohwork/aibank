// Scope131. Read-only firm reference vectors for #757. No candidate or role approval.
import {prepare as source,verify as controls,sorted} from "./firm_chain_scope130.mjs";
export {sorted};
const main="a593f5376dcce9639764a5c91201b6d0f9644e7b",head="e3d9b110dbff5f363db2de3ede7550f40feda9e8";
const sourcePin="2acee52f0a2d42263f6007fd8decaaaed9fe31aba071edf83e37996daafff5a3";
const rolePin="54a1063f7ff199fbf190708880b89f7e177966e3baf23dc727a81701035d35ff";
const line=x=>JSON.stringify(x)+"\n";
const check=(x,m)=>{if(!x)throw Error(m);};
const digest=x=>typeof x==="string" && /^[a-f0-9]{64}$/.test(x);
function valid(s) {
  if (!/^[0-9A-Z*@#]{8}[0-9]$/.test(s) || s==="000000000") return false;
  let sum=0;
  for (let i=0;i<8;i++) {
    const n="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#".indexOf(s[i])*(1+i%2);
    sum+=Math.floor(n/10)+n%10;
  }
  return (sum+Number(s[8]))%10===0;
}

// Fixed-point unsigned SQL strings from the bounded firm export. Never coerce to Number.
function decimal(x){
  check(typeof x==="string" && /^(0|[1-9]\d*)(\.\d+)?$/.test(x),"amount");
  return x.includes(".")?x.replace(/0+$/,"").replace(/\.$/,""):x;
}
function ascii(s){
  return s.replace(/[\x7f-\uffff]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"));
}
export function signature(io,accession,rows){
  let prior=0,encoded="";
  for(const row of rows){
    const [security,issuer,,,quantity,value,acc,ordinal]=row;
    check(row.length===11 && acc===accession && Number.isSafeInteger(ordinal) && ordinal>prior,"ordinal");
    check(typeof security==="string" && security.startsWith("cusip:") && valid(security.slice(6)) &&
      typeof issuer==="string" && !!issuer.trim() && decimal(quantity)!=="0","screen");
    encoded+=ascii(line([ordinal,security,issuer,decimal(quantity),decimal(value)]));
    prior=ordinal;
  }
  return [rows.length,io.sha(encoded)];
}

export function prepare(io){
  const p=source(io);
  check(io.sha(line(p))===sourcePin,"parent");
  const as_of=JSON.parse(io.text(io.read("CapitalSignal/data/ownership_market/manifest.json"))).as_of;
  check(as_of==="2027-01-01","cutoff");
  const roles=io.read("scripts/us_snapshot_roles.json");
  check(io.sha(roles)===rolePin,"role inventory");
  const roleIds=new Set(JSON.parse(io.text(roles)).filings.map(x=>x.accession));
  const ledger=p.reports.map((r,i)=>{
    const raw=io.read("CapitalSignal/data/history/normalized/13f/"+r.accession+".json.gz");
    check(io.sha(raw)===r.packed && r.day<=as_of,"archive");
    const sourceRows=JSON.parse(io.unpack(raw)).holdings,bySecurity=new Map();
    const context=sourceRows.map((h,j)=>{
      const row=r.rows[j];
      check(h.share_type==="SH" && h.put_call==="" && h.class===r.classes[j] &&
        h.issuer===row[1] && row[7]===j+1 && h.cusip.trim().toUpperCase()===row[0].slice(6) &&
        String(h.value_usd)===decimal(row[5]) && h.shares===decimal(row[4]),"projection");
      // This normalized family has no line-level discretion or manager assignment.
      check(!("investment_discretion" in h || "other_manager" in h),"role schema");
      if(!bySecurity.has(row[0]))bySecurity.set(row[0],[]);
      bySecurity.get(row[0]).push(j+1);
      return [j+1,h.class,h.share_type,h.put_call,null,null];
    });
    const repeated=[...bySecurity].filter(([,ids])=>ids.length>1);
    const class_review=context.filter(t=>/\b(?:call|put|opt|option|wts?|warrants?|rights?|note|convertible)\b/i.test(t[1]))
      .map(t=>t[0]);
    const reasons=[];
    if(roleIds.has(r.accession))reasons.push("manager_role");
    if(i===2)reasons.push("superseded");
    if(i<4)reasons.push("amendment_review");
    if(i===6)reasons.push("value_unit_review");
    if(repeated.length)reasons.push("repeated_security");
    if(class_review.length)reasons.push("instrument_text_review");
    check(reasons.length>0===p.blocked.includes(r.accession),"policy drift");
    return {...r,signature:signature(io,r.accession,r.rows),context,context_sha256:io.sha(line([r.accession,context])),
      repeated,class_review,reasons,role_verified:false,raw_verified:false,physical_verified:false};
  });
  return {version:131,main,head,sourcePin,rolePin,as_of,domain:p.domain,period:p.period,tag:p.tag,
    manifest:p.manifest,parquet:p.source_sha256,published_rows:p.counts.position_rows,
    context_columns:["ordinal","class","share_type","put_call","discretion","other_manager"],
    ledger,hashes:p.hashes,blocked:p.blocked,approved:false,admitted:0};
}

// Hypothetical pre-exclusion source checks only. Absent or short records never
// become implicit negative evidence. A failed addition cannot remove its base.
export function compare(io,p,rows){
  const groups=new Map(p.ledger.map(r=>[r.accession,[]]));
  for(const t of rows){
    check(groups.has(t[6]),"scope");
    groups.get(t[6]).push(t);
  }
  const checks=p.ledger.map(r=>{
    const list=groups.get(r.accession),actual=signature(io,r.accession,list);
    const reasons=[];
    if(line(actual)!==line(r.signature))reasons.push("source_position_mismatch");
    if(io.sha(list.map(line).join(""))!==io.sha(r.rows.map(line).join("")))reasons.push("tuple_mismatch");
    if(r.reasons.includes("superseded"))reasons.push("superseded");
    return {accession:r.accession,expected:r.signature,actual,reasons};
  });
  if(checks[0].reasons.length)checks[1].reasons.push("incomplete_additive_baseline");
  return checks;
}

export function deny(io,p,views){
  // Non-empty 98-row positive membership and order on each entire scoped route.
  controls(io,p,views);
}

// Consume a separately pinned #757 audit. Inspect effective signatures only.
// Caller must supply independently verified candidate and audit digests.
// The audit alone cannot establish hosted reads, denials or approval.
export function inspect(io,p,bytes,pin,candidate){
  check(digest(pin) && io.sha(bytes)===pin && digest(candidate),"pins");
  const a=JSON.parse(io.text(bytes)),c=a.archive_census,b=a.review_inputs;
  check(a.domain==="firm" && a.tag===p.tag && a.period===p.period && a.production_approved===false &&
    a.published_rows===p.published_rows && c.as_of===p.as_of && b.schema_version===1 &&
    line(b.generation)===line(["firm",p.tag,p.period,p.parquet]) &&
    b.candidate_sha256===candidate && b.role_sha256===rolePin,"binding");
  const seen=new Map(),gaps=[];
  for(const row of c.effective_position_signatures){
    const [acc,expected,actual]=row;
    check(row.length===3 && /^\d{10}-\d{2}-\d{6}$/.test(acc) && !seen.has(acc),"census");
    for(const pair of [expected,actual]){
      if(pair===null && expected!==null)continue;
      check(Array.isArray(pair) && pair.length===2 && Number.isSafeInteger(pair[0]) && pair[0]>=0 &&
        digest(pair[1]),"signature");
    }
    seen.set(acc,row);
    if(line(expected)!==line(actual))gaps.push(acc);
  }
  check(line(gaps)===line(c.position_gap_accessions),"gap census");
  const results=p.ledger.map(r=>{
    const row=seen.get(r.accession),reasons=[...r.reasons];
    if(!row)reasons.push("no_effective_comparison");
    else{
      if(reasons.includes("superseded"))reasons.push("revision_conflict");
      if(line(row[1])!==line(r.signature))reasons.push("normalized_drift");
      if(line(row[2])!==line(r.signature))reasons.push("candidate_mismatch");
    }
    return {accession:r.accession,comparison:row??null,reasons};
  });
  if(results[0].reasons.some(x=>x!=="amendment_review"))results[1].reasons.push("baseline_review");
  return {pin,candidate,results,approved:false,admitted:0};
}
