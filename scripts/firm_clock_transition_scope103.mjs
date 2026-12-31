// Private firm-only transition. Node 20+ scripts/firm_clock_transition_scope103.mjs ROOT OUT
// ROOT: old/new market manifests, dir/ normalized 13F gzip inputs as Scope101,
// clocks = retained firm-position-disclosure-98.jsonl, 60/95/97/99/102 unpacked packets.
// Membership differences between reviews are not purchases, sales or SEC amendments.
import {createHash} from "node:crypto";
import {readFileSync, writeFileSync} from "node:fs";
import {gunzipSync} from "node:zlib";
import {pathToFileURL} from "node:url";
import {build} from "./firm_generation_delta_scope101.mjs";
import {turnover} from "./firm_review_turnover_scope102.mjs";

const files = {
  "60/batch/proposed.jsonl":"efcf7d70639c814239fcf23ad620e70c5af5ed37eb42e456a827f32fc1c2f70c",
  "60/batch/attribution_holds.jsonl":"728aed420a018db1aa468329aafc3b0d5e6f332e184960a81d18a752834ea3d2",
  "95/out/projection.jsonl":"07d6d19650d88fe9fbb9f58980710629151c939b9375e3ba60cfaa4eb8713f98",
  "95/out/sources.json":"a8e8b42fec537b57811c2a8c232ff19517f58b41dfafc0d66dc0ae9daf351b8a",
  "97/out/originals.json.gz":"f77e475b034287eabdffda9c42970adc2fd605005679b638026f8fe59f940b98",
  "99/out/negative.json":"50706942273142efa68603a0babeebdc31c4a75996b4abb01383223c9b3f1621",
  "99/out/accessions.json":"f91eca9c6dda1370e275335c6d16e0039adadbe5e5e450aa007871fb28f2c18c",
  "102/review-turnover-receipt.json":"6f2bb8309329952f3b8c9e7db62164f40ad068bf5715e52817ab15e9297a936d"
};
const sha = b=>createHash("sha256").update(b).digest("hex");
const line = v=>JSON.stringify(v)+"\n";
const key = r=>r[6]+"/"+r[7];
function check(v,msg) { if (!v) throw new Error(msg); }
function read(root,name) {
  const raw=readFileSync(root+"/"+name);
  check(sha(raw)===files[name],"source "+name);
  if (name.endsWith(".jsonl")) return raw.toString().trimEnd().split("\n").map(JSON.parse);
  return JSON.parse(name.endsWith(".gz")?gunzipSync(raw):raw);
}

export function prepare(root) {
  const args=["old","new","dir"].map(f=>root+"/"+f);
  const market=build(...args,root+"/clocks");
  const tx=turnover(...args);
  const physical=read(root,"102/review-turnover-receipt.json");
  check(physical.old_review===tx.oldCount && physical.scratch_filtered_projection===tx.target &&
        physical.rollback_sha256===tx.oldReview && physical.rollback_byte_equal,"physical witness");
  const held=read(root,"99/out/negative.json");
  const excluded=new Map(held.map(r=>[r[0]+"/"+r[1],r]));
  const meta=read(root,"99/out/accessions.json");
  const originals=read(root,"97/out/originals.json.gz");
  const sources=read(root,"95/out/sources.json");
  const review=[], veto=[], used=new Set(), reports={};
  const counts={};
  function attach(row,title,reason,report) {
    const [security,,manager,,,,a,,day,url,end,revision,first,update,accepted,raw]=row;
    const id=key(row), hash=sha(line(row.slice(0,11)));
    check(!used.has(id) && end==="2026-09-30" && row.length===16 && title &&
      manager===report.reporter && day===report.day && url===report.source &&
      update===null && report.form===(revision==="original"?"13F-HR":"13F-HR/A"),"source identity");
    used.add(id);
    if (accepted!==null) {
      check(revision==="original" && accepted.slice(0,10)===day && first===day &&
        raw===report.raw_sha256 && Number.isFinite(Date.parse(accepted)),"clock binding");
    } else check(first===null && raw===null && reason,"unverified clock");
    if (reason) {
      const h=excluded.get(id);
      check(h && h[2]===security && h[3]===manager && h[4]===reason && h[5]===hash,"veto identity");
      excluded.delete(id);
      counts[reason]=(counts[reason]||0)+1;
    } else check(!excluded.has(id) && accepted,"unbound current");
    reports[a]={reporter:manager,form:report.form,day,source:url,raw_sha256:report.raw_sha256,
      tar_sha256:report.tar??report.asset_sha256,member:report.member,blob:report.blob};
    (reason?veto:review).push({id,row,share_class:title,reason,market_sha256:hash,
      clock_status:accepted?"retained_original":"held_chain",effective_date:null,trade_date:null});
  }
  for (const [i,r] of market.rows.entries()) {
    const c=market.lineage[i];
    attach([...r,"original",c.first_public_filed_on,c.latest_public_update_on,c.sec_accepted_at,c.raw_sha256],
           c.reported_class,null,originals[r[6]]);
  }
  for (const a of market.rows.map(r=>r[6]).filter((x,i,xs)=>xs.indexOf(x)===i)) {
    const rows=review.filter(x=>x.row[6]===a).map(x=>x.row);
    const r=originals[a];
    check(r.rows===rows.length && r.clocks===rows.length &&
      sha(rows.map(x=>line(x.slice(0,11))).join(""))===r.projection &&
      sha("firm/13F/scope59/v1\n"+rows.map(line).join(""))===r.leaf,"original seal");
  }
  const votes=read(root,"60/batch/attribution_holds.jsonl");
  for (const [i,r] of read(root,"60/batch/proposed.jsonl").entries()) {
    const item=tx.deny[i], v=votes[i];
    check(line(item.row)===line(r.slice(0,11)) && v.accession===r[6] && v.source_row===r[7] &&
      line(v.votes)==="[0,0,0]\n" && v.shares+".000000000000"===r[4],"voting exception");
    attach(r,item.reported_class,"attribution_review",meta[r[6]]);
  }
  for (const x of read(root,"95/out/projection.jsonl")) {
    if (!x.market_row || x.review_expected) continue;
    const s=sources[x.accession], m=meta[x.accession];
    check(s.raw_sha256===m.raw_sha256 && s.blob===m.blob && s.asset_sha256===m.tar &&
          s.archive_member===m.member && x.source_row===x.market_row[7] && x.accession===x.market_row[6],"chain");
    attach([...x.market_row,x.revision,null,null,null,null],x.share_class,x.disposition,m);
  }
  check(excluded.size===8168 && veto.length===1438 && review.length===98 &&
    Object.entries(physical.in_old_but_now_held).every(([reason,n])=>counts[reason]===n),"partition");
  const pilots={};
  for (const [name,cusip] of Object.entries({AAPL:"037833100",NVDA:"67066G104",KDP:"49271V100",SPGI:"78409V104"})) {
    const ids=rs=>rs.filter(x=>x.row[0]==="cusip:"+cusip).map(x=>x.id);
    const removed=ids(veto), added=ids(review), expected=physical.pilot_reciprocal[name];
    check(expected.removed===removed.length && expected.added===added.length &&
      expected.old-removed.length+added.length===expected.review,"pilot drift");
    pilots[name]={removed,added};
  }
  const rows=[...review,...veto];
  function index(i) {
    const out={};
    for (const x of rows) (out[x.row[i]]??=[]).push(x.id);
    return out;
  }
  return {version:103,domain:"firm",approved:false,admitted:0,physical_replayed:false,
    old:market.old,current:market.current,files,clock_pin:market.clockPin,normalized:market.ledger,
    columns:[...market.columns,"revision","first_public_filed_on","latest_public_update_on",
      "sec_accepted_at","raw_sha256"],reports,counts,review,veto,pilots,by_security:index(0),by_reporter:index(2)};
}

// Only scoped rows, exactly once per direction. A clock-only rollback keeps the current rows.
export function compare(packet,phases) {
  check(phases.length===3,"phases");
  const expected=packet.review.map(x=>line(x.row)).sort();
  for (const phase of phases) for (const axis of ["by_security","by_reporter"]) {
    check(line(phase[axis].map(line).sort())===line(expected),axis);
  }
  return expected.length;
}
// Authenticate the actual private 16-field baseline. Never substitute market rows.
export function scan(root,p) {
  const path=root+"/68/transport/";
  const bytes=readFileSync(path+"receipt.json");
  check(sha(bytes)==="fc7b70f48ad0342b1be63dec0684ebf1ca4fac889b98e704b929695d912ba2b5","receipt");
  const m=JSON.parse(bytes);
  check(m.source===p.current.tuple[3] && line(m.fields)===line(p.columns) &&
    m.domain==="firm" && m.period==="2026-09-30","transport schema");
  const pending=new Map(p.review.map(x=>[x.id,x.row]));
  const neg=new Set(read(root,"99/out/negative.json").map(r=>r[0]+"/"+r[1]));
  const parts=[], pilots={}, seen=new Set();
  let total=0;
  const names={"cusip:037833100":"AAPL","cusip:49271V100":"KDP","cusip:67066G104":"NVDA","cusip:78409V104":"SPGI"};
  for (const part of m.parts) {
    let clocks=0;
    for (const c of part.chunks) {
      const compressed=readFileSync(path+c.file);
      check(sha(compressed)===c.sha256_gz,"gzip");
      const plain=gunzipSync(compressed);
      check(sha(plain)===c.sha256_plain,"plain");
      let count=0;
      for (let start=0;start<plain.length;) {
        const end=plain.indexOf(10,start);
        check(end>=start,"line");
        const r=JSON.parse(plain.toString("utf8",start,end));
        start=end+1;
        count++;
        const id=key(r);
        check(r.length===16 && !neg.has(id),"excluded key");
        if (names[r[0]]) pilots[names[r[0]]]=(pilots[names[r[0]]]||0)+1;
        if (pending.has(id) || r.slice(12).some(x=>x!==null)) {
          check(!seen.has(id) && line(r)===line(pending.get(id)),"clock projection");
          pending.delete(id);
          seen.add(id);
          clocks++;
        }
      }
      check(count===c.rows,"chunk size");
      total+=count;
    }
    parts.push(clocks);
  }
  check(total===3426412 && !pending.size && parts.join()==="0,14,84","clock denominator");
  const witness=read(root,"102/review-turnover-receipt.json");
  for (const [name,counts] of Object.entries(witness.pilot_reciprocal))
    check(pilots[name]===counts.review,"review pilot");
  return {receipt:sha(bytes),total,parts,pilots,absent:neg.size};
}

if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  const [root,path,...extra]=process.argv.slice(2);
  check(path && !extra.length,"ROOT OUT");
  const packet=prepare(root);
  packet.baseline=scan(root,packet);
  const bytes=line(packet);
  writeFileSync(path,bytes,{mode:0o600,flag:"wx"});
  console.log(sha(bytes));
}
