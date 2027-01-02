export function test(api,io){
  const check=(x,m)=>{if(!x)throw Error(m);};
  const fails=(f,msg)=>{
    try{f();}catch(e){check(e.message===msg,e.message);return;}
    throw Error("missed "+msg);
  };
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  check(io.sha(data)==="c71789f5269075a5b4468b4351d0166664e3fd2aecf6ac0ecd2e8f474c767b64","ledger");
  check(!p.approved && p.admitted===0 && !p.full_archive && p.coverage.expected===85 &&
    p.coverage.observed===84 && p.coverage.missing.join()==="0001920405-26-000001.json.gz" &&
    !p.coverage.outside.length && p.denial.length===69 && !p.coverage.complete_horizon,"coverage");
  const groups=Object.groupBy(p.ledger,x=>x.reason);
  for(const [reason,n,rows,screened] of [["role_hold",18,7599,7496],["same_portfolio_clock_hold",34,7533,7496],
    ["raw_role_clock_review",16,5926,5888],["other_portfolio",15,5322,5176],["restatement_baseline_review",1,316,316]]){
    const g=groups[reason];
    check(g.length===n && g.reduce((s,f)=>s+f.count,0)===rows &&
      g.reduce((s,f)=>s+f.signature[0],0)===screened,"partition");
    api.compareSet(p,reason,g);
    fails(()=>api.compareSet(p,reason,g.slice(1)),"incomplete");
    for(const x of g){
      check(x.count===x.signature[0]+x.excluded.length && !x.accepted_at &&
        x.reporter_id==="cik:"+x.cik && new Set(x.excluded.map(y=>y[0])).size===x.excluded.length,"ordinal");
      if(reason==="same_portfolio_clock_hold"){
        const other=p.ledger.find(y=>y.accession===x.peers[0]);
        check(x.peers.length===1 && other.peers[0]===x.accession && other.form!==x.form &&
          other.filing_date===x.filing_date && other.portfolio===p.period && other.cik===x.cik,"chain");
      }
    }
  }
  fails(()=>api.compareSet(p,"role_hold",groups.same_portfolio_clock_hold),"filing signature");
  const e=groups.missing_normalized_member[0];
  check(e.cik==="0001920405" && e.form==="13F-HR" && e.portfolio===null &&
    e.filing_date==="2026-05-13" && groups.restatement_baseline_review[0].filing_date==="2026-05-14","baseline");
  const add=groups.same_portfolio_clock_hold.filter(x=>x.amendment==="NEW HOLDINGS");
  check(add.length===1 && add[0].count===6 && add[0].peers.join()==="0001940272-26-000033","additive");
  const v={source:[],by_reporter:[],by_security:[],export:[]};
  for(const route of Object.keys(v)){
    const run=(a,i)=>api.deny(p,{...v,[route]:[[null,null,null,null,null,null,a,i]]});
    for(const id of p.denial)fails(()=>run(id,9999999),"whole accession");
    for(const f of groups.same_portfolio_clock_hold)
      for(let i=1;i<=f.count;i++)fails(()=>run(f.accession,i),"whole accession");
  }
  const controls=api.controls(io,p);
  check(controls.groups.map(x=>x.rows.length).join()==="16,4,5" &&
    controls.groups.every(x=>x.rows.every((r,i)=>r.source_row===i+1 && !r.trade_date &&
      !r.first_public && !r.latest_position_update && !r.effective_date) &&
      x.filing.cik!==x.filing.accession.slice(0,10) && p.denial.includes(x.other_portfolio)) &&
    io.sha(JSON.stringify(controls)+"\n")==="ffd3a59d9c3a1066a27828843ede7437145c642bc2ca588decc232a572ea345c","controls");
  fails(()=>api.controls(io,{...p,denial:[]}),"ledger");
  return data;
}

if(typeof process!=="undefined" && process.argv[1]?.endsWith("test_firm_catalogue_scope136.mjs")){
  const {readFileSync,writeFileSync,readdirSync,lstatSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_catalogue_scope136.mjs");
  const [root,out,mode,...extra]=process.argv.slice(2);
  if(!out || extra.length || ![undefined,"--controls","--q4-membership"].includes(mode))
    throw Error("MAIN NEW_PRIVATE_OUTPUT [--controls|--q4-membership]");
  const io={read:k=>readFileSync(join(root,k)),sha:b=>createHash("sha256").update(b).digest("hex"),
    unpack:b=>gunzipSync(b).toString("utf8"),text:b=>b.toString("utf8"),
    exists:k=>!!lstatSync(join(root,k),{throwIfNoEntry:false})};
  let data=test(api,io);
  if(mode==="--controls")data=JSON.stringify(api.controls(io,JSON.parse(data)))+"\n";
  if(mode==="--q4-membership"){
    const dir=join(root,"CapitalSignal/data/history/normalized/13f");
    const files=readdirSync(dir,{withFileTypes:true}).map(f=>{
      if(!f.isFile())throw Error("nonregular");
      return f.name;
    });
    data=JSON.stringify(api.membership(api.catalogue(io,4),files))+"\n";
  }
  writeFileSync(out,data,{flag:"wx",mode:0o600});
  console.log(io.sha(data));
}
