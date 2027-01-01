// Node 22+ only. Run from checkout root with a new private destination.
export function test(api,io) {
  const assert=(ok,label)=>{if(!ok) throw Error(label);};
  function fails(fn) {try{fn();}catch{return;}throw Error("expected rejection");}
  const p=api.prepare(io), data=JSON.stringify(p)+"\n";
  assert(io.sha(data)==="7748857443df688b1fd6bbd532abb9c629957e0ad5fd2dee2581b349f4533527","checksum");
  assert(!p.exportable && !p.admitted && p.domain==="fund","authority");
  assert(api.decimal("0.000000000000000001")==="0.000000000000000001","precision");
  assert(api.decimal("1.23456e3")==="1234.560000000000000000","exponent");
  fails(()=>api.decimal("1e-19"));
  fails(()=>api.decimal("1e20"));
  assert(!api.identity("000000000") && !api.identity("67066G105") && api.identity("67066g104")==="cusip:67066G104","CUSIP");
  fails(()=>api.prepare({...io,sha:()=>"drift"}));
  const counts=[0,0,0,0], total=[0,0,0,0];
  for(const [i,r] of p.reports.entries()){
    const q=i%4;
    assert(r.dated_copy===(q!==1) && r.anchor_only===(q===3),"witness");
    assert(r.holds.length && ["accepted_at","first_public_filed_on","latest_public_update_on",
      "trade_date","position_effective_date"].every(k=>r[k]===null),"clocks");
    counts[q]+=r.rows.length;
    total[q]+=r.source_rows;
    const all=[...r.rows.map(x=>x[7]),...r.reject.map(x=>x[0])].sort((a,b)=>a-b);
    assert(all.length===r.source_rows && all.every((x,k)=>x===k+1),"partition");
    const source=JSON.parse(io.unpack(io.read("CapitalSignal/data/history/normalized/funds/"+r.accession+".json.gz")));
    for(const x of r.rows) {
      const h=source.holdings[x[7]-1];
      assert(h.asset_category==="EC" && h.balance_units==="NS" && Number(x[4])===Number(h.balance)
        && Number(x[5])===Number(h.reported_value_usd) && x[0]==="cusip:"+h.cusip.toUpperCase().trim()
        && x[1]===h.issuer && x[2]==="series:"+source.series_id && x[3]===source.fund_name
        && x[6]===source.accession && x[8]===source.filing_date && x[9]===source.source && x[10]===source.report_date,"tuple");
      const reverse=p.continuity.filter(([owner,id])=>owner===x[2] && id===x[0]);
      assert(reverse.length===1 && reverse[0][2][q].includes(x[7]),"reciprocal");
    }
  }
  assert(total.join()==="599,622,616,623" && counts.join()==="229,237,240,236","denominator");
  assert(p.continuity.length===327 && p.continuity.filter(x=>x[2].every(v=>v.length)).length===148,"coverage");
  assert(p.continuity.reduce((n,x)=>n+x[2].flat().length,0)===942,"reverse count");
  return data;
}

if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_fund_series_scope113.mjs")) {
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/fund_series_scope113.mjs");
  const [root,file,...extra]=process.argv.slice(2);
  if (!root || !file || extra.length) throw Error("ROOT NEW_PRIVATE_OUTPUT");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const result=test(api,io);
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
