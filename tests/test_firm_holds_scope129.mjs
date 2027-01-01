export function test(api,io){
  const body=io.text(io.read("cover")),p=api.prepare(io,body),data=JSON.stringify(p)+"\n";
  const ok=(v,m)=>{if(!v)throw Error(m);};
  function veto(f,message){
    try{f();}catch(e){ok(e.message===message,e.message);return;}
    throw Error("missing "+message);
  }
  ok(io.sha(data)==="bcd865bf5a2c40247c5feaaab45526fb8378bdc2decec08e813361fdd61e75bd","receipt");
  const {minimal:m,stress:s,controls:c,proposal:l}=p;
  ok(m.inputs.ledger_sha256==="b40122e5ec7e18dce0c7745b62a1261cec54ae50aac33a752e27a956b62aefab" &&
    m.excluded===7528 && s.excluded===7528 && p.screen_rejects.length===103 && c.length===98 &&
    m.counts.before===7626 && m.counts.prior_only===7496 && s.counts.intersection===7496 &&
    s.counts.ledger_only===32 && !p.approved && !p.admitted,"union");
  ok(p.covers.map(x=>x.count).join()==="14,14,75,73,79,84" &&
    p.covers.map(x=>x.acceptance_utc.slice(11,19)).join()==="17:29:07,18:41:42,14:42:52,14:43:03,14:43:15,14:43:33" &&
    p.covers.every(x=>x.latest_position_update===null && x.first_public===null && x.trade===null && x.effective===null),"clocks");
  veto(()=>api.covers(io,null,body+" "),"cover provenance");
  const verify=(doc,pin=io.sha(JSON.stringify(doc)+"\n"))=>api.reconcile(io,p.context,p.rows,doc,pin);
  veto(()=>verify(l,"0".repeat(64)),"ledger pin");
  for(const key of ["domain","period","source_sha256","tag","schema_version"])
    veto(()=>verify({...l,[key]:null}),"generation");
  for(const [k,v] of [["published_rows",31],["published_rows",true],["reason","identity_unresolved"],
    ["archive_sha256",p.rows[0].packed],["accession",c[0][6]]])
    veto(()=>verify({...l,filings:[{...l.filings[0],[k]:v}]}),"filing");
  veto(()=>verify({...l,filings:[...l.filings,...l.filings]}),"filing");
  const run=(rows,id=m.review_fingerprint)=>api.survivors(io,p,id,rows);
  run(c);
  veto(()=>run(c,s.review_fingerprint),"review");
  veto(()=>run(c,"firm-review-"+l.tag),"review");
  for(const a of [...p.earlier,...m.audit.filter(x=>x[3]!=="neither").map(x=>x[0])]){
    const t=c[0].slice();t[6]=a;t[7]=999999;
    veto(()=>run([t,...c.slice(1)]),"whole accession");
  }
  const shared=c.filter(x=>x[0]==="cusip:464287200");
  ok(shared.length===2 && shared[0][2]!==shared[1][2],"two reporters");
  veto(()=>run(c.filter(t=>!shared.includes(t))),"survivors");
  veto(()=>run(c.slice().reverse()),"survivors");
  veto(()=>api.protectedReview(io,p,null,null,null,data),"overlay");
  return data;
}

if(typeof process!=="undefined" && process.argv[1]?.endsWith("test_firm_holds_scope129.mjs")){
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_holds_scope129.mjs");
  const [root,roles,cover,out,...args]=process.argv.slice(2);
  if(!out || ![0,4].includes(args.length))throw Error("MAIN ROLE_FILE COMMENT_BODY NEW_OUTPUT [PRIVATE_DIR SCOPE125 PIN SCOPE127]");
  const io={read:p=>readFileSync(p==="cover"?cover:p==="scripts/us_snapshot_roles.json"?roles:join(root,p)),
    sha:x=>createHash("sha256").update(x).digest("hex"),unpack:x=>gunzipSync(x).toString("utf8"),text:x=>x.toString("utf8")};
  const data=test(api,io),p=JSON.parse(data);
  const [dir,file,pin,overlay]=args;
  const result=args.length?JSON.stringify(api.protectedReview(io,p,n=>readFileSync(join(dir,n)),
    readFileSync(file),pin,readFileSync(overlay)))+"\n":data;
  writeFileSync(out,result,{flag:"wx",mode:0o600});
  console.log(io.sha(result));
}
