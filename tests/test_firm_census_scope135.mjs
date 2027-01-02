// Offline tests, Node 22+. Mutations exercise vetoes and are absent from the artifact.
export function test(api,io){
  const check=(v,m)=>{if(!v)throw Error(m);};
  const fails=(f,msg)=>{
    try{f();}catch(e){check(e.message===msg,e.message);return;}
    throw Error("missed "+msg);
  };
  const p=api.prepare(io),data=JSON.stringify(p)+"\n",xs=p.ledger.slice(6);
  check(io.sha(data)==="2b721532d1afc5a635f3ceb2cc8abc9d68f2af3d82980df8ed69bce20f0699f9" &&
    p.delta_sha256==="daf243a844c5380c8d9da46437ef5ac7f509198a450e0ecf2c45ef39ebe407b5" &&
    !p.approved && !p.admitted && !p.full_inventory,"receipt");
  check(api.canonical({z:[],a:"É\n💵"})==='{"a":"\\u00c9\\n\\ud83d\\udcb5","z":[]}',"Python JSON");
  check(xs.length===228 && new Set(xs.map(x=>x.reporter_id)).size===227 &&
    xs.reduce((n,x)=>n+x.count,0)===61297 && xs.reduce((n,x)=>n+x.options,0)===494 &&
    xs.every(x=>x.filed==="2026-05-14" && x.portfolio!==p.period && p.denied.includes(x.accession)) &&
    xs.filter(x=>x.portfolio==="2025-12-31").length===3 &&
    xs.filter(x=>x.repeated_keys.length).length===31 &&
    xs.flatMap(x=>x.repeated_keys).length===7413 &&
    xs.flatMap(x=>x.repeated_keys.flat()).length===22316,"coverage");
  const [a]=xs.filter(x=>x.revision==="restatement");
  check(a.accession==="0001920405-26-000002" && a.portfolio==="2026-03-31" &&
    xs.filter(x=>x.reporter_id===a.reporter_id).length===1 && a.repeated_keys.length===18 &&
    a.repeated_keys.every(k=>k.length===2) && a.count===316,"restatement");
  const pair=xs.filter(x=>x.reporter_id==="cik:0002110669");
  check(pair.length===2 && pair[0].filed===pair[1].filed && pair[0].portfolio!==pair[1].portfolio &&
    pair.every(x=>x.revision==="original") && pair[0].count===33 && pair[1].count===32,"same day");
  const [n,k]=p.ledger.filter(x=>x.portfolio===p.period);
  check(n.reporter_id==="cik:0001670322" && n.count===14 && k.count===84 && p.details.length===479,"control");
  for(const x of [n,k,a,...pair]){
    const rows=p.details.filter(r=>r.accession===x.accession);
    check(rows.length===x.count && rows.every((r,i)=>r.ordinal===i+1 && r.change===null &&
      r.trade_date===null && r.first_public===null && r.latest_update===null && r.effective===null &&
      r.accepted_at===null && r.normalized_row_sha256===io.sha(JSON.stringify(r.reported))),"rows");
    for(const indices of x.repeated_keys)
      check(new Set(indices.map(i=>rows[i-1].normalized_row_sha256)).size===indices.length,"collapsed");
  }
  const review={rejected:[],rejected_revision_reporters:[],as_of:p.as_of,archive_files:p.ledger.length,errors:{}};
  const item=x=>({accession:x.accession,archive_sha256:x.packed,published_rows:x.count});
  const batch={domain:"firm",schema_version:1,period:p.period,as_of:p.as_of,source_sha256:p.source_sha256,tag:"ownership-market-20260930-7000b84589048e60",
    filings:[item(n),item(k)],pilot_counts:{AAPL:1,KDP:0,NVDA:0,SPGI:0}};
  const inv=Object.fromEntries(p.ledger.map(x=>[x.accession+".json.gz",x.packed]));
  const bounded={...batch,archive_inventory_sha256:p.bounded_sha256,rejected_sources_sha256:io.sha("[]")};
  api.checkDigests(io,inv,review,bounded);
  fails(()=>api.checkDigests(io,{...inv,[a.accession+".json.gz"]:n.packed},review,bounded),"census");
  fails(()=>api.checkDigests(io,inv,{...review,errors:{fixture:1}},bounded),"rejections");
  fails(()=>api.checkDigests(io,inv,{...review,errors:{fixture:1},
    rejected:[{archive:a.accession+".json.gz"}]},bounded),"census");
  fails(()=>api.reconcile(io,p,[],review,{...batch,source_sha256:p.delta_sha256}),"domain");
  const selected=api.veto(p,review,batch);
  check(selected.size===2 && p.denied.length===237,"selection");
  for(const x of [a,...pair,n])fails(()=>api.veto(p,review,{...batch,filings:[...batch.filings,item(x)]}),"filing");
  fails(()=>api.veto(p,review,{...batch,pilot_counts:{AAPL:1}}),"anchors");
  fails(()=>api.veto(p,{...review,rejected_revision_reporters:[n.reporter_id]},batch),"filing");
  const scope={unscoped:false,registrant_hints:[n.reporter_id],affected_reporter_ids:[]};
  const v=q=>api.veto(p,{...review,rejected:[{portfolio:null,quarantine_scope:q}]},batch);
  fails(()=>v(scope),"reporter");
  fails(()=>v({...scope,unscoped:true}),"rejected");
  fails(()=>api.reconcile(io,p,[],review,batch),"population");
  const names=p.ledger.map(x=>x.accession+".json.gz");
  // Even an internally consistent bounded ledger is not the full directory.
  const known=new Map(p.ledger.map(x=>[x.packed,x.blob]));
  fails(()=>api.reconcile({...io,blob:b=>known.get(io.sha(b)),tree:()=>p.bounded_sha256},
    p,names,review,batch),"directory");
  const views={source:[],by_security:[],by_reporter:[],export:[]};
  for(const route of Object.keys(views)){
    const run=(id,ordinal)=>api.deny(selected,{...views,[route]:[[null,null,null,null,null,null,id,ordinal]]});
    run(n.accession,1);
    for(const id of p.denied)fails(()=>run(id,9999999),"outside");
    for(const x of p.details)if(!selected.has(x.accession))fails(()=>run(x.accession,x.ordinal),"outside");
  }
  return data;
}

if(typeof process!=="undefined" && process.argv[1]?.endsWith("test_firm_census_scope135.mjs")){
  const {readFileSync,writeFileSync,readdirSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_census_scope135.mjs");
  const [root,out,...extra]=process.argv.slice(2);
  if(!out || ![0,2].includes(extra.length))throw Error("MAIN NEW_PRIVATE_OUTPUT [FIRM_ARCHIVE_CENSUS_JSON BATCH_JSON]");
  const git=(kind,data)=>createHash("sha1").update(kind+" "+data.length+"\0").update(data).digest("hex");
  const io={text:b=>b.toString('utf8'),read:k=>readFileSync(join(root,k)),sha:x=>createHash("sha256").update(x).digest("hex"),
    unpack:b=>gunzipSync(b).toString("utf8"),blob:b=>git("blob",b),
    tree:entries=>git("tree",Buffer.concat(entries.flatMap(([name,id])=>
      [Buffer.from("100644 "+name+"\0"),Buffer.from(id,"hex")])))};
  const data=test(api,io);
  if(extra.length){
    const dir=join(root,"CapitalSignal/data/history/normalized/13f");
    const files=readdirSync(dir,{withFileTypes:true}).map(x=>{
      if(!x.isFile())throw Error("non-regular entry");
      return x.name;
    });
    console.log(api.reconcile(io,JSON.parse(data),files,...extra.map(f=>JSON.parse(readFileSync(f,"utf8")))));
  }
  writeFileSync(out,data,{flag:"wx",mode:0o600});
  console.log(io.sha(data));
}
