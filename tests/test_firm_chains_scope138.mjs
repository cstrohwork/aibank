// Replay against an exact main checkout. Write only to a new private path.
export function test(api,io){
  const ok=(v,m)=>{if(!v)throw Error(m);};
  function rejects(fn,why){
    try{fn();}catch(e){ok(e.message===why,e.message);return;}
    throw Error("missing veto "+why);
  }
  const p=api.prepare(io),s=JSON.stringify(p)+"\n";
  ok(io.sha(s)==="9f3a32d21099c2c58154299e9e0a0a82c5fa76f784f598d207123bfd21153b60" && !p.approved && !p.admitted && !p.complete_horizon &&
    !p.raw_verified && !p.position_lineage_verified && p.domain==="firm","receipt");
  const all=p.chains.flatMap(g=>g.files),seen=all.filter(f=>!f.missing);
  ok(new Set(all.map(x=>x.accession)).size===316 && all.length===p.expected &&
    seen.length===159 && all.filter(f=>f.missing && f.form==="13F-HR").length===35 &&
    all.filter(f=>f.missing && f.form==="13F-HR/A").length===122 &&
    all.every(f=>f.accepted_at===null && (!f.missing || f.portfolio===null && f.count===null)),"membership");
  const sum=(rows,fn)=>rows.reduce((n,x)=>n+fn(x),0);
  ok(sum(seen,x=>x.count)===148083 && sum(seen,x=>x.signature[0])===144611 &&
    sum(seen,x=>x.excluded.length)===3472 && seen.every(f=>f.signature[0]+f.excluded.length===f.count &&
      new Set(f.excluded.map(([i])=>i)).size===f.excluded.length &&
      f.excluded.every(([i])=>Number.isInteger(i) && i>0 && i<=f.count)),"screen");
  const blocked=p.chains.flatMap(g=>g.deny),review=p.chains.flatMap(g=>g.review);
  const guard=api.guard(io,p),views={source:[],by_reporter:[],by_security:[],export:[]};
  ok(blocked.length===300 && review.length===16 &&
    new Set([...review,...blocked]).size===all.length && !guard(review,views).approved,"partition");
  const chain=c=>p.chains.find(g=>g.cik===c);
  for(const g of p.chains){
    ok(g.files.every(x=>x.cik===g.cik) && g.files.length>=3 && g.files.some(x=>x.form==="13F-HR/A"),"group");
    if(g.files.some(x=>x.missing))ok(g.reasons.includes("incomplete_normalized"),"missing");
    if(g.reasons.length){
      ok(!g.review.length && g.deny.length===g.files.length,"quarantine");
    }else{
      ok(g.review.length>0 && g.files.filter(x=>g.review.includes(x.accession)).every(x=>
        x.portfolio===p.period && x.normalized_filed===x.filing_date),"scope");
    }
  }
  const rbc=chain("0001000275"),f=rbc.files.find(x=>x.accession==="0001140361-26-044123");
  ok(f.form==="13F-HR" && f.amendment==="NEW HOLDINGS" && f.count===27032 &&
    rbc.reasons.includes("form_amendment_conflict"),"contradictory form");
  for(const [id,a] of [["0001912835","0001951757-26-001881"],["0001286534","0001286534-26-000005"]]){
    const g=chain(id),x=g.files.find(f=>f.accession===a);
    ok(x.normalized_filed==="2026-11-13" && x.filing_date==="2026-11-12" &&
      g.reasons.includes("multiple_originals") && g.reasons.includes("filed_conflict"),"two originals");
  }
  for(const id of ["0001845943","0002110902"])ok(chain(id).reasons.includes("order_unresolved"),"same day");
  const incomplete=chain("0001685660");
  ok(incomplete.files.filter(x=>x.missing).length===2 && !incomplete.review.length,"visible singleton");
  rejects(()=>api.packet(io,p,"0001685660"),"blocked");
  rejects(()=>api.guard(io,{...p,position_lineage_verified:true}),"ledger");
  const pair=chain("0000858877").review;
  ok(pair.length===2 && chain("0000858877").deny.length===4,"portfolio separation");
  for(const id of pair)rejects(()=>guard([id],views),"split");
  const probe=(id,n)=>[null,null,null,null,null,null,id,n];
  const control=probe(review[0],1);
  for(const id of blocked){
    rejects(()=>guard([id],views),"held");
    const count=all.find(x=>x.accession===id).count;
    for(const name of Object.keys(views)){
      for(const ordinal of count===null?[1]:[1,count,count+1])
        rejects(()=>guard(review,{...views,[name]:[control,probe(id,ordinal)]}),"whole");
    }
  }
  rejects(()=>guard(review,{...views,export:null}),"view");
  rejects(()=>guard([...review,"unknown"],views),"held");
  rejects(()=>api.packet({...io,read:()=>""},p,"0001880785"),"packet source");
  const controls=[
  [
    "0001880785",
    3,
    "768f9b76fa8284391ca70692f0c3699a4d96e44dfcdbf74d7ff9b9c285c98f09",
    4540
  ],
  [
    "0000858877",
    6,
    "ec35d3ef028481083c4c981aaf04af052b1984e3f25eb395951ebcd93712d199",
    9514
  ],
  [
    "0001914606",
    141,
    "e7b8b0f22d3a8459be9ad9a7e638879896dd197bea3a901e067ea8c9aafb9bdf",
    111807
  ],
  [
    "0001959415",
    213,
    "eb092bbe9bed819e4c94634535bc40a58dfc33438c9ca2e5f8f186178a6dd503",
    167330
  ]
];
  for(const [id,n,hash,size] of controls){
    const x=api.packet(io,p,id),json=JSON.stringify(x)+"\n";
    ok(io.sha(json)===hash && x.rows.flat().length===n && !x.approved && !x.admitted &&
      !x.position_lineage_verified && !x.raw_verified,"control");
    for(const rows of x.rows)for(const [index,r] of rows.entries()){
      ok(r.source_row===index+1 && r.reporter_id==="cik:"+id &&
        io.sha(JSON.stringify(r.reported))===r.normalized_row_sha256 &&
        [r.first_public_filed_on,r.latest_public_update_on,r.effective_date,r.trade_date,r.sec_accepted_at]
          .every(t=>t===null),"clocks");
    }
    if(id==="0001914606"){
      const [left,right]=x.rows;
      const changed=right[33],same=right[22];
      ok(same.security_id==="cusip:035710839" && same.status==="unchanged" &&
        same.prior_original[0].join()===left[6].accession+",7" &&
        same.normalized_row_sha256===left[6].normalized_row_sha256 &&
        changed.status==="amended" && changed.prior_original[0][1]===3 &&
        changed.normalized_row_sha256!==left[2].normalized_row_sha256,"moved rows");
      ok(x.changes.some(c=>c.status==="removed" && c.original[0]===1 && !c.amendment.length),"removal");
    }
    if(id==="0000858877")ok(x.chain.counts.original_retained===5 && x.rows[1][0].status==="new","additive");
  }
  return s;
}
if(typeof process!=="undefined" && process.argv[1]?.endsWith("test_firm_chains_scope138.mjs")){
  const {readFileSync,writeFileSync,statSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_chains_scope138.mjs");
  const [root,out,cik,...extra]=process.argv.slice(2);
  if(!out || extra.length)throw Error("MAIN NEW_PRIVATE_OUTPUT [CIK]");
  const io={read:k=>readFileSync(join(root,k)),sha:x=>createHash("sha256").update(x).digest("hex"),
    exists:k=>!!statSync(join(root,k),{throwIfNoEntry:false}),
    unpack:b=>gunzipSync(b).toString("utf8"),text:b=>b.toString("utf8")};
  let data=test(api,io);
  if(cik)data=JSON.stringify(api.packet(io,JSON.parse(data),cik))+"\n";
  writeFileSync(out,data,{flag:"wx",mode:0o600});
  console.log(io.sha(data));
}
