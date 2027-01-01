// Node 22+. Main checkout at 34a97d47 and the separate old manifest.
export function test(api,io){
  const ok=(x,msg)=>{if(!x)throw Error(msg);};
  function reject(fn,msg){
    try{fn();}catch(e){ok(e.message===msg,e.message);return;}
    throw Error("missing veto "+msg);
  }
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  ok(io.sha(data)==="c764018de36aa7913c7e875ca8dbfe89cb2ec218984c0dc0ad61cc0d3d202869" &&
    !p.private_bound && !p.physical_membership_verified && !p.host_checked &&
    !p.controls_carried && !p.approved && p.admitted===0,"pin");
  const {rows,overlap}=p.exception;
  ok(p.before.filing_count===8775 && p.after.filing_count===8776 &&
    p.after.selected===9060 && p.after.position_rows===3436050 && p.delta.reporter_count===1,"census");
  ok(rows.length===32 && new Set(rows.map(t=>t[0])).size===32 &&
    rows.every((r,i)=>r[7]===i+1 && r[8]==="2026-12-31" && r[10]==="2026-09-30" &&
      r.slice(11).every(x=>x===null) && BigInt(r[4].split(".")[0])>BigInt(r[5].split(".")[0])),"units");
  ok(rows.reduce((a,t)=>a+BigInt(t[5].split(".")[0]),0n)===421595n &&
    rows[2][0]==="cusip:037833100" && rows[27][0]==="cusip:67066G104","literal");
  ok(overlap.length===11 && new Set(overlap.map(x=>x[0])).size===10 &&
    overlap.filter(x=>x[1]===15).map(x=>x[4]).join()==="3,29","shared");
  for(const x of overlap){
    const n=BigInt(x[6]),d=BigInt(x[7]);
    ok(n>999n*d && n<1002n*d,"unit review");
  }
  for(const row of rows)reject(()=>api.deny([row]),"quarantine");
  const a=rows[0].slice();a[7]=999999;a[2]="cik:0000000001";
  reject(()=>api.deny([a]),"quarantine");
  const b=rows[0].slice();b[6]="0000000001-26-999999";
  reject(()=>api.deny([b]),"quarantine");
  a[6]=p.outside.accession;
  reject(()=>api.deny([a]),"quarantine");
  reject(()=>api.prepare({...io,previous:()=>io.read("CapitalSignal/data/ownership_market/manifest.json")}),"manifest");
  reject(()=>api.reconcile(p.before,p.before),"generation");
  reject(()=>api.reconcile(p.before,{...p.after,filing_count:8775}),"population drift");
  reject(()=>api.reconcile(p.before,{...p.after,outcomes:{...p.after.outcomes,superseded:0}}),"outcome drift");
  return data;
}

if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_firm_rebase_scope124.mjs")){
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_rebase_scope124.mjs");
  const [root,file,option,...extra]=process.argv.slice(2);
  if(!root || !file || !option || extra.length)throw Error("CURRENT_ROOT NEW_PRIVATE_OUTPUT OLD_MANIFEST");
  const io={previous:()=>readFileSync(option),read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const result=test(api,io);
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
