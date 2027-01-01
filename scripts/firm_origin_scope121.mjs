// Offline, firm only. The manager-date convenience snapshot cannot clear
// a revision or attribution hold. Never write either receipt to the repo.
import {prepare as ancestry,bind as join} from "./firm_preexclusion_scope118.mjs";
import {prepare as legacy,bindClocks} from "./firm_controls_scope119.mjs";
import {prepare as plan} from "./firm_pages_scope120.mjs";
const main="ae9eb9fdb3767fce743eef0a1eaff401423aa268",period="2026-09-30";
const mirrors=[
  [
    "0001419186",
    "1bccb3b640a2845d275ccf697560eb4cb198b617",
    "79195a3474697a85cb56cd46c1f051c1150d7ba8a0f92ccee29a26d9e4c26790"
  ],
  [
    "0001625244",
    "a81eda17c1880d42633959d337079ee79a7447b5",
    "90abef73ac073e0cc06488477d1ef8f56750bd190931411bb145398ad8f8f4a2"
  ],
  [
    "0001046192",
    "d0534eb323bc8471ab0a22f90e30e4b8403233a4",
    "522c9e6fac53ee2c9849a39d1804d2423733c712a80ddda4ae091b9e31a9db35"
  ],
  [
    "0001728681",
    "aa756519bcf7ebe0d72a8632d59640eaf27529cb",
    "090f953f875c82f24738f610c4fae8c4f1ea9ae11563cb9e76ffe6b5e5c216b3"
  ]
];
const pin="12c612ae312eba48f3df2b7657ccac150622129b52b4a52a11fa1b907ab75a03";
const line=x=>JSON.stringify(x)+"\n";
const ok=(x,msg)=>{if(!x)throw Error(msg);};
const hash=(io,rows)=>io.sha(rows.map(line).join(""));
const key=t=>t[6]+"/"+t[7];
const eq=(a,b)=>line(a)===line(b);

// Every normalized source line retains its ordinal. No role, security
// class or disposition is inferred from a matching CUSIP or calendar day.
export function reconcile(doc,history){
  ok(history.length && history.every(h=>h.reporter==="cik:"+doc.manager_cik &&
    h.portfolio===period && h.day>=period) && doc.report_date===period,"scope");
  const root=history[0];
  ok(root.revision==="original" && doc.accession===root.accession &&
    doc.source===root.source && doc.filing_date===root.day && doc.form==="13F-HR","root");
  ok(Array.isArray(doc.source_filings) && eq(doc.source_filings,[root.source]) &&
    doc.amendment_review_required===false,"snapshot changed");
  const omitted=history.slice(1).map(h=>{
    ok(["add","replace"].includes(h.revision) && h.day>root.day &&
      !doc.source_filings.includes(h.source),"revision");
    return {accession:h.accession,revision:h.revision,source:h.source,day:h.day,
      rows:h.lines.length,sha256:h.position_sha256};
  });
  return {accession:root.accession,reporter:root.reporter,retained:root.lines.length,
    omitted,review_required_in_snapshot:doc.amendment_review_required,
    reason:omitted.length?"missing_revision_in_snapshot":root.issue,approved:false};
}

// Positive controls may be compared in a normalized-only stage (no
// clocks), or against the original private clock evidence via bind().
export function assertSlice(expected,actual){
  ok(expected.length===98 && actual.length===98,"slice size");
  const keys=new Map(expected.map(t=>[key(t),t]));
  ok(keys.size===98,"duplicate reference");
  for(const t of actual){
    const k=key(t);
    ok(t.length===15 && keys.has(k) && eq(t,keys.get(k)),"slice tuple");
    keys.delete(k);
  }
  return true;
}

export function prepare(io){
  const p=plan(io),h=ancestry(io);
  ok(io.sha(line(p))===pin && eq(h.blocked,p.blocked),"plan");
  const snapshots=mirrors.map(([cik,,sha])=>{
    const b=io.read("CapitalSignal/data/13f/"+cik+"-"+period+".json");
    ok(io.sha(b)===sha,"snapshot pin");
    const d=JSON.parse(io.text(b));
    const rows=h.reports.filter(r=>r.reporter==="cik:"+cik);
    const result=reconcile(d,rows);
    const raw=io.read("CapitalSignal/data/history/normalized/13f/"+result.accession+".json.gz");
    const original=JSON.parse(io.unpack(raw));
    ok(Object.entries(original).every(([k,v])=>eq(d[k],v)),"snapshot content");
    return result;
  });
  const controls=p.ledger.filter(f=>!p.blocked.includes(f.accession));
  const positions=controls.flatMap(f=>f.rows.map(t=>[...t,null,null,null,null]));
  const classes=controls.flatMap(f=>f.rows.map((t,i)=>[key(t),f.classes[i]]));
  const revision=h.reports.map(r=>[r.accession,r.reporter,r.revision,r.day,r.lines.length,r.issue,r.position_sha256]);
  for(const f of controls){
    ok(!revision.some(r=>r[1]===f.reporter) && f.revision==="original","competing reporter");
    revision.push([f.accession,f.reporter,f.revision,f.filed_on,f.rows.length,"unbound_original",f.source_sha256]);
  }
  ok(new Set(revision.map(r=>r[0])).size===8 && new Set(positions.map(key)).size===98,"population");
  const holds=revision.slice(0,6).map(r=>r[0]);
  const probes=h.reports.flatMap(r=>r.lines.map(x=>[r.accession,x.tuple[7],x.key,r.reporter,r.issue,x.tuple_sha256]));
  return {version:121,main,period,market:p.market,plan:pin,mirrors,snapshots,revision,holds,probes,
    columns:p.columns,positions,classes,normalized_sha256:hash(io,positions),
    native:h.native,private_dependencies:{...h.dependencies,"transition.json":p.clock_dependency},
    private_bound:false,approved:false,admitted:0,host_checked:false};
}

// Supply the original bytes of the four named private files. Pin all
// bytes before parsing. Scope118 corroborates the vote/manager exceptions.
// No issuer outside the positive pair can enter this review.
export function bind(io,readPrivate){
  const p=prepare(io),files=new Map();
  for(const [name,pin] of Object.entries(p.private_dependencies)){
    const data=readPrivate(name);
    ok(io.sha(data)===pin,"dependency "+name);
    files.set(name,data);
  }
  const history=join(io,n=>files.get(n));
  const parse=n=>JSON.parse(io.text(files.get(n)));
  const veto=parse("output106.json"),pre=parse("output107.json"),tx=parse("transition.json");
  const bound=bindClocks(io,legacy(io),files.get("transition.json"));
  ok(eq(tx.current.tuple,pre.target) && eq(tx.current.tuple,veto.target) &&
     tx.version===103 && !tx.approved && !pre.approved && !veto.approved,"domain");
  const reject=new Set([...history.probe_accessions,...p.holds]);
  const seen=new Set(),reporters=new Set(p.positions.map(t=>t[2]));
  const denied=[];
  for(const [a,lines] of Object.entries(veto.blocked)){
    const r=veto.receipts[a],z=pre.ledger[a];
    ok(reject.has(a) && lines.length===r.rows && !reporters.has(r.reporter),"block");
    let published=0;
    for(const [j,t] of lines.entries()){
      ok(t[1]===j+1 && t[2]===r.reporter && t[8],"ordinal");
      if(t[10]!==null){
        ok(t[10] && z && z.exclusion===t[8],"disposition");
        published++;
      }
    }
    ok(z?published===z.market_rows && z.review_rows===0:published===0,"previous scope");
    denied.push([a,r.revision,r.reporter,lines.length,published,r.digest]);
  }
  ok(denied.length===193 && denied.reduce((n,r)=>n+r[4],0)===9606,"previous exclusions");
  const classes=new Map(p.classes);
  const links=new Map(tx.review.map(x=>[x.id,x]));
  for(const [a,z] of Object.entries(pre.ledger)){
    if(!reporters.has(z.reporter))continue;
    ok(!reject.has(a) && !z.exclusion && z.revision==="original" &&
      z.resolver_disposition==="effective" && z.review_rows===pre.added[a],"reporter revision");
    const rows=p.positions.filter(t=>t[6]===a).map(t=>t.slice(0,11));
    ok(rows.length===z.review_rows && hash(io,rows)===z.position_sha256,"original coverage");
    seen.add(a);
  }
  ok(seen.size===2 && links.size===98,"original count");
  const leaves=bound.map(({row:r},i)=>{
    const id=key(r),a=r[6],l=links.get(id),z=pre.ledger[a],m=tx.reports[a];
    ok(seen.has(a) && !reject.has(a) && l && l.share_class===classes.get(id) &&
      l.clock_status==="retained_original" && l.reason===null && l.trade_date===null &&
      l.effective_date===null && l.market_sha256===io.sha(line(r.slice(0,11))) &&
      r[15]===z.raw_sha256 && r[15]===m.raw_sha256 && r[8]===z.filed && r[9]===z.source &&
      r[2]===z.reporter && key(p.positions[i])===id,"lineage");
    return [...r.slice(0,11),null,r[12],r[13],r[14]];
  });
  return {version:121,main,market:p.market,normalized_sha256:p.normalized_sha256,
    private_bound:true,pre_exclusion:history.overlay,denied,whole_accession_review:[...reject].sort(),
    controls:leaves,sha256:hash(io,leaves),classes:p.classes,dependencies:p.private_dependencies,
    raw_xml_rechecked:false,approved:false,admitted:0,host_checked:false};
}
