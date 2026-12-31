// Private #75 diagnostic only. No DB creation, admission or claims about a host.
// node scripts/firm_phase_scope104.mjs transition.json DATA RECEIPTS NEW_OUTPUT
import {createHash} from "node:crypto";
import {readFileSync,writeFileSync} from "node:fs";
import {gunzipSync} from "node:zlib";
import {pathToFileURL} from "node:url";
import {isDeepStrictEqual as same} from "node:util";

const sum=b=>createHash("sha256").update(b).digest("hex");
const line=x=>JSON.stringify(x)+"\n";
const tx="8a5e0f38280c76cb46bce7d3ba78a577a4026c305f1e18dceeec6d67b1657f27";
const rawPin="a0cbf78b28a3d869d2974c49063becfa61a47a11468af7a4184cc197377cad89";
const sqlPin="c1e381e79c2595fc87998d649f482751a646f516983ddb1dec2ddd3c4da0714f";
const negativePin="50706942273142efa68603a0babeebdc31c4a75996b4abb01383223c9b3f1621";
const axes=["by_security","by_reporter"];
const stages=["before","clocked","restored"];
const key=r=>r[6]+"/"+r[7];
function check(v,k) { if(!v)throw Error(k); }
function read(path,pin) {
  const buf=readFileSync(path);
  check(sum(buf)===pin,path);
  return buf;
}
function routes(path,pin) {
  return new Map(read(path,pin).toString().trimEnd().split("\n").map(s=>{
    const [id,...args]=JSON.parse(s);
    return [id,args];
  }));
}

// The #75 diagnostic LEFT JOIN produces five nulls without a disclosure.
// This inverse is for inserting only the 98 disclosures into the SAME base.
// It must never stand in for restoring a different market generation.
function expected(p,i) {
  return p.review.map(x=>i===1?x.row:x.row.slice(0,11).concat(Array(5).fill(null)));
}
function ordered(rows) { return rows.map(line).sort(); }
const digest=x=>typeof x==="string" && /^[a-f0-9]{64}$/.test(x);

// Pins must come separately from a trusted physical observer. A digest alone
// cannot authenticate an operator or establish that a query actually ran.
// Only scoped equality is returned, never a release boolean or admission.
export function compare(packet,phases,pins) {
  check(sum(line(packet))===tx,"packet");
  check(Array.isArray(phases)&&phases.length===3&&new Set(phases).size===3,"phases");
  check(Array.isArray(pins)&&pins.length===3&&pins.every(digest)&&new Set(pins).size===3,"detached pins");
  const captures=new Set(),queries=new Set();
  let previous=null,initial;
  for(const [i,r] of phases.entries()) {
    const {capture,range_sha256:files,query_sha256:q}=r;
    check(digest(capture)&&!captures.has(capture),"capture");
    captures.add(capture);
    check(Array.isArray(files)&&files.length===3&&files.every(digest)&&new Set(files).size===3,"files");
    if(!i)initial=files;
    if(i===1)check(files[0]===initial[0]&&files[1]!==initial[1]&&files[2]!==initial[2],"affected ranges");
    if(i===2)check(same(files,initial),"inverse");
    const want=ordered(expected(packet,i));
    for(const axis of [...axes,"source_key"]) {
      check(digest(q?.[axis])&&!queries.has(q[axis]),"query reuse");
      queries.add(q[axis]);
      if(axis!=="source_key")check(Array.isArray(r[axis])&&same(ordered(r[axis]),want),axis);
    }
    check(same(r,{
      domain:"firm",generation:packet.current.tuple,phase:stages[i],mode:"disclosure_only",
      packet_sha256:tx,capture,previous,range_sha256:files,rollback_sha256:sum(line(initial)),
      range_rows:[1140519,1142838,1143055],disclosures:i===1?[0,14,84]:[0,0,0],
      negative_sha256:negativePin,checked_by_range:[9606,9606,9606],denied_present:0,
      query_sha256:{by_security:q.by_security,by_reporter:q.by_reporter,source_key:q.source_key},
      by_security:r.by_security,by_reporter:r.by_reporter
    }),"phase binding");
    previous=sum(line(r));
    check(previous===pins[i],"receipt pin");
  }
  return {scope:"clock-only equality",rows:98,approved:false,admitted:0};
}

export function prepare(file,root,receipts) {
  const p=JSON.parse(read(file,tx));
  const raw=JSON.parse(read(receipts+"/raw-anchor-receipt.json",rawPin));
  const sql=JSON.parse(read(receipts+"/native-clock-receipt.json",sqlPin));
  const dir=root+"/68/transport/";
  const m=JSON.parse(read(dir+"receipt.json",p.baseline.receipt));
  check(sql.source_receipt_sha256===tx&&sql.transport_receipt_sha256===p.baseline.receipt&&
    sql.parquet_sha256===m.source&&m.source===p.current.tuple[3]&&!sql.production_approved,"chain");
  const negative=JSON.parse(read(root+"/99/out/negative.json",negativePin));
  const deny=new Set(negative.map(r=>r[0]+"/"+r[1]));
  check(deny.size===9606&&p.veto.every(x=>deny.has(x.id)),"exclusion coverage");
  const reporters=routes(dir+"reporters.jsonl",m.routing["reporters.jsonl"]);
  const securities=routes(dir+"securities.jsonl",m.routing["securities.jsonl"]);
  const approved=new Map(p.review.map(x=>[x.id,x.row]));
  for(const [accession,a] of Object.entries(raw)) {
    const set=(a.held?p.veto:p.review).filter(x=>x.row[6]===accession);
    check(set.length===a.rows&&set.every(({row:r,id})=>deny.has(id)===a.held&&
      r[10]===a.portfolio_date&&r[8]===a.public_filing_date&&r[12]===r[8]&&
      r[13]===null&&r[14]===a.sec_accepted_at&&r[15]===a.sha256),"raw anchor");
  }
  const ranges=[],hits=[];
  for(const [i,part] of m.parts.entries()) {
    const physical=sql.ranges[i],counts=new Map(),hash=createHash("sha256");
    let n=0,group,groupHash,groupStart,groups=0;
    function endGroup() {
      if(!group)return;
      check(same(reporters.get(group),[i,groupStart,n-groupStart,groupHash.digest("hex")]),"reporter range");
      groups++;
    }
    for(const chunk of part.chunks) {
      const data=gunzipSync(read(dir+chunk.file,chunk.sha256_gz));
      check(n===chunk.offset&&sum(data)===chunk.sha256_plain,"offset");
      hash.update(data);
      for(let pos=0;pos<data.length;) {
        const end=data.indexOf(10,pos);
        check(end>=0,"unterminated");
        const r=JSON.parse(data.toString("utf8",pos,end)),id=key(r);
        check(r.length===16&&r[10]===m.period&&!deny.has(id),"negative membership");
        if(group!==r[2]) {
          endGroup();
          groupStart=n;
          group=r[2];
          groupHash=createHash("sha256");
        }
        groupHash.update(data.subarray(pos,end+1));
        counts.set(r[0],(counts.get(r[0])||0)+1);
        if(approved.has(id)||r.slice(12).some(x=>x!==null)) {
          check(same(approved.get(id),r),"clock leaf");
          const bound=physical.acceptance_boundary[group];
          check(same(bound,[r[14],0,0,raw[r[6]].rows])&&physical.pager[group][0]===bound[3],"boundary");
          hits.push({id,range:i,offset:n,reporter_offset:n-groupStart,
            security:r[0],reporter:group,leaf:sum(line(r)),security_counts:securities.get(r[0])[0]});
          approved.delete(id);
        }
        pos=end+1;
        n++;
      }
      check(n===chunk.offset+chunk.rows,"chunk");
    }
    endGroup();
    check(groups===part.reporters&&n===part.rows&&hash.digest("hex")===part.sha256_plain,"part");
    check(physical.rows===n&&physical.position_clocks===hits.filter(h=>h.range===i).length&&
      physical.held_keys_absent===deny.size,"native receipt");
    for(const [s,[v]] of securities)check((counts.get(s)||0)===v[i],"security route");
    check([...counts.keys()].every(k=>securities.has(k)),"missing route");
    ranges.push({first:part.first,last:part.last,reporters:groups,rows:n,
      transport_sha256:part.sha256_plain,native:physical,negative_sha256:negativePin});
  }
  check(!approved.size&&hits.length===98&&reporters.size===8723&&securities.size===18415,"totals");
  const plan=stages.map((phase,i)=>({phase,expected_rows_sha256:sum(line(ordered(expected(p,i))))}));
  return {version:104,domain:"firm",generation:p.current.tuple,tx,sqlPin,rawPin,
    routing:m.routing,ranges,hits,plan,denied:deny.size,raw,
    physical_receipts:"clocked diagnostic only",missing:["before","restored","independent phase pins"],
    full_generation_rollback_verified:false,approved:false,admitted:0};
}

if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href) {
  const [file,root,receipts,out]=process.argv.slice(2);
  const data=line(prepare(file,root,receipts));
  writeFileSync(out,data,{flag:"wx",mode:0o600});
  console.log(sum(data));
}
