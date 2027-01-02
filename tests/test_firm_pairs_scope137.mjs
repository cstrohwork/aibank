// Node 22+ with pinned main data. Each output is private and exclusive.
export function test(api,io){
  const ok=(v,m)=>{if(!v)throw Error(m);};
  function rejects(f,m){
    try{f();}catch(e){ok(e.message===m,e.message);return;}
    throw Error("missing veto "+m);
  }
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  ok(io.sha(data)==="7ef36b960334d24dd0bc5ebb2c6715798ee38b5776d2d88d3bb07f0573a375f8" &&
    p.domain==="firm" && !p.raw_checked && !p.complete_horizon && !p.approved && !p.admitted,"receipt");
  const docs=p.pairs.flatMap(x=>[x.original,x.amendment]),deny=new Set(p.deny);
  ok(new Set(docs.map(f=>f.accession)).size===174 && docs.length===p.expected &&
    new Set(docs.map(f=>f.reporter_id)).size===87 && deny.size===75,"coverage");
  const total=(rows,fn)=>rows.reduce((n,x)=>n+fn(x),0);
  ok(total(docs,x=>x.count)===126222 && total(docs,x=>x.signature[0])===124610 &&
    total(docs,x=>x.excluded.length)===1612 && docs.every(x=>x.accepted_at===null &&
      x.count===x.excluded.length+x.signature[0] && x.excluded.every(([i])=>i>0&&i<=x.count) &&
      new Set(x.excluded.map(([i])=>i)).size===x.excluded.length),"pre-exclusion census");
  const guard=api.guard(io,p),views={source:[],by_reporter:[],by_security:[],export:[]};
  const expected={replacement:56,addition:13,different_portfolio:17,filing_date_conflict:1};
  for(const {original:a,amendment:b,kind,counts} of p.pairs){
    ok(Object.hasOwn(expected,kind) && --expected[kind]>=0 && a.reporter_id===b.reporter_id &&
      a.form==="13F-HR" && b.form==="13F-HR/A" && a.portfolio==="2026-09-30","chain");
    const left=a.accession,right=b.accession;
    if(kind==="filing_date_conflict"){
      ok(left==="0001193125-26-464328" && right==="0001193125-26-467250" &&
        a.normalized_filed==="2026-11-16" && a.catalogue_filed==="2026-11-17" &&
        a.feed_observed.startsWith("2026-11-17T11:25:14.") && b.normalized_filed==="2026-11-18" &&
        a.signature[0]===221 && b.signature[0]===221 && !Object.keys(counts).length,"clock");
      rejects(()=>api.packet(io,p,"0001001085"),"ineligible");
      rejects(()=>guard([left],views),"hold");
      rejects(()=>guard([right],views),"hold");
    }else if(kind==="different_portfolio"){
      ok(b.portfolio<a.portfolio && !Object.keys(counts).length,"unrelated");
      guard([left],views);
      rejects(()=>guard([right],views),"hold");
    }else{
      ok(a.normalized_filed===a.catalogue_filed && b.normalized_filed===b.catalogue_filed &&
        a.normalized_filed<b.normalized_filed && a.portfolio===b.portfolio,"date order");
      if(kind==="addition"){
        ok(b.amendment==="NEW HOLDINGS" && !counts.removed,"additive");
        guard([left,right],views);
        for(const id of [left,right])rejects(()=>guard([id],views),"split");
      }else{
        ok(b.amendment==="RESTATEMENT" && !counts.original_retained,"replacement");
        guard([right],views);
        rejects(()=>guard([left],views),"hold");
      }
    }
  }
  ok(Object.values(expected).every(n=>n===0),"matrix");
  const blocked=docs.filter(f=>deny.has(f.accession)),ids=docs.filter(f=>!deny.has(f.accession)).map(f=>f.accession);
  ok(ids.length===99 && total(blocked,x=>x.count)===56102 && total(blocked,x=>x.signature[0])===55291,"whole filings");
  const probe=(id,i)=>[null,null,null,null,null,null,id,i];
  const control=probe(ids[0],1);
  guard(ids,views);
  rejects(()=>guard([...ids,ids[0]],views),"selection");
  rejects(()=>guard(["unknown"],views),"hold");
  for(const name of Object.keys(views)){
    guard(ids,{...views,[name]:[control]});
    for(const f of blocked){
      for(const i of [1,f.count,f.count+1])
        rejects(()=>guard(ids,{...views,[name]:[control,probe(f.accession,i)]}),"outside");
    }
  }
  rejects(()=>api.guard(io,{...p,deny:[]}),"ledger");
  rejects(()=>api.packet({...io,read:()=>""},p,"0002089727"),"replay");
  for(const [cik,n,m,status,sha] of [
    ["0002089727",6,7,"unchanged","8b5fc68f4dc0d836ffb802162343d3c5f433984ed4a00e49f0a83103d09aa788"],
    ["0001512848",25,1,"original_retained","62ef4f147b2c9a34eda55606c4a3d1c852435e16ffe8af982f1306e61ded58e7"]
  ]){
    const x=api.packet(io,p,cik);
    ok(io.sha(JSON.stringify(x)+"\n")===sha && !x.approved && !x.admitted &&
      x.pair.counts[status]===n && x.pair.counts.new===1,"controls");
    for(const [i,k] of [n,m].entries()){
      const side=i?"amendment":"original";
      const refs=x.changes.flatMap(y=>y[side]).sort((a,b)=>a-b);
      ok(x.rows[i].length===k && refs.length===k && x.rows[i].every((r,j)=>
        r.source_row===j+1 && refs[j]===j+1 && r.security_id==="cusip:"+r.reported.cusip &&
        r.accession===x.pair[side].accession && r.normalized_row_sha256===io.sha(JSON.stringify(r.reported)) &&
        [r.sec_accepted_at,r.first_public_filed_on,r.latest_public_update_on,r.effective_date,r.trade_date]
          .every(d=>d===null)),"lineage");
    }
  }
  return data;
}
if(typeof process!=="undefined" && process.argv[1]?.endsWith("test_firm_pairs_scope137.mjs")){
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_pairs_scope137.mjs");
  const [root,out,cik,...extra]=process.argv.slice(2);
  if(!out || extra.length)throw Error("MAIN NEW_PRIVATE_OUTPUT [CIK]");
  const io={read:k=>readFileSync(join(root,k)),sha:x=>createHash("sha256").update(x).digest("hex"),
    unpack:b=>gunzipSync(b).toString("utf8"),text:b=>b.toString("utf8")};
  let data=test(api,io);
  if(cik)data=JSON.stringify(api.packet(io,JSON.parse(data),cik))+"\n";
  writeFileSync(out,data,{flag:"wx",mode:0o600});
  console.log(io.sha(data));
}
