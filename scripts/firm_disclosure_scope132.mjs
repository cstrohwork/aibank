// Offline #763 comparison inputs only. No SQLite, stage or approval operation.
import {prepare as previous,inspect,sorted} from "./firm_signatures_scope131.mjs";
const check=(ok,why)=>{if(!ok)throw Error(why);};
const parentPin="1a3c9f5ceddb43824606ced9218b7426c98e7c18ed494fc5c7ca1d6065747d5a";
const main="88563eaea3e3989b64448fa1fc94ab9dbcfaca0c",reconciler="015a2015b8108106df57a9a4c8da5f7ca97f6145";
const ascii=x=>JSON.stringify(x).replace(/[\x7f-\uffff]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"));
const hash=x=>typeof x==="string" && /^[a-f0-9]{64}$/.test(x);
const axes=["source","by_security","by_reporter","export"];
const utc=["2026-12-28T18:41:42Z","2026-12-28T14:43:33Z"];

export function prepare(io){
  const p=previous(io);
  check(io.sha(JSON.stringify(p)+"\n")===parentPin,"scope131");
  const groups=p.ledger.slice(4,6).map((r,i)=>{
    const cited=new Date(r.cited).toISOString().replace(".000Z","Z");
    check(r.revision==="original" && !r.reasons.length && cited===utc[i] &&
      r.witness===8293034020 && r.day==="2026-12-28" && r.day<=p.as_of &&
      !r.first_public && !r.latest_position_update && !r.effective_date && !r.trade_date,"witness");
    const rows=r.rows.map((t,j)=>{
      check(t.length===11 && t[6]===r.accession && t[7]===j+1 && t[8]===r.day &&
        t[9]===r.source && t[10]===p.period && t[2]===r.reporter,"tuple");
      // Source witness only. Unknown historical fields and native currency stay null.
      return {source_row:j+1,position_sha256:io.sha(ascii(t)),share_class:r.classes[j],
        expected_if_clock_verified:[...t,null,null,null,cited]};
    });
    return {accession:r.accession,normalized_archive_sha256:r.packed,raw_filing_sha256:null,
      witness:r.witness,acceptance_cited_et:r.cited,signature:r.signature,rows};
  });
  const denied=p.ledger.filter(r=>p.blocked.includes(r.accession)).map(r=>({
    accession:r.accession,source_rows:r.screened,reasons:r.reasons,packed:r.packed}));
  return {version:132,main,reconciler,parentPin,tag:p.tag,as_of:p.as_of,period:p.period,
    domain:"firm",groups,denied,approved:false,admitted:0,physical_checked:false};
}

// One complete accession or both. Views must be restricted to this control
// population plus all five denied accessions, with every page concatenated.
function select(p,ids){
  check(Array.isArray(ids) && ids.length>0 && new Set(ids).size===ids.length,"selection");
  const groups=p.groups.filter(g=>ids.includes(g.accession));
  check(groups.length===ids.length,"selection");
  return groups;
}
export function expected(p,ids,axis){
  check(axes.includes(axis),"axis");
  return sorted(select(p,ids).flatMap(g=>g.rows.map(r=>r.expected_if_clock_verified)),axis);
}
export function compare(p,ids,views){
  const denied=new Set(p.denied.map(g=>g.accession));
  for(const k of axes){
    const actual=views[k],want=expected(p,ids,k);
    check(Array.isArray(actual),"route");
    for(const t of actual)check(!denied.has(t[6]),"whole accession");
    check(actual.length===want.length,"count");
    for(const [j,t] of actual.entries()){
      check(Array.isArray(t) && t.length===15 && ascii(t.slice(0,11))===ascii(want[j].slice(0,11)),"physical");
      check(ascii(t.slice(11))===ascii(want[j].slice(11)),"disclosure");
    }
  }
}

// The audit and candidate checksums must come from independent protected
// evidence. Prior signature-only receipts cannot stand in for context checks.
export function context(p,ids,census){
  const failures=census.position_context_mismatches;
  check(failures && typeof failures==="object" && !Array.isArray(failures),"context missing");
  for(const g of select(p,ids)){
    check(!Object.hasOwn(failures,g.accession),"context hold");
    const lines=census.effective_position_signatures.filter(x=>x[0]===g.accession);
    check(lines.length===1 && ascii(lines[0])===ascii([g.accession,g.signature,g.signature]) &&
      !census.position_gap_accessions.includes(g.accession),"ordinal hold");
  }
}

// Validate an independently supplied, acceptance-only #763 ledger. Never
// synthesize a raw pin from a normalized file, a citation or a review body.
export function checkLedger(p,ids,ledger,bindings){
  const {parent,review_id,evidence,raw}=bindings;
  check(hash(parent) && hash(evidence) && /^firm-review-[0-9a-f]{64}$/.test(review_id) &&
    ledger.schema_version===1 && ledger.domain==="firm" && ledger.as_of===p.as_of &&
    ledger.source_sha256===parent && ledger.source_review_id===review_id &&
    ledger.review_evidence_sha256===evidence,"parent");
  const keys=new Map();
  for(const g of select(p,ids)){
    check(hash(raw[g.accession]) && raw[g.accession]!==g.normalized_archive_sha256,"raw");
    for(const x of g.rows)keys.set(g.accession+"/"+x.source_row,[g,x]);
  }
  for(const r of ledger.rows){
    const key=r.accession+"/"+r.source_row;
    check(Number.isSafeInteger(r.source_row) && keys.has(key),"key");
    const [g,x]=keys.get(key);
    check(r.position_sha256===x.position_sha256 && r.normalized_archive_sha256===g.normalized_archive_sha256 &&
      r.raw_filing_sha256===raw[g.accession],"position");
    check(r.sec_accepted_at===x.expected_if_clock_verified[14] && r.native_currency==null &&
      r.first_public_filed_on==null && r.latest_public_update_on==null,"clock");
    keys.delete(key);
  }
  check(keys.size===0,"partial");
}

export function verifyPrivate(io,p,bundle){
  const {ids,pins,audit,ledger,views}=bundle;
  check(io.sha(JSON.stringify(p)+"\n")===receipt && hash(pins.ledger) &&
    io.sha(ledger)===pins.ledger && hash(pins.views) && io.sha(views)===pins.views,"receipt");
  const prior=previous(io);
  const review=inspect(io,prior,audit,pins.audit,pins.candidate);
  const doc=JSON.parse(io.text(audit));
  check(doc.review_sha256===pins.parent && doc.review_id===pins.review_id &&
    review.results.filter(r=>ids.includes(r.accession)).every(r=>!r.reasons.length),"audit");
  context(p,ids,doc.archive_census);
  checkLedger(p,ids,JSON.parse(io.text(ledger)),pins);
  compare(p,ids,JSON.parse(io.text(views)));
  return {ids,pins,rows:expected(p,ids,"source").length,approved:false,admitted:0};
}
const receipt="b068c774703a3d894c0f3195e3b2e447af929231fe750428a3f5c21042180ac7";
