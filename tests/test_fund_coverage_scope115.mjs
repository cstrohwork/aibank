// Node 22+ / pinned main checkout / new private file. No external calls.
export function test(api,io){
  const assert=(ok,msg)=>{if(!ok) throw Error(msg);};
  const throws=(fn,msg)=>{
    try {fn();} catch(e){if(e.message===msg)return;throw e;}
    throw Error("expected "+msg);
  };
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  assert(io.sha(data)==="33767a68887dc31f01e204c4526ff27ca09c26fa980ea6e384a3974aa011464d","receipt");
  assert(!p.exportable && !p.admitted && p.domain==="fund" && p.reports.length===10,"scope");
  throws(()=>api.prepare({...io,sha:()=>"drift"}),"gzip pin");
  for(const [i,r] of p.reports.entries()){
    const size=[1102,1109,1109,1038,1003,768,934,934,957,927][i];
    assert(size===r.source_rows && r.rows.length===[7,7,7,1,1,0,0,0,0,0][i],"positions");
    assert(r.signs.negative.length===[6,7,7,4,6,68,89,89,67,88][i] &&
      r.signs.zero.length===[0,0,0,0,0,0,2,2,16,0][i],"signed values");
    const hasCount=[0,1,4].includes(i%5);
    assert(r.position_coverage===(hasCount?"parsed_supported_positions":null) &&
      r.reported_position_count===(hasCount?size:null) && !!r.companion===(i%5!==1),"coverage carry");
    assert([r.accepted_at,r.first_public_filed_on,r.latest_public_update_on,r.trade_date,
      r.position_effective_date].every(d=>d===null),"date inference");
    const missing=r.reject.filter(x=>x[1]==="unresolved_security_identifier").length;
    assert(missing===[22,23,23,5,10,351,470,470,406,365][i] &&
      missing+r.reject.filter(x=>x[1]==="ineligible_instrument").length===r.reject.length,"rejections");
    const ordinals=[...r.rows.map(x=>x[7]),...r.reject.map(x=>x[0])].sort((a,b)=>a-b);
    assert(ordinals.length===size && ordinals.every((v,j)=>v===j+1),"partition");
    assert(Object.values(r.bySecurity).flat().length===r.rows.length,"reverse");
    for(const row of r.rows){
      const [id,issuer,reporter,name,q,v,a,n,day,url,end]=row;
      assert(row.length===11 && issuer && reporter===r.reporter && name===r.name &&
        a===r.accession && url===r.source && end===r.portfolio_date && day===r.official_filed_on &&
        Number(q)>0 && Number(v)>=0 && r.bySecurity[id].includes(n),"row");
    }
  }
  for(const [i,c] of p.coverage.entries()){
    const [dec,orig,replace,jun,sep]=p.reports.slice(i*5,i*5+5);
    const at=day=>api.asOf(p.reports,c.reporter,orig.portfolio_date,day);
    assert(c.periods.map(x=>x.observed).join()===[dec,replace,jun,sep].map(x=>x.accession).join(),"four dates");
    assert(at("2026-05-19")===null && at("2026-05-20")===orig.accession &&
      at("2026-08-26")===orig.accession && at("2026-08-27")===replace.accession &&
      api.asOf(p.reports,c.reporter,jun.portfolio_date,"2026-08-20")===jun.accession,"revision boundary");
    throws(()=>at("2026-02-30"),"invalid observation date");
    throws(()=>api.asOf([orig,replace,replace],c.reporter,orig.portfolio_date,"2026-08-27"),"ambiguous revision");
  }
  const [a,b]=p.revisions;
  assert(!a.ordinalChanges.length && a.events.length===7 && a.events.every(e=>e.state==="unchanged" &&
    e.prior.length===1 && e.current.length===1 && e.latest_public_update_on===null),"unchanged");
  assert(!b.events.length && b.ordinalChanges.map(e=>e.ordinal).join()==="17,18,19,26,34,35" &&
    b.ordinalChanges.every((e,j)=>e.state==="identity_or_role_hold" && e.fields.join()==="asset_category" &&
      e.values[0].join()==="asset_category,"+(j<3?"DE":"DFE")+",DIR"),"attribution");
  const first=JSON.parse(io.unpack(io.read("CapitalSignal/data/history/normalized/funds/"+a.prior+".json.gz"))).holdings[131];
  assert(api.compare(first,null).state==="unresolved" &&
    api.compare(first,{...first,currency_code:"change"}).state==="identity_or_role_hold" &&
    api.compare(first,{...first,extra:"change"}).state==="unclassified_hold" &&
    api.compare(first,{...first,balance:"0"}).state==="amended","fail closed");
  return data;
}

if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_fund_coverage_scope115.mjs")) {
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/fund_coverage_scope115.mjs");
  const [root,file,...extra]=process.argv.slice(2);
  if (!root || !file || extra.length) throw Error("ROOT NEW_PRIVATE_OUTPUT");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const result=test(api,io);
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
