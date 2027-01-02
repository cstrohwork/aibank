// Node 22+. Pinned main data root and a new private output path.
export function test(api,io){
  const ok=(v,m)=>{if(!v)throw Error(m);};
  function rejects(fn,why){
    try{fn();}catch(e){ok(e.message===why,e.message);return;}
    throw Error("missing veto "+why);
  }
  const p=api.prepare(io),s=JSON.stringify(p)+"\n";
  ok(io.sha(s)==="ed3780bf6cd49fe2e41914b28a821bb62a16dbccb8b268894af04d055be98e84" && !p.approved && !p.admitted && !p.complete_horizon &&
    !p.raw_verified && !p.position_lineage_verified && p.domain==="firm","receipt");
  const all=p.chains.flatMap(g=>g.files),seen=all.filter(f=>!f.missing);
  const denied=new Set(p.chains.flatMap(g=>g.deny)),review=new Set(p.chains.flatMap(g=>g.review));
  ok(p.prior+p.expected+p.remaining===9566 && p.amendments===358 && p.remaining===8518 &&
    p.next_cik==="0000217448" && p.chains.length===168 && all.length===475 &&
    new Set(all.map(x=>x.accession)).size===475 && seen.length===328 &&
    all.every(f=>f.accepted_at===null && (!f.missing || f.portfolio===null && f.count===null)),"coverage");
  ok(denied.size===334 && review.size===141 &&
    all.every(f=>denied.has(f.accession)!==review.has(f.accession)),"partition");
  const sum=(rows,fn)=>rows.reduce((n,x)=>n+fn(x),0);
  ok(sum(seen,x=>x.count)===293316 && sum(seen,x=>x.signature[0])===283757 &&
    sum(seen,x=>x.excluded.length)===9559 && seen.every(f=>f.signature[0]+f.excluded.length===f.count &&
      new Set(f.excluded.map(([i])=>i)).size===f.excluded.length &&
      f.excluded.every(([i])=>Number.isInteger(i) && i>0 && i<=f.count)),"screen");
  const retained=seen.filter(f=>review.has(f.accession));
  ok(retained.length===141 && retained.filter(x=>!x.excluded.length).length===99 &&
    sum(retained,x=>x.count)===215584 && sum(retained,x=>x.signature[0])===209222 &&
    retained.every(f=>f.portfolio===p.period && f.filing_date===f.normalized_filed),"review");
  const prior=seen.filter(f=>f.form==="13F-HR/A");
  ok(prior.length===2 && prior.every(f=>f.cik==="0001132716" && f.amendment==="NEW HOLDINGS" &&
    denied.has(f.accession)) && prior.map(f=>f.portfolio).sort().join()==="2025-09-30,2025-12-31","prior only");
  const dates=seen.filter(x=>x.filing_date!==x.normalized_filed);
  ok(dates.length===5 && dates.every(f=>f.filing_date==="2026-11-12" && f.normalized_filed==="2026-11-13"
    && denied.has(f.accession)),"filed conflict");
  ok(p.chains.filter(g=>g.files.some(f=>f.missing)).length===19 &&
    p.chains.every(g=>!g.reasons.length || !g.review.length),"gap");
  const clashes=api.collisions(io,p),x=clashes.find(c=>c.cik==="0002079652");
  ok(clashes.length===6 && clashes.every(c=>c.selected===null && c.accessions.every(id=>denied.has(id))) &&
    clashes.filter(c=>!c.unmatched.length).length===5 && x.pairs.length===78 &&
    x.pairs.filter(([a,b])=>a!==b).length===12 && x.unmatched.length===2 &&
    x.unmatched.every(r=>r.ordinal===57) && x.unmatched.map(r=>r.screen_hold).join()==="security,option",
    "duplicate originals");
  rejects(()=>api.packet(io,p,"0002079652"),"held");
  rejects(()=>api.packet(io,p,"0001132716"),"held");
  rejects(()=>api.packet(io,{...p,admitted:1},"0000014745"),"ledger");
  rejects(()=>api.packet({...io,read:()=>""},p,"0000014745"),"source");
  const controls=[
  [
    "0000014745",
    "0000014745-26-000007",
    1058,
    "36442e39f40637aa8fff76de34871da22d9e631087c99d4e7511972348e385b3",
    744518
  ],
  [
    "0001534561",
    "0001534561-26-000013",
    67,
    "ee34b89ea542d439a3205de0f7d73dcc3084c0233a1f6f2db41064e3fb105189",
    48193
  ],
  [
    "0001665901",
    "0001193125-26-426669",
    2,
    "a5dec22a22939bb24c9f58e1db8cbccea491ccfccb5b43527fde6265f00d7b0f",
    2337
  ],
  [
    "0000005272",
    "0000005272-26-000094",
    1,
    "0509b0b8ab9eeea4f01ea80c547be92c1dd69fddd948e2356b9d99ed43c7015b",
    1590
  ],
  [
    "clash",
    null,
    6,
    "2e565e6aa38e90b693bf55fbd192cae825e52960435974b9654c92a28338e26b",
    5047
  ]
];
  const routes=["source","by_reporter","by_security","export"];
  for(const [id,accession,n,hash] of controls){
    const data=id==="clash"?clashes:api.packet(io,p,id);
    ok(io.sha(JSON.stringify(data)+"\n")===hash,"control");
    if(id==="clash")continue;
    ok(data.rows.length===n && !data.approved && !data.admitted && !data.position_lineage_verified &&
      data.rows.every((r,i)=>r.source_row===i+1 && r.accession===accession &&
        r.reporter_id==="cik:"+id && r.security_id==="cusip:"+r.reported.cusip &&
        r.normalized_row_sha256===io.sha(JSON.stringify(r.reported)) &&
        [r.first_public_filed_on,r.latest_public_update_on,r.effective_date,r.trade_date,r.sec_accepted_at]
          .every(t=>t===null)),"lineage");
    if(id==="0000014745")ok([665,556,71,772].map(i=>data.rows[i-1].reported.cusip).join()===
      "67066G104,49271V100,037833100,78409V104","target securities");
    const check=api.check(io,p,id);
    const views=Object.fromEntries(routes.map(k=>[k,data.keys.slice().reverse()]));
    const result=check(views);
    ok(result.matched===n && !result.approved && !result.admitted,"reciprocal");
    for(const k of routes){
      const change=items=>check({...views,[k]:items});
      rejects(()=>change(views[k].slice(1)),"count");
      const first=views[k][0],rest=views[k].slice(1);
      if(n>1)rejects(()=>change([rest[0],...rest]),"membership");
      for(const i of [1,2,3,4])rejects(()=>change([first.with(i,"invalid"),...rest]),"membership");
      if(n===1)for(const f of all.filter(x=>denied.has(x.accession))){
        for(const j of f.missing?[1]:[1,f.count,f.count+1])
          rejects(()=>change([[f.accession,j,...first.slice(2)]]),"accession");
      }
    }
  }
  return s;
}
if(typeof process!=="undefined" && process.argv[1]?.endsWith("test_firm_residual_scope139.mjs")){
  const {readFileSync,writeFileSync,statSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_residual_scope139.mjs");
  const [root,out,cik,...extra]=process.argv.slice(2);
  if(!out || extra.length)throw Error("MAIN NEW_PRIVATE_OUTPUT [CIK|--conflicts]");
  const io={read:k=>readFileSync(join(root,k)),sha:x=>createHash("sha256").update(x).digest("hex"),
    exists:k=>!!statSync(join(root,k),{throwIfNoEntry:false}),
    unpack:b=>gunzipSync(b).toString("utf8"),text:b=>b.toString("utf8")};
  let data=test(api,io);
  if(cik){
    const p=JSON.parse(data);
    data=JSON.stringify(cik==="--conflicts"?api.collisions(io,p):api.packet(io,p,cik))+"\n";
  }
  writeFileSync(out,data,{flag:"wx",mode:0o600});
  console.log(io.sha(data));
}
