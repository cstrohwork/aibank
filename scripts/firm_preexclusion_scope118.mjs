// Node 22+. Firm only, no storage or network. No approval or serving path.
// Source replay uses the pinned main checkout. bind() additionally requires the
// three restricted receipts, never write those inputs or either output to Git.
const main="7bb9f7da12fccf7243be217814fca091b093f1d9",period="2026-09-30";
const target=["firm","ownership-market-20260930-715e49b01273e0f3",period,
  "62c2ca2b4d48ff81fef176790933c56368db4db2dcb8619f1909de70f077409c"];
// accession, normalized blob, compressed SHA256, uncompressed SHA256
const pins=[
  ["0001419186-26-000008","bcdfe19e8dc036c8e8eabef8a107983266a087ce","ac43fc9f354967bcbbc77891f989ccde4a79a628f06a0e6938d5cf2db428631d","ee0e915c5c8dfd6ffcf641ad0601fb4474b83b10bf2f65b901e0a4ffd874db2c"],
  ["0001625244-26-000010","d57fc6f83f6205b90a8f6ae3bde9b2220cdc9969","fae51a3e389247557600c7c8eb62305ed3bbc0ea7b6b9ee042efe659c3160809","03a543bf1654a3f1fcc83f7cdf0ce4f59e153380534b3b06704b2629eca58884"],
  ["0001046192-26-000015","3330940ade1bb5cd3b01e622563e7721e76169b5","bb18c38aaabad5667442530fbadfe8508a298cdfad68a2a345eced4b308eda8b","6274eeb799a2631f23ec0c776325c28884116a4acaf62b90b16b51759b5b045d"],
  ["0001046192-26-000018","e0192d857b63dce82d5fb8ae2dc1b71f2396ad45","5e5e7c5af6c32dcbc780040abced83f629b30511acf15bebe566ac5e67bf3050","a112e60ffc6faeb0172ab4163ec5041981765d82340cdbf08e092f59a1e34584"],
  ["0001728681-26-000008","283b3f5830152ce94677b4319f57eadbec6b8511","fcf814a213053aea931455c477e0bac8ed2094d0809bc437753f903f441fa716","8002bb7998efc4986685efea5c2ec60f9a34cd788cf3ddf09228137865816315"],
  ["0001728681-26-000009","a611a314f4d92b54691da557de99499a87dd0691","473205ed83df14f7d152e621bea5d00d87f4e9629dec37cbf5c772809e177edf","492d24aecf19687d8ba5eea1a832d3e5670ff9f7f0f3fe92bb1217d0bebb5b1e"]
];
const dependencies={
  "output106.json":"93284e5afb3e69e8a0df0392637510304a11d1956ee03ba426eb8ee123fd81d3",
  "output107.json":"7404e9ba1996cee497c3de9da559b24098cc765051b4f285f115d9111329c8c8",
  "firm112-output.json.gz":"3052bae311efefabcacf5772894c9f748a3062a789816472c9bc7dd89a8b25c0"
};
const native="be597f07b6b6d0371a4d8001f48009c3a80de0be8b0378222a296efad10dcd91";
const pilots={AAPL:"037833100",KDP:"49271V100",NVDA:"67066G104",SPGI:"78409V104"};
const requireThat=(ok,reason)=>{if(!ok)throw Error(reason);};
const line=x=>JSON.stringify(x)+"\n";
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
    d.accession,n,d.filing_date,d.source,d.report_date];
  return {reason,key,tuple,title:h.class,issuer:h.issuer};
}



const routes=["source","by_security","by_reporter","export"];
// A whole filing veto must also catch an unexpected ordinal, even on a
// previously unseen security. Missing route evidence is not a zero result.
export function audit(blocked,views){
  const veto=new Set(blocked),counts={};
  requireThat(veto.size>0 && veto.size===blocked.length,"denial population");
  for(const route of routes){
    const rows=views[route];
    requireThat(Array.isArray(rows),"missing route");
    const seen=new Set();
    for(const t of rows){
      requireThat(Array.isArray(t) && t.length===11 && /^\d{10}-\d\d-\d{6}$/.test(t[6]) &&
        Number.isSafeInteger(t[7]) && t[7]>0 && /^cik:\d{10}$/.test(t[2]) &&
        t[10]===period && valid(t[0].slice(6)) && t[0].startsWith("cusip:"),"firm tuple");
      requireThat(!veto.has(t[6]),"whole accession leak");
      const k=t[6]+":"+t[7];
      requireThat(!seen.has(k),"duplicate");
      seen.add(k);
    }
    counts[route]=rows.length;
  }
  return counts;
}
function byId(report){
  const result=new Map();
  for(const {key,tuple} of report.lines){
    if(!result.has(key))result.set(key,[]);
    result.get(key).push(tuple[7]);
  }
  return result;
}
export function compare(old,current){
  requireThat(old.reporter===current.reporter && old.revision==="original" &&
    old.day<current.day && ["add","replace"].includes(current.revision),"chain");
  const left=byId(old),right=byId(current),result=[];
  for(const id of [...new Set([...left.keys(),...right.keys()])].sort()){
    const before=left.get(id)??[],after=right.get(id)??[];
    // A restatement repeating the issuer in the title does not prove class continuity.
    // Missing from a NEW HOLDINGS report never constitutes a removal.
    const status=before.length && after.length?"unresolved_identity":
      after.length?"new":current.revision==="add"?"baseline_only":"removed";
    result.push({id,before,after,status,first_public_filed_on:status==="unresolved_identity"?null:
      status==="new"?current.day:old.day,latest_public_update_on:status==="removed"?current.day:null,
      position_effective_date:null,trade_date:null,approved:false});
  }
  return {original:old.accession,amendment:current.accession,revision:current.revision,
    basis:"identifier presence by official filing date only",events:result};
}
function report(io,i){
  const [a,,packed,plain]=pins[i],b=io.read("CapitalSignal/data/history/normalized/13f/"+a+".json.gz");
  requireThat(io.sha(b)===packed,"packed");
  const raw=io.unpack(b);
  requireThat(io.sha(raw)===plain,"plain");
  const d=JSON.parse(raw),day=d.filing_date,cik=d.manager_cik;
  requireThat(d.cik===cik && d.manager_name.trim() && d.accession===a && d.report_date===period &&
    d.source==="https://www.sec.gov/Archives/edgar/data/"+Number(cik)+"/"+a+".txt" &&
    day>period && day<="2026-12-31" && d.value_unit==="USD" && !d.accepted_at,"binding");
  const revision=d.form==="13F-HR" && !d.amendment_type?"original":
    d.form==="13F-HR/A" && ({"NEW HOLDINGS":"add",RESTATEMENT:"replace"})[d.amendment_type];
  requireThat(revision===["original","original","original","add","original","replace"][i],"revision");
  const lines=d.holdings.map((h,j)=>{
    const x=project(d,h,j+1);
    requireThat(h.value_thousands===h.value_usd && x.issuer && x.title && !x.reason,"literal");
    return {key:x.key,title:x.title,tuple:x.tuple,tuple_sha256:io.sha(line(x.tuple))};
  });
  return {accession:a,reporter:"cik:"+cik,portfolio:period,day,source:d.source,revision,
    acceptance:null,first_public:null,latest_position_update:null,position_effective_date:null,trade_date:null,
    issue:["sole_vote_fields_zero","undeclared_manager_sequence","combination_baseline",
      "additive_combination","superseded_control","replacement_class_unverified"][i],
    proposal:i<2?"deny_whole_accession_for_review":"control_only",lines,
    position_sha256:io.sha(lines.map(x=>line(x.tuple)).join(""))};
}
export function prepare(io){
  const reports=pins.map((_,i)=>report(io,i));
  const controls=[compare(reports[2],reports[3]),compare(reports[4],reports[5])];
  const proposed=reports.slice(0,2),blocked=proposed.map(r=>r.accession);
  const inverse=proposed.flatMap(r=>r.lines.map(x=>x.tuple));
  const negative=proposed.flatMap(r=>r.lines.map(({key,tuple,tuple_sha256})=>
    [r.accession,tuple[7],key,r.reporter,r.issue,tuple_sha256]));
  const probes={};
  for(const [name,cusip] of Object.entries(pilots))
    probes[name]=inverse.filter(x=>x[0]==="cusip:"+cusip).map(x=>x.slice(6,8));
  const securities={},reporters={};
  for(const [i,t] of inverse.entries()){
    (securities[t[0]]??=[]).push(i);
    (reporters[t[2]]??=[]).push(i);
  }
  return {main,version:118,target,pins,dependencies,native,domain:"firm",reports,controls,
    witnesses:[8276066612,8276356411,8276410566],blocked,negative,probes,securities,reporters,
    inverse_sha256:io.sha(inverse.map(line).join("")),negative_sha256:io.sha(line(negative)),
    private_bound:false,physical_verified:false,approved:false,admitted:0,exportable:false};
}

// Optional authenticated join. Never replace the 106 omission vetoes with
// the smaller set of filings visible in the published 107 revision table.
export function bind(io,readPrivate){
  const [veto,base,source]=Object.entries(dependencies).map(([name,digest])=>{
    const b=readPrivate(name);
    requireThat(io.sha(b)===digest,"private pin");
    return JSON.parse(name.endsWith(".gz")?io.unpack(b):io.text(b));
  });
  const p=prepare(io);
  requireThat(line(base.target)===line(target) && line(veto.target)===line(target) &&
    source.native===native && !source.production && !source.admitted,"generation");
  const pre=Object.entries(base.ledger),blocked=new Set(Object.keys(veto.blocked));
  let market=0,review=0,prior=0;
  for(const [a,r] of pre){
    market+=r.market_rows;
    review+=r.review_rows;
    requireThat(blocked.has(a)===Boolean(r.exclusion) &&
      (r.exclusion?r.review_rows===0:r.review_rows===r.market_rows && r.resolver_disposition==="effective"),
      "prior exclusions");
    if(r.exclusion)prior++;
  }
  requireThat(pre.length===8775 && market===3436018 && review===3426412 &&
    prior===44 && blocked.size===193,"pre-exclusion denominator");
  const covers=Object.values(source.reports).filter(x=>x.holds.includes("cover_value_difference"));
  const priorProposed=new Set(covers.map(x=>x.accession));
  requireThat(priorProposed.size===6 && covers.reduce((n,r)=>n+r.counts.bound,0)===3849,"cover scope");
  const join={};
  for(const [i,r] of p.reports.entries()){
    const a=r.accession,x=source.reports[a],z=base.ledger[a];
    if(!x){
      requireThat(i===2 || i===4,"missing raw");
      continue;
    }
    requireThat(z && !blocked.has(a) && z.review_rows===r.lines.length && z.revision===r.revision &&
      z.reporter===r.reporter && z.source===r.source && z.filed===r.day && z.raw_sha256===x.raw_sha256 &&
      z.position_sha256===r.position_sha256 && x.native_sha256===r.position_sha256 &&
      x.normalized_sha256===pins[i][3] && x.rows.length===r.lines.length &&
      x.official_filed_on===r.day && x.portfolio_date===period && x.reporter_id===r.reporter &&
      x.revision===r.revision && x.sec_accepted_at && x.source===r.source,"report proof");
    for(const [j,q] of x.rows.entries()){
      requireThat(q.raw.source_row===j+1 && q.security_id===r.lines[j].key &&
        q.tuple_sha256===r.lines[j].tuple_sha256,"ordinal proof");
      if(i===0)requireThat(q.raw.discretion==="SOLE" && q.role.vote_check==="under" &&
        q.raw.votes.length===3 && q.raw.votes.every(v=>/^0+$/.test(v)),"votes");
      if(i===1)requireThat(q.raw.other_manager.trim()==="2" && q.role.reference==="undeclared_sequence" &&
        Object.keys(x.managers).join()==="1" && !q.role.included_manager_ids.length,"undeclared manager");
    }
    join[a]={raw_sha256:x.raw_sha256,ordinal_sha256:x.ordinal_sha256,sec_accepted_at:x.sec_accepted_at,
      submission_effective:x.submission_effective,holds:x.holds,overlaps_cover:priorProposed.has(a)};
  }
  // Proposals are annotations only. Retain resolver disposition for excluded
  // filings even when effective. Never subtract a cover proposal twice.
  const overlay=pre.map(([a,z])=>[a,z.revision,z.resolver_disposition,z.exclusion,z.market_rows,
    z.review_rows,priorProposed.has(a),p.blocked.includes(a)]);
  const delta=p.negative.filter(row=>!priorProposed.has(row[0]));
  return {...p,private_bound:true,join,overlay,omissions:[...blocked].filter(a=>!base.ledger[a]),
    incremental_vs_six:delta,probe_accessions:[...new Set([...blocked,...priorProposed,...p.blocked])].sort()};
}
