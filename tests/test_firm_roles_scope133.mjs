export function test(api,io){
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  const check=(v,m)=>{if(!v)throw Error(m);};
  function veto(fn,m){
    try{fn();}catch(e){check(e.message===m,e.message);return;}
    throw Error("missing "+m);
  }
  check(io.sha(data)==="b520c7d72f73e59673760e5b9d1967e7ebb122d23dcc83e6924e54c9b6c48024" && !p.approved && !p.admitted && !p.archive_checked,"receipt");
  const base=api.disclosure(io),ids=base.groups.map(x=>x.accession);
  const selected=p.ledger.filter(x=>ids.includes(x.accession)),outside=p.ledger.filter(x=>!ids.includes(x.accession));
  const rows=selected.flatMap(x=>x.rows);
  check(selected.map(x=>x.rows.length).join()==="14,84" && outside.flatMap(x=>x.rows).length===241 &&
    p.denied.length===9 && new Set(p.denied).size===9,"scope");
  check(rows.every(x=>x.investment_discretion_cited==="SOLE" && x.other_manager_cited==="" &&
    x.figi===null && !x.first_public && !x.latest_position_update && !x.effective_date && !x.trade_date),"sources");
  check(selected[0].rows.every(x=>x.voting_authority_cited==="SOLE" && x.figi_status==="unverified") &&
    selected[1].rows.every(x=>x.voting_authority_cited==="NONE" &&
      x.figi_status==="reported_missing_from_normalization") &&
    outside.every(x=>x.rows.every(y=>y.voting_authority_cited===null)),"role isolation");
  check(p.ledger.map(x=>x.acceptance_cited_et.slice(11,19)).join()===
    "12:29:07,13:41:42,09:42:52,09:43:03,09:43:15,09:43:33","clocks");
  const axes=["source","by_security","by_reporter","export"];
  const views=Object.fromEntries(axes.map(k=>[k,api.expected(base,ids,k)]));
  api.routes(p,base,ids,views);
  for(const k of axes){
    const probe=t=>api.routes(p,base,ids,{...views,[k]:[t,...views[k].slice(1)]});
    for(const f of outside)for(const row of f.rows){
      const t=views[k][0].slice();t[6]=f.accession;t[7]=row.ordinal;
      veto(()=>probe(t),"denied");
    }
    for(const id of p.denied){
      const t=views[k][0].slice();t[6]=id;t[7]=999999;
      veto(()=>probe(t),"denied");
    }
    const wrong=views[k][0].slice();wrong[14]="2026-12-28T14:43:15Z";
    veto(()=>probe(wrong),"disclosure");
  }
  veto(()=>api.prepare({...io,read:k=>k==="w8297246486"?"":io.read(k)}),"citation");
  // Exercise archive exceptions without manufacturing raw data or digests.
  const empty=api.census(p,[]).reporters;
  check(empty.map(x=>x.exceptions.length).join()==="2,4","omissions");
  const unknown=["0000000000-26-000001",{form:"13F-HR/A",cik:"0001670322",filing_date:"2026-12-31"}];
  const extra=api.census(p,[unknown]).reporters;
  check(extra[0].exceptions[0][3]==="revision_review" && extra[1].exceptions.length===4,"unexpected amendment");
  veto(()=>api.census(p,[unknown,unknown]),"duplicate");
  veto(()=>api.census(p,[[ids[0],unknown[1]]]),"metadata");
  return data;
}

if(typeof process!=="undefined" && process.argv[1]?.endsWith("test_firm_roles_scope133.mjs")){
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_roles_scope133.mjs");
  const [root,lead,witness,out,...args]=process.argv.slice(2);
  if(!out || args.length>1 || args.length===1 && args[0]!=="--archive")
    throw Error("MAIN HEAD757 COMMENT_DIR NEW_OUTPUT [--archive]");
  const io={read:k=>readFileSync(k.startsWith("w")?join(witness,k.slice(1)+".txt"):
    join(k.startsWith("scripts/")?lead:root,k)),
    sha:x=>createHash("sha256").update(x).digest("hex"),unpack:b=>gunzipSync(b).toString("utf8"),text:b=>b.toString("utf8")};
  let data=test(api,io);
  if(args.length){
    const p=JSON.parse(data),raw=io.read("CapitalSignal/data/history/archive_state.json.gz");
    const git=createHash("sha1").update("blob "+raw.length+"\0").update(raw).digest("hex");
    if(git!==p.archiveBlob || raw.length!==18431681)throw Error("archive drift");
    const entries=Object.entries(JSON.parse(io.unpack(raw)));
    const archived=entries.filter(([,x])=>x.status==="archived").length;
    if(archived!==205550)throw Error("archive denominator");
    data=JSON.stringify({main:p.main,git,packed:io.sha(raw),archived,source:io.sha(data),
      ...api.census(p,entries)})+"\n";
  }
  writeFileSync(out,data,{flag:"wx",mode:0o600});
  console.log(io.sha(data));
}
