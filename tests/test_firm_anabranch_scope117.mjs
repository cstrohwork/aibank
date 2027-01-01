// Private offline Node 22+ replay. See the corresponding script.
export function test(api,io){
  const check=(ok,why)=>{if(!ok)throw Error(why);};
  const fails=(fn,why)=>{
    try{fn();}catch(e){if(e.message===why)return;throw e;}
    throw Error("expected "+why);
  };
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  check(io.sha(data)==="fc42bbf99934a5dd1b545559dc67caf29da465724ac1203359245e8e6cee97aa","receipt");
  check(p.domain==="firm" && !p.exportable && p.admitted===0 && p.reports.length===5,"scope");
  check(p.counts.flat().join()==="249635,1,248469,2,216105,1,118750,1","catalogue");
  for(const [i,r] of p.reports.entries()){
    const size=i===4?7:5;
    check(r.source_rows===size && r.rows.length===size && !r.reject.length &&
      !r.archive.member_verified && Object.keys(r.reverse).length===size,"partition");
    check(!!r.accepted===(i===1||i===2),"acceptance scope");
    for(const [j,row] of r.rows.entries()){
      const [id,issuer,reporter,name,q,v,a,n,day,url,end]=row;
      check(row.length===11 && issuer && reporter===p.reporter && name==="Anabranch Capital Management, LP" &&
        Number(q)>0 && Number(v)>=0 && n===j+1 && a===r.accession && day===r.official_filed_on &&
        url===r.source && end===r.portfolio_date && r.reverse[id].join()===String(n),"reciprocal");
    }
    fails(()=>api.checkMember(r,new Uint8Array(r.archive.record.raw_bytes),io),"member digest");
  }
  const [,x,y]=p.reports,period="2026-03-31",at=d=>api.known([...p.reports].reverse(),period,d);
  check(x.accepted.epoch_us==="1778846783000000" && y.accepted.epoch_us==="1778855283000000","source clocks");
  check(at("2026-05-14")===null && at("2026-05-15")===y.accession && p.as_of_may15===y.accession,"day selection");
  fails(()=>at("2026-02-30"),"invalid cutoff");
  fails(()=>api.known(p.reports,"2026-09-30","2026-11-16"),"missing acceptance");
  fails(()=>api.known([x,{...y,accepted:x.accepted}],period,"2026-05-15"),"ambiguous order");
  fails(()=>api.known([{...x,accepted:null},y],period,"2026-05-15"),"missing acceptance");
  fails(()=>api.clock(x.accepted.header,y.accepted.utc),"clock");
  fails(()=>api.clock("20261101013000","2026-11-01T05:30:00Z"),"clock");
  const changes=p.changes;
  check(changes.length===6 && changes.filter(c=>c.state==="unchanged").length===4 &&
    changes.every(c=>c.initial_public_filing_date===null && c.first_public_filing_date===null &&
      c.last_position_update_filing_date===null && c.position_effective_date===null && c.trade_date===null),"lineage");
  const old=changes.find(c=>c.id==="cusip:40171VAC4"),now=changes.find(c=>c.id==="cusip:40171V100");
  check(old.state==="removed" && !old.current && old.prior[1]===2 && now.state==="new" &&
    !now.prior && now.current[1]===2 && x.rows[1][4]===y.rows[1][4] && x.rows[1][5]===y.rows[1][5] &&
    x.classes[1][1].startsWith("NOTE") && y.classes[1][1]==="COM","same amounts, different instrument");
  const changed={...y,rows:y.rows.map(row=>row.slice()),classes:y.classes.map(row=>row.slice())};
  changed.rows[0][4]="1.000000000000";
  check(api.events(x,changed)[0].state==="amended","amount");
  changed.classes[0][1]="COM";
  check(api.events(x,changed)[0].state==="identity_hold","class precedence");
  fails(()=>api.events(x,{...y,rows:[...y.rows,y.rows[0]]}),"ambiguous security");
  return data;
}

if (typeof process !== "undefined" && process.argv[1]?.endsWith("test_firm_anabranch_scope117.mjs")) {
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_anabranch_scope117.mjs");
  const [root,file,...extra]=process.argv.slice(2);
  if (!root || !file || extra.length) throw Error("ROOT NEW_PRIVATE_OUTPUT");
  const io={read:p=>readFileSync(join(root,p)),text:x=>x.toString("utf8"),
    unpack:x=>gunzipSync(x).toString("utf8"),sha:x=>createHash("sha256").update(x).digest("hex")};
  const result=test(api,io);
  writeFileSync(file,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
