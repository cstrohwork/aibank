// Node 22+. No fetches. Run from the isolated control branch.
export function test(api,io){
  const ok=(x,msg)=>{if(!x)throw Error(msg);};
  function rejects(run,msg){
    try{run();}catch(e){ok(e.message===msg,e.message);return;}
    throw Error("accepted "+msg);
  }
  const p=api.prepare(io),data=JSON.stringify(p)+"\n";
  ok(io.sha(data)==="2313d108f02c05242b5c713da3e2df701a87a7a016e05548da43ab4d11240393","receipt");
  ok(p.ledger.length===21 && !p.approved && p.admitted===0 && !p.host_checked &&
    !p.physical_checked && p.ledger.every(x=>!x.first_public && !x.latest_position_update &&
    !x.trade_date && !x.effective_date && !x.raw_verified && !x.revision_complete),"no grants");
  const {controls,denied,rejected}=p;
  ok(denied.length===7496+32 && controls.length===98 && rejected.length===103 &&
    p.reasons.ineligible_instrument===102 && p.reasons.ineligible_quantity_or_value===1,"screen");
  const probe=api.compileProbes(p),titles=p.classes.slice(-98).map(x=>x[2]);
  ok(probe(controls,titles) && probe(controls.slice().reverse(),titles.slice().reverse()),"control");
  rejects(()=>probe([],[]),"missing control");
  rejects(()=>probe(controls.slice(1),titles.slice(1)),"missing control");
  rejects(()=>probe([...controls,controls[0]],[...titles,titles[0]]),"control mismatch");
  rejects(()=>probe(controls,["",...titles.slice(1)]),"class mismatch");
  for(const i of [0,1,2,3,4,5,6,7,8,9,10]){
    const t=controls[0].slice();
    t[i]=i===7?0:t[i]+" ";
    rejects(()=>probe([t,...controls.slice(1)],titles),"control mismatch");
  }
  for(const t of denied)rejects(()=>probe([t],[""]),"whole accession");
  for(const [a,n] of rejected)rejects(()=>probe([[,,,,,,a,n]],[""]),"whole accession");
  for(const x of p.ledger){
    const selected=(x.disposition==="positive_control_only"?controls:denied).filter(t=>t[6]===x.accession);
    const all=selected.map(t=>t[7]).concat(rejected.filter(t=>t[0]===x.accession).map(t=>t[1]));
    ok(all.length===x.source_rows && all.sort((a,b)=>a-b).every((n,j)=>n===j+1),"ordinal gap");
    const raw=selected.slice().sort((a,b)=>a[0]<b[0]?-1:a[0]>b[0]?1:a[7]-b[7]);
    const sha=io.sha(raw.map(t=>JSON.stringify(t)+"\n").join(""));
    const entry=[x.accession,selected[0][2],selected[0][8],selected[0][9],selected.length,sha];
    api.match(x,entry);
    rejects(()=>api.match(x,entry.slice(0,5)),"pre-exclusion mismatch");
    if(x.disposition!=="positive_control_only"){
      const t=controls[0].slice();
      t[6]=x.accession;t[7]=x.source_rows+1;
      rejects(()=>probe([t],titles.slice(0,1)),"whole accession");
    }
  }
  const hits=p.overlap.flatMap(x=>x[2]);
  ok(p.overlap.length===94 && new Set(p.overlap.map(x=>x[0])).size===93 &&
    hits.length===763 && new Set(hits).size===752 && new Set(hits.map(x=>x.split("/")[0])).size===19,"overlap");
  const shared=p.overlap.filter(x=>x[0]==="cusip:464287200");
  ok(shared.length===2 && shared.every(x=>x[2].length===11 &&
    x[2].includes("0001848237-26-000014/15")),"shared security");
  const d=JSON.parse(io.text(io.read("CapitalSignal/data/13f/0001021944-2026-09-30.json")));
  rejects(()=>api.compareMirror(d,{...d,source_filings:[]}),"mirror revision");
  rejects(()=>api.compareMirror(d,{...d,amendment_review_required:true}),"mirror revision");
  rejects(()=>api.bind(p,{pre_exclusion:[],quarantine:p.ledger[18].accession,
    approved:false,admitted:0}),"population");
  return data;
}
if(typeof process!=="undefined" && process.argv[1]?.endsWith("test_firm_role_scope126.mjs")){
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_role_scope126.mjs");
  const [main,source,roles,output,prior,...extra]=process.argv.slice(2);
  if(!output || extra.length)throw Error("MAIN SOURCE ROLE_FILE NEW_PRIVATE_OUTPUT [SCOPE125_RECEIPT]");
  const io={read:p=>readFileSync(p==="scripts/us_snapshot_roles.json"?roles:
      join(p.endsWith("/manifest.json")?main:source,p)),
    sha:x=>createHash("sha256").update(x).digest("hex"),
    unpack:x=>gunzipSync(x).toString("utf8"),text:x=>x.toString("utf8")};
  const data=test(api,io);
  if(prior)console.log(api.bind(JSON.parse(data),JSON.parse(readFileSync(prior,"utf8")).physical));
  writeFileSync(output,data,{mode:0o600,flag:"wx"});
  console.log(io.sha(data));
}
