// Offline 13F negative lineage. Never emits an admission or changes an index.
// See the accompanying retained-input test for invocation.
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

const rolePin="54a1063f7ff199fbf190708880b89f7e177966e3baf23dc727a81701035d35ff";
const peer="0001488542-26-000013";
const peerPin="7a5acffb4f18b7f59d5369a6a7294fbc642b1a887cfc227179c18fd2918cb733";
const parentPin="50706942273142efa68603a0babeebdc31c4a75996b4abb01383223c9b3f1621";
const period="2026-09-30";

// negative[j] has Scope99 columns and classes[j] holds original labels and line hash.
// Both indexes contain zero-based j values. Source ordinals always start at 1.
// collisions: j, peer ordinal, security, peer issuer, peer title, identical issuer,
// identical title, peer tuple digest. An exact match does not establish identity.
// The peer is a comparator, not a member of the manager hold set.
function valid(s) {
  if (!/^[0-9A-Z*@#]{8}[0-9]$/.test(s) || s==="000000000") return false;
  let sum=0;
  for (let i=0;i<8;i++) {
    const n="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#".indexOf(s[i])*(1+i%2);
    sum+=Math.floor(n/10)+n%10;
  }
  return (sum+Number(s[8]))%10===0;
}

function project(d,h,n) {
  const s=(h.cusip||"").trim().toUpperCase();
  requireThat(/^\d+$/.test(h.shares) && Number.isSafeInteger(h.value_usd),"amount");
  const reason=!valid(s)?"unresolved_security_identifier":
    h.share_type!=="SH" || h.put_call?"ineligible_instrument":
    BigInt(h.shares)===0n || h.value_usd<0?"ineligible_quantity_or_value":null;
  const key="cusip:"+s;
  const tuple=[key,h.issuer,"cik:"+d.manager_cik,d.manager_name,
    BigInt(h.shares).toString()+".000000000000",h.value_usd+".000000000000",
    d.accession,n,d.filing_date,d.source,period];
  return {reason,key,tuple,title:h.class,issuer:h.issuer};
}

function source(d,a) {
  requireThat(d.accession===a && d.report_date===period && d.form==="13F-HR" &&
    !d.amendment_type && d.value_unit==="USD" && d.cik===d.manager_cik &&
    /^\d{10}$/.test(d.cik) && d.manager_name.trim() && d.filing_date>=period &&
    d.filing_date<="2026-12-31" &&
    d.source==="https://www.sec.gov/Archives/edgar/data/"+BigInt(d.cik)+"/"+a+".txt","identity");
  // The accession prefix can be an agent. Always use the reporting manager.
  return {reporter:"cik:"+d.manager_cik,form:d.form,portfolio:period,official:d.filing_date,
    url:d.source,accepted:null,firstPublic:null,latestPositionUpdate:null,effective:null,
    tradeDate:null,sourceRows:d.holdings.length};
}

export function prepare(roleBytes,readArchive) {
  const spec=pinned(roleBytes,rolePin);
  const filings={},rejects=[],negative=[],classes=[],bySecurity=new Map(),byReporter=new Map();
  const reasons={};
  for (const entry of spec.filings) {
    const {accession:a,normalized_archive_sha256:pin,raw_source_sha256:raw}=entry;
    const d=pinned(readArchive(a),pin,true);
    const m=source(d,a);
    requireThat(d.holdings.length===entry.source_rows && !filings[a] &&
      !byReporter.has(m.reporter),"filing count or alias");
    filings[a]={...m,pin,rawReference:raw};
    byReporter.set(m.reporter,[]);
    d.holdings.forEach((h,i)=>{
      const {key,reason,tuple,title,issuer}=project(d,h,i+1);
      if (reason) {
        reasons[reason]=(reasons[reason]||0)+1;
        rejects.push([a,i+1,reason,sha(line(h))]);
        return;
      }
      const index=negative.length;
      negative.push([a,i+1,key,m.reporter,"manager_role",sha(line(tuple))]);
      classes.push([issuer,title,sha(line(h))]);
      if (!bySecurity.has(key)) bySecurity.set(key,[]);
      bySecurity.get(key).push(index);
      byReporter.get(m.reporter).push(index);
    });
  }
  requireThat(negative.length===7496 && rejects.length===103 && byReporter.size===18,"partition");
  const second=pinned(readArchive(peer),peerPin,true);
  const comparator={...source(second,peer),accession:peer,pin:peerPin};
  const collisions=[],matched=new Set(),distinct=new Set();
  let outside=0,other=0,conflicts=0;
  second.holdings.forEach((h,i)=>{
    const {key,reason,tuple,title,issuer}=project(second,h,i+1);
    if (reason) {outside++;return;}
    if (!bySecurity.has(key)) {other++;return;}
    distinct.add(key);
    for (const j of bySecurity.get(key)) {
      matched.add(j);
      const [label,cls]=classes[j];
      const same=cls===title;
      if (!same) conflicts++;
      collisions.push([j,i+1,key,issuer,title,label===issuer,same,sha(line(tuple))]);
    }
  });
  const counts={held:negative.length,rejected:rejects.length,reasons,securities:bySecurity.size,
    reporters:byReporter.size,matchedHeld:matched.size,sharedKeys:distinct.size,
    peerOutside:outside,peerOther:other,peerShared:second.holdings.length-outside-other,
    comparisons:collisions.length,differentTitle:conflicts,admitted:0};
  return {schema:"firm-role-class-100.1",domain:"firm",period,rolePin,parentPin,counts,
    filings,negative,classes,rejects,security:Object.fromEntries(bySecurity),
    reporter:Object.fromEntries(byReporter),comparator,collisions,approved:false};
}

export const outputPin="031feb8f4c78bc728222dfeb6caf7b8a4c56595a9d058502c067e42849e24e32";
export function validate(packet) {
  requireThat(sha(line(packet))===outputPin,"packet drift");
  return outputPin;
}

export function compare(packet,priorBytes) {
  validate(packet);
  const prior=pinned(priorBytes,parentPin);
  const held=prior.filter(r=>r[4]==="manager_role");
  requireThat(prior.length===9606 && held.length===7496 && line(held)===line(packet.negative),
    "Scope99 exclusion drift");
  return held.length;
}

// Offline only. Inputs: exact #531 review, pinned main normalized/13f directory,
// new private output path, optional private Scope99 negative.json. Never publish.
if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  const [review,dir,out,prior]=process.argv.slice(2);
  const packet=prepare(readFileSync(review),a=>readFileSync(dir+"/"+a+".json.gz"));
  const digest=validate(packet);
  const compared=prior?compare(packet,readFileSync(prior)):null;
  writeFileSync(out,line(packet),{mode:0o600,flag:"wx"});
  console.log(JSON.stringify({digest,compared,counts:packet.counts}));
}
