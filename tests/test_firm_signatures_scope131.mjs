// Node 22+. Source replay and deliberately damaged inputs, never release proof.
export function test(api,io){
  const p=api.prepare(io),data=JSON.stringify(p)+"\n",rs=p.ledger;
  const ok=(x,m)=>{if(!x)throw Error(m);};
  function veto(fn,m){
    try{fn();}catch(e){ok(e.message===m,e.message);return;}
    throw Error("missing "+m);
  }
  ok(io.sha(data)==="1a3c9f5ceddb43824606ced9218b7426c98e7c18ed494fc5c7ca1d6065747d5a" && !p.approved && !p.admitted,"receipt");
  ok(rs.map(x=>x.signature[0]).join()==="1785,806,69,93,14,84,32","denominator");
  for(const x of rs){
    const lines=x.rows.map(t=>JSON.stringify([t[7],t[0],t[1],BigInt(t[4].split(".")[0]).toString(),
      BigInt(t[5].split(".")[0]).toString()])+"\n").join("");
    ok(io.sha(lines)===x.signature[1] && x.context.length===x.rows.length &&
      x.context.every((c,j)=>c[0]===j+1 && c[1]===x.classes[j] && c[4]===null && c[5]===null) &&
      !x.role_verified && !x.physical_verified && !x.raw_verified && !x.trade_date && !x.effective_date &&
      !x.first_public && !x.latest_position_update,"lineage");
  }
  ok(rs[2].repeated[0].join()==="cusip:65290E101,17,18" && rs[2].class_review.join()==="17,18" &&
    rs[2].context[16][1]!==rs[2].context[17][1] &&
    rs.filter(x=>x.repeated.length || x.class_review.length).length===1,"role ambiguity");
  const rows=rs.flatMap(x=>x.rows);
  const matches=api.compare(io,p,rows);
  ok(matches.flatMap(x=>x.reasons).join()==="superseded","source");
  const missing=api.compare(io,p,rows.slice(1));
  ok(missing[0].reasons.includes("source_position_mismatch") &&
    missing[1].reasons.join()==="incomplete_additive_baseline" && !missing[3].reasons.length,"cascade");
  const novant=rs[4],last=novant.rows.at(-1),sig=a=>api.signature(io,novant.accession,a)[1];
  ok(sig(novant.rows.slice(1))!==novant.signature[1],"partial");
  for(const [i,value] of [[7,15],[0,rs[5].rows[0][0]],[1,last[1]+" "],[4,last[4]+"1"],[5,last[5]+"1"]]){
    const altered=last.slice();altered[i]=value;
    ok(sig([...novant.rows.slice(0,-1),altered])!==novant.signature[1],"equal count");
  }
  veto(()=>sig([...novant.rows,last]),"ordinal");
  veto(()=>sig([rs[5].rows[0]]),"ordinal");
  for(const value of ["1e5","-1","NaN",123]){
    const x=last.slice();x[5]=value;veto(()=>sig([x]),"amount");
  }
  const positive=rs.slice(4,6).flatMap(r=>r.rows);
  const views=Object.fromEntries(Object.keys(p.hashes).map(k=>[k,api.sorted(positive,k)]));
  api.deny(io,p,views);
  for(const k of Object.keys(views)){
    const probe=x=>api.deny(io,p,{...views,[k]:x});
    veto(()=>probe(views[k].slice(1)),"control membership");
    for(const r of rs.filter(x=>p.blocked.includes(x.accession))){
      const extra=r.rows[0].slice();extra[7]=999999;
      veto(()=>probe([extra]),"whole accession leak");
      for(const t of r.rows)veto(()=>probe([t]),"whole accession leak");
    }
  }
  // In-memory report shape exercises the adapter only. Never written or counted as physical.
  const candidate=io.sha("fixture");
  const sample={domain:"firm",tag:p.tag,period:p.period,published_rows:p.published_rows,production_approved:false,
    review_inputs:{schema_version:1,generation:["firm",p.tag,p.period,p.parquet],role_sha256:p.rolePin,candidate_sha256:candidate},
    archive_census:{as_of:p.as_of,position_gap_accessions:[],effective_position_signatures:rs.filter((_,i)=>i!==2)
      .map(r=>[r.accession,r.signature,r.signature]).sort((a,b)=>a[0].localeCompare(b[0]))}};
  function inspect(pin=candidate){
    const raw=JSON.stringify(sample);
    return api.inspect(io,p,raw,io.sha(raw),pin);
  }
  ok(inspect().results[2].reasons.includes("no_effective_comparison") && !inspect().approved,"omission");
  veto(()=>inspect(io.sha("wrong")),"binding");
  const census=sample.archive_census;
  const first=census.effective_position_signatures[0];
  first[2]=null;
  veto(()=>inspect(),"gap census");
  census.position_gap_accessions=[first[0]];
  ok(inspect().results[1].reasons.includes("baseline_review"),"dependency");
  census.effective_position_signatures.push(first);
  veto(()=>inspect(),"census");
  return data;
}

if(typeof process!=="undefined" && process.argv[1]?.endsWith("test_firm_signatures_scope131.mjs")){
  const {readFileSync,writeFileSync}=await import("node:fs");
  const {join}=await import("node:path");
  const {createHash}=await import("node:crypto");
  const {gunzipSync}=await import("node:zlib");
  const api=await import("../scripts/firm_signatures_scope131.mjs");
  const [root,lead,witness,out,...args]=process.argv.slice(2);
  if(!out || ![0,3].includes(args.length))
    throw Error("MAIN HEAD757 COMMENT_DIR NEW_OUTPUT [AUDIT_JSON AUDIT_PIN CANDIDATE_PIN]");
  const io={read:k=>readFileSync(k.startsWith("w")?join(witness,k.slice(1)+".txt"):
    join(k.startsWith("scripts/")?lead:root,k)),
    sha:x=>createHash("sha256").update(x).digest("hex"),unpack:b=>gunzipSync(b).toString("utf8"),text:b=>b.toString("utf8")};
  const data=test(api,io);
  const output=args.length?JSON.stringify(api.inspect(io,JSON.parse(data),readFileSync(args[0]),args[1],args[2]))+"\n":data;
  writeFileSync(out,output,{flag:"wx",mode:0o600});
  console.log(io.sha(output));
}
