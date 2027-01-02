// Node 22+. Only the pinned source reference is returned from the tests.
export function test(api,io){
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  const ok=(v,m)=>{if(!v)throw Error(m);};
  function veto(fn,m){
    try{fn();}catch(e){ok(e.message===m,e.message);return;}
    throw Error("missing "+m);
  }
  ok(io.sha(data)==="b068c774703a3d894c0f3195e3b2e447af929231fe750428a3f5c21042180ac7" && !p.approved && !p.admitted && !p.physical_checked,"pin");
  const ids=p.groups.map(g=>g.accession),axes=["source","by_security","by_reporter","export"];
  const routes=selected=>Object.fromEntries(axes.map(k=>[k,api.expected(p,selected,k)]));
  const views=routes(ids);
  for(const [i,g] of p.groups.entries()){
    const one=[g.accession];
    api.compare(p,one,routes(one));
    ok(g.rows.length===[14,84][i] && g.raw_filing_sha256===null,"scope");
    for(const x of g.rows){
      const t=x.expected_if_clock_verified;
      ok(t.length===15 && t.slice(11,14).every(v=>v===null) &&
        t[14]===["2026-12-28T18:41:42Z","2026-12-28T14:43:33Z"][i] &&
        x.position_sha256===io.sha(JSON.stringify(t.slice(0,11))),"row");
    }
  }
  api.compare(p,ids,views);
  const a=views.source[0],apple=views.source[18];
  ok(a[2]==="cik:0001670322" && apple[0]==="cusip:037833100" && apple[7]===5 &&
    apple[4]==="47919.000000000000" && apple[5]==="15957935.000000000000","anchors");
  for(const k of axes){
    const probe=rows=>api.compare(p,ids,{...views,[k]:rows});
    veto(()=>probe(views[k].slice(1)),"count");
    for(const g of p.denied)for(let j=1;j<=g.source_rows+1;j++){
      const row=a.slice();row[6]=g.accession;row[7]=j;
      veto(()=>probe([row]),"whole accession");
    }
  }
  for(const [i,value] of [[2,"cik:0001398344"],[3,"unrelated"],[8,"2026-12-27"],[9,apple[9]],
    [10,"2026-06-30"],[11,"USD"],[12,a[8]],[13,a[8]],[14,"2026-12-28T17:29:07Z"]]){
    const bad=a.slice();bad[i]=value;
    veto(()=>api.compare(p,ids,{...views,source:[bad,...views.source.slice(1)]}),i<11?"physical":"disclosure");
  }
  veto(()=>api.expected(p,[],"source"),"selection");
  veto(()=>api.expected(p,[ids[0],ids[0]],"source"),"selection");
  veto(()=>api.expected(p,[p.denied[0].accession],"source"),"selection");

  // Fixture-only pins and audit. Never emitted, staged or counted as evidence.
  const pins={parent:io.sha("test parent"),review_id:"firm-review-"+io.sha("test review"),
    evidence:io.sha("test evidence"),candidate:io.sha("test candidate"),
    raw:Object.fromEntries(ids.map(id=>[id,io.sha("fixture "+id)]))};
  const c={as_of:p.as_of,position_context_mismatches:{},position_gap_accessions:[],
    effective_position_signatures:p.groups.map(g=>[g.accession,g.signature,g.signature])};
  for(const reason of ["position_period_mismatch","reporter_display_mismatch"]){
    c.position_context_mismatches[ids[0]]=[reason];
    veto(()=>api.context(p,ids,c),"context hold");
    api.context(p,[ids[1]],c);
  }
  delete c.position_context_mismatches[ids[0]];
  veto(()=>api.context(p,ids,{...c,position_context_mismatches:null}),"context missing");
  veto(()=>api.context(p,ids,{...c,position_gap_accessions:[ids[1]]}),"ordinal hold");
  const ledger={schema_version:1,domain:p.domain,as_of:p.as_of,source_sha256:pins.parent,
    source_review_id:pins.review_id,review_evidence_sha256:pins.evidence,
    rows:p.groups.flatMap(g=>g.rows.map(x=>({accession:g.accession,source_row:x.source_row,
      position_sha256:x.position_sha256,normalized_archive_sha256:g.normalized_archive_sha256,
      raw_filing_sha256:pins.raw[g.accession],sec_accepted_at:x.expected_if_clock_verified[14]})))};
  const first=ledger.rows[0];
  for(const [change,m] of [[{sec_accepted_at:null},"clock"],[{first_public_filed_on:a[8]},"clock"],
    [{position_sha256:io.sha(JSON.stringify(a.slice(0,11))+"\n")},"position"],
    [{source_row:2},"position"],[{raw_filing_sha256:pins.parent},"position"]]){
    veto(()=>api.checkLedger(p,ids,{...ledger,rows:[{...first,...change},...ledger.rows.slice(1)]},pins),m);
  }
  veto(()=>api.checkLedger(p,ids,{...ledger,rows:ledger.rows.slice(1)},pins),"partial");
  const audit={domain:"firm",tag:p.tag,period:p.period,production_approved:false,published_rows:3436050,
    review_sha256:pins.parent,review_id:pins.review_id,archive_census:c,
    review_inputs:{schema_version:1,generation:["firm",p.tag,p.period,"6a4ac0ec1d88e1959d266da63dc0fb63c616c9083253d005cea992b2eb112fd6"],
      candidate_sha256:pins.candidate,role_sha256:"54a1063f7ff199fbf190708880b89f7e177966e3baf23dc727a81701035d35ff"}};
  const bundle={ids,pins,audit:JSON.stringify(audit),ledger:JSON.stringify(ledger),views:JSON.stringify(views)};
  for(const k of ["audit","ledger","views"])pins[k]=io.sha(bundle[k]);
  const result=api.verifyPrivate(io,p,bundle);
  ok(result.rows===98 && !result.approved && !result.admitted,"private comparator");
  veto(()=>api.verifyPrivate(io,p,{...bundle,views:"[]"}),"receipt");
  return data;
}

if(typeof process!=="undefined" && process.argv[1]?.endsWith("test_firm_disclosure_scope132.mjs")){
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_disclosure_scope132.mjs");
  const [root,lead,witness,out,...args]=process.argv.slice(2);
  if(!out || ![0,2].includes(args.length))throw Error("MAIN HEAD757 COMMENT_DIR NEW_OUTPUT [PRIVATE_DIR PIN_INPUTS]");
  const io={read:k=>readFileSync(k.startsWith("w")?join(witness,k.slice(1)+".txt"):
    join(k.startsWith("scripts/")?lead:root,k)),
    sha:x=>createHash("sha256").update(x).digest("hex"),unpack:b=>gunzipSync(b).toString("utf8"),text:b=>b.toString("utf8")};
  let data=test(api,io);
  if(args.length){
    const read=k=>readFileSync(join(args[0],k+".json"));
    const input=read("inputs");
    if(io.sha(input)!==args[1])throw Error("private pins");
    const {ids,pins}=JSON.parse(io.text(input));
    data=JSON.stringify(api.verifyPrivate(io,JSON.parse(data),{ids,pins,audit:read("audit"),
      ledger:read("ledger"),views:read("views")}))+"\n";
  }
  writeFileSync(out,data,{flag:"wx",mode:0o600});
  console.log(io.sha(data));
}
