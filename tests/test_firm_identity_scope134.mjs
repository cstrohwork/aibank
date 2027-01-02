// Node 22+. Use exact retained inputs and unmodified UTF8 witness comment bodies.
export function test(api,io){
  const ok=(x,msg)=>{if(!x)throw Error(msg);};
  const fails=(fn,msg)=>{
    try{fn();}catch(e){ok(e.message===msg,e.message);return;}
    throw Error("missed "+msg);
  };
  const p=api.prepare(io),data=JSON.stringify(p)+"\n",xs=p.increment;
  ok(io.sha(data)==="c7f714a1368f34e7e89237458c44acfca21ab056fd0157c7117e29f5006665b1","receipt");
  ok(!p.approved && !p.admitted && !p.raw_checked && !p.full_census_checked &&
    xs.length===103 && new Set(xs.map(x=>x.reporter)).size===102 &&
    xs.reduce((s,x)=>s+x.count,0)===84971 && xs.reduce((s,x)=>s+x.options,0)===8982 &&
    xs.every(x=>x.filed==="2026-05-14" && !x.accepted_at && x.reason==="other_portfolio") &&
    xs.filter(x=>x.form==="13F-HR" && x.portfolio==="2026-03-31").length===101,"denominator");
  const a=xs.filter(x=>x.form==="13F-HR/A");
  ok(a.length===2 && a[0].count===72 && a[1].count===630 && a[1].portfolio==="2025-12-31" &&
    xs.some(x=>x.reporter===a[1].reporter && x.filed===a[1].filed && x.count===642 &&
      x.revision==="original" && x.portfolio==="2026-03-31"),"cross-period collision");
  ok(p.amendments.length===702,"line census");
  for(const f of a){
    const d=JSON.parse(io.unpack(io.read("CapitalSignal/data/history/normalized/13f/"+f.accession+".json.gz")));
    const rows=p.amendments.filter(x=>x.accession===f.accession);
    ok(rows.length===f.count && rows.every((r,i)=>r.ordinal===i+1 && r.security_id===null &&
      !r.change && !r.trade_date && !r.effective_date && !r.first_public && !r.latest_position_update &&
      r.row_sha256===io.sha(JSON.stringify(d.holdings[i])) && r.reporter===f.reporter &&
      r.portfolio===f.portfolio && r.cusip===d.holdings[i].cusip),"line proof");
  }
  const [n,k]=p.ledger.filter(x=>x.portfolio===p.period);
  ok(n.rows.length===14 && k.rows.length===84 && new Set(p.denied).size===112,"controls");
  // Mutations are tests only. No synthetic filing is included in the receipt.
  const reject=f=>({archive:f.accession+".json.gz",accession:f.accession,reporter_id:null,
    registrant_id:null,source_url:f.source,portfolio:f.portfolio,filed:f.filed,error:"fixture"});
  const check=(f,patch={},pin=f.packed)=>{
    const x={...reject(f),...patch};
    return api.guard(p,{as_of:p.as_of,archive_files:1,errors:{fixture:1},
      rejected_revision_reporters:[],rejected:[x]},{[x.archive]:pin},io);
  };
  const nullClock=check(n,{filed:null,portfolio:null});
  ok(!nullClock.stop && nullClock.reporters.join()===n.reporter && n.reporter==="cik:0001670322" &&
    !nullClock.denied.includes(k.accession) && nullClock.denied.includes(n.accession) &&
    nullClock.exceptions[0].reason==="clock_review","agent prefix");
  ok(check(n).exceptions[0].reason==="revision_review" &&
    check(n,{filed:"2026-02-29"}).exceptions[0].reason==="clock_review" &&
    check(n,{filed:"2027-01-02"}).exceptions[0].reason==="clock_review","date");
  const conflict=check(n,{reporter_id:k.reporter});
  ok(conflict.reporters.length===2 && conflict.denied.includes(k.accession) &&
    conflict.denied.includes(n.accession),"conflict");
  for(const source_url of [null,k.source,n.source+"?q",n.source.replace("www.sec.gov","www.sec.gov.invalid")])
    ok(check(n,{source_url}).stop,"no fallback");
  ok(check(n,{accession:null}).stop && check(n,{archive:"../bad"}).stop,"archive name");
  fails(()=>check(n,{},"wrong"),"archive digest");
  const older=check(a[1]);
  ok(!older.stop && !older.reporters.length && older.exceptions[0].reason==="other_portfolio" &&
    check(a[1],{portfolio:null}).reporters.join()===a[1].reporter,"amendment");
  const item=x=>({accession:x.accession,published_rows:x.rows.length,archive_sha256:x.packed});
  const batch={domain:"firm",schema_version:1,period:p.period,tag:p.tag,as_of:p.as_of,filings:[item(k)]};
  const attempt=(filings,o=nullClock)=>api.vetoSelection(p,o,{...batch,filings});
  ok(attempt([item(k)]).checked===1 && !attempt([item(n),item(k)],older).approved,"subset");
  for(const items of [[item(n)],[item(k),item(k)],[item(p.ledger[0])],[{...item(k),published_rows:83}],
    [{...item(k),archive_sha256:n.packed}]])fails(()=>attempt(items),"held filing");
  fails(()=>attempt([item(k)],check(n,{source_url:null})),"selection");
  const views={source:[],by_reporter:[],by_security:[],export:[]};
  api.deny(older,views);
  for(const route of Object.keys(views)){
    const probe=(id,i,reporter)=>[null,null,reporter,null,null,null,id,i];
    const leak=(id,i)=>fails(()=>api.deny(older,{...views,[route]:[probe(id,i,k.reporter)]}),"denied");
    api.deny(nullClock,{...views,[route]:[probe(k.accession,1,k.reporter)]});
    fails(()=>api.deny(nullClock,{...views,[route]:[probe(k.accession,1,n.reporter)]}),"denied");
    fails(()=>api.deny(nullClock,{...views,[route]:[probe(n.accession,1,k.reporter)]}),"denied");
    for(const id of p.denied)leak(id,9999999);
    for(const line of p.amendments)leak(line.accession,line.ordinal);
  }
  return data;
}

if(typeof process!=="undefined" && process.argv[1]?.endsWith("test_firm_identity_scope134.mjs")){
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_identity_scope134.mjs");
  const [root,lead,witness,out]=process.argv.slice(2);
  if(!out)throw Error("MAIN HEAD757 COMMENT_DIR NEW_OUTPUT");
  const io={read:k=>readFileSync(k.startsWith("w")?join(witness,k.slice(1)+".txt"):join(k.startsWith("scripts/")?lead:root,k)),
    sha:x=>createHash("sha256").update(x).digest("hex"),unpack:b=>gunzipSync(b).toString("utf8"),text:b=>b.toString("utf8")};
  const data=test(api,io);
  writeFileSync(out,data,{flag:"wx",mode:0o600});
  console.log(io.sha(data));
}
