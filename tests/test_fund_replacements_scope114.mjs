// Node 22+. No file is written unless all gates pass.
export function test(api,io) {
  const assert=(v,label)=>{if(!v)throw Error(label);};
  const p=api.prepare(io), data=JSON.stringify(p)+"\n";
  assert(io.sha(data)==="1f38af05fba585f629235d104ed2e36b39f28301a3c93fddc9a3feb27570f4ac","digest");
  assert(p.domain==="fund" && !p.admitted && !p.exportable,"authority");
  function fails(fn,label){
    let rejected=false;
    try{fn();}catch(e){rejected=e.message===label;}
    assert(rejected,label);
  }
  fails(()=>api.prepare({...io,sha:()=>"bad"}),"gzip pin");
  const [a,b]=p.chains;
  assert(a.original.source_rows===1109 && b.original.source_rows===934,"denominator");
  assert(a.prior_table===a.current_table && !a.differences.length,"unchanged table");
  assert(b.prior_table!==b.current_table && b.differences.map(x=>x.ordinal).join()==="17,18,19,26,34,35","delta");
  assert(b.differences.every((x,i)=>x.changes.join()==="asset_category" &&
    x.prior.asset_category===(i<3?"DE":"DFE") && x.current.asset_category==="DIR"),"role change only");
  for(const c of p.chains){
    assert(c.holds.length===3 && c.original.revision==="original" && c.replacement.revision==="replace","revision");
    assert(c.original.official_filed_on==="2026-05-20" && c.replacement.official_filed_on==="2026-08-27","filed days");
    for(const r of [c.original,c.replacement]){
      const bytes=io.read("CapitalSignal/data/history/normalized/funds/"+r.accession+".json.gz");
      const d=JSON.parse(io.unpack(bytes));
      assert(d.report_date===r.portfolio_date && r.accepted_at===null,"clock");
      const ordinals=[...r.rows.map(v=>v[7]),...r.reject.map(v=>v[0])].sort((a,b)=>a-b);
      assert(ordinals.length===d.holdings.length && ordinals.every((x,i)=>x===i+1),"partition");
      assert(r.rows.length===(c===a?7:0),"equity rows");
      assert(r.reject.filter(x=>x[1]==="unresolved_security_identifier").length===(c===a?23:470),"ID screen");
      for(const t of r.rows){
        const h=d.holdings[t[7]-1];
        assert(t.length===11 && h.asset_category==="EC" && h.balance_units==="NS" && t[0]==="cusip:"+h.cusip
          && t[1]===h.issuer && t[2]==="series:"+d.series_id && t[3]===d.fund_name &&
          Number(t[4])===Number(h.balance) && Number(t[5])===Number(h.reported_value_usd) &&
          t[6]===d.accession && t[8]===d.filing_date && t[9]===d.source && t[10]===d.report_date,"tuple");
        assert(r.bySecurity[t[0]].join()===String(t[7]),"reciprocal");
      }
    }
    assert(c.events.length===c.original.rows.length && c.events.every(e=>e.status==="unchanged" &&
      e.prior.length===1 && e.current.length===1 && e.first_public_filed_on===null &&
      e.latest_public_update_on===null && e.position_effective_date===null && e.trade_date===null),"no clock substitution");
  }
  // Negative controls exercise role/duplicate holds. No fixture enters the output.
  const id=a.events[0].security_id;
  const item={issuer:"fixture",asset_category:"EC",balance:"1",reported_value_usd:"1",balance_units:"NS"};
  const report=(r,item)=>({report:{...r,bySecurity:{[id]:[1]}},holdings:[item],axis:{[id]:[1]}});
  const left=report(a.original,item),right=report(a.replacement,item);
  fails(()=>api.compare(left,report(b.replacement,item),io.sha),"chain");
  const status=()=>api.compare(left,right,io.sha).events[0].status;
  right.holdings[0]={...item,balance:"2"};
  assert(status()==="amended","changed amount");
  right.holdings[0]={...item,issuer:"other"};
  assert(status()==="unresolved","issuer mismatch");
  right.holdings[0]=item;
  right.axis[id].push(2);
  assert(status()==="unresolved","duplicate identity");
  return data;
}
if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_fund_replacements_scope114.mjs")) {
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/fund_replacements_scope114.mjs");
  const [root,file,...extra]=process.argv.slice(2);
  if (!root || !file || extra.length) throw Error("ROOT NEW_PRIVATE_OUTPUT");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const result=test(api,io);
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
