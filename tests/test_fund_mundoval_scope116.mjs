// Offline Node 22+. Reproduce with the main checkout root and a new private output file.
export function test(api,io){
  const check=(ok,label)=>{if(!ok)throw Error(label);};
  const fails=(fn,reason)=>{
    try{fn();}catch(e){if(e.message===reason)return;throw e;}
    throw Error("expected "+reason);
  };
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  check(io.sha(data)==="5bc4dde5f709355dc3585bf4adafdeb5add18ce3b6e0484c0cd1a819ffa482ec","receipt");
  check(!p.exportable && p.admitted===0 && p.domain==="fund","authority");
  check(p.counts.flat().join()==="249635,4,1,248469,4,1,216105,5,1,118750,2,1","catalogue");
  check(p.reports.map(r=>r.official_filed_on).join()==="2026-02-18,2026-05-15,2026-08-14,2026-11-13","official");
  for(const [i,r] of p.reports.entries()){
    const size=[41,37,37,36][i],a=r.archive;
    check(r.source_rows===size && r.rows.length===size-1 && r.reject.length===1 &&
      r.reject[0].join()===[19,20,19,18][i]+",ineligible_instrument","role");
    check(r.reported_count===(i<2?size:null) && r.dated_copy===(i!==1),"coverage");
    check(!a.raw_verified && [r.accepted_at,r.first_public_filed_on,r.latest_public_update_on,
      r.position_effective_date,r.trade_date].every(v=>v===null),"clock");
    const seen=new Set([r.reject[0][0]]);
    for(const row of r.rows){
      const [id,issuer,reporter,name,q,v,acc,n,day,source,end]=row;
      check(row.length===11 && id.startsWith("cusip:") && issuer && reporter===r.reporter && name==="Mundoval Fund" &&
        Number(q)>0 && Number(v)>=0 && acc===r.accession && day===r.official_filed_on &&
        source===r.source && end===r.portfolio_date && Number.isInteger(n) && n>=1 && n<=size && !seen.has(n),"row");
      check(p.axis.find(x=>x[0]===id)[1][i].join()===String(n),"reciprocal");
      seen.add(n);
    }
    check(seen.size===size,"partition");
    const apple=r.rows.find(x=>x[0]==="cusip:037833100");
    check(apple[7]===[6,8,8,8][i] && Number(apple[4])===6000 &&
      Number(apple[5])===[1631160,1522740,1736160,1998120][i],"AAPL");
    const rec=a.record,asset=[a.asset_id,a.asset_size,rec.release_asset_sha256,rec.sha256,rec.raw_bytes];
    fails(()=>api.link(r,{...rec,raw_file:"other"},p.scoped[i],asset),"archive binding");
    fails(()=>api.link(r,rec,{...p.scoped[i],form:"NPORT-P/A"},asset),"cross-source mismatch");
  }
  check(p.axis.length===46 && p.holds.length===1 && p.holds[0].prior[2]==="cusip:09247X101" &&
    p.holds[0].current[2]==="cusip:09290D101","CUSIP discontinuity");
  const col=id=>p.axis.find(x=>x[0]===id)[1].map(x=>x.length).join();
  check(col("cusip:09247X101")==="1,1,1,0" && col("cusip:09290D101")==="0,0,0,1","false continuity");
  return data;
}

if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_fund_mundoval_scope116.mjs")) {
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/fund_mundoval_scope116.mjs");
  const [root,file,...extra]=process.argv.slice(2);
  if (!root || !file || extra.length) throw Error("ROOT NEW_PRIVATE_OUTPUT");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const result=test(api,io);
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
