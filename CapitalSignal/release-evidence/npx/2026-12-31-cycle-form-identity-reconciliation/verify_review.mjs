// Read-only SQLite physical table-record verifier for one immutable N-PX review database.
// No external services or SQLite engine; not a general SQLite integrity checker.
// Input: exact manifest, connector base64 part objects with Git SHA, prior receipt.
function need(x,m){if(!x)throw Error(m)}

function concat(xs){const b=new Uint8Array(xs.reduce((a,x)=>a+x.length,0));let off=0;for(const x of xs){b.set(x,off);off+=x.length}return b}

function utf8(s){return Uint8Array.from([...unescape(encodeURIComponent(s))].map(c=>c.charCodeAt(0)))}

function decode(b){let x="";for(let i=0;i<b.length;i+=16384)x+=String.fromCharCode(...b.subarray(i,i+16384));return decodeURIComponent(escape(x))}

function digest(b,mode="sha256"){
 const len=b.length,pad=new Uint8Array((Math.ceil((len+9)/64))*64);pad.set(b);pad[len]=128;const dv=new DataView(pad.buffer);dv.setUint32(pad.length-8,Math.floor(len/0x20000000));dv.setUint32(pad.length-4,(len*8)>>>0);
 const rot=(x,n)=>(x>>>n)|(x<<(32-n)),left=(x,n)=>(x<<n)|(x>>>(32-n));
 let h=mode==="sha1"?[0x67452301,0xefcdab89,0x98badcfe,0x10325476,0xc3d2e1f0]:[0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19];
 const K=[0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2];
 const w=new Uint32Array(80);
 for(let off=0;off<pad.length;off+=64){for(let i=0;i<16;i++)w[i]=dv.getUint32(off+i*4);
 if(mode==="sha1"){for(let i=16;i<80;i++)w[i]=left(w[i-3]^w[i-8]^w[i-14]^w[i-16],1);
 let [a,b,c,d,e]=h;
 for(let i=0;i<80;i++){const [f,k]=i<20?[(b&c)|(~b&d),0x5a827999]:i<40?[b^c^d,0x6ed9eba1]:i<60?[(b&c)|(b&d)|(c&d),0x8f1bbcdc]:[b^c^d,0xca62c1d6];let t=(left(a,5)+f+e+k+w[i])>>>0;e=d;d=c;c=left(b,30);b=a;a=t}h=h.map((x,i)=>(x+[a,b,c,d,e][i])>>>0);
 } else{for(let i=16;i<64;i++){let a=w[i-15],b=w[i-2];w[i]=(w[i-16]+(rot(a,7)^rot(a,18)^(a>>>3))+w[i-7]+(rot(b,17)^rot(b,19)^(b>>>10)))>>>0}
 let [a,b,c,d,e,f,g,z]=h;
 for(let i=0;i<64;i++){let t1=(z+(rot(e,6)^rot(e,11)^rot(e,25))+((e&f)^(~e&g))+K[i]+w[i])>>>0,t2=((rot(a,2)^rot(a,13)^rot(a,22))+((a&b)^(a&c)^(b&c)))>>>0;z=g;g=f;f=e;e=(d+t1)>>>0;d=c;c=b;b=a;a=(t1+t2)>>>0}h=h.map((x,i)=>(x+[a,b,c,d,e,f,g,z][i])>>>0)}
 }return h.map(x=>x.toString(16).padStart(8,"0")).join("")
}

function gitsha(b){return digest(concat([utf8("blob "+b.length+"\0"),b]),"sha1")}

function inflateGzip(g,expectedSize){
 need(g[0]===31&&g[1]===139&&g[2]===8,"gzip");let flag=g[3],p=10;
 if(flag&4){p+=2+g[p]+256*g[p+1]}if(flag&8)while(g[p++]!==0){}if(flag&16)while(g[p++]!==0){}if(flag&2)p+=2;
 need(!(flag&224),"gzip flags");let bit=p*8,end=(g.length-8)*8;
 const read=n=>{need(bit+n<=end,"deflate end");let a=0;for(let j=0;j<n;j++,bit++)a|=((g[bit>>3]>>(bit&7))&1)<<j;return a};
 function tree(lens){const cnt=new Array(16).fill(0),next=new Array(16).fill(0),maps=Array.from({length:16},()=>new Map());for(const l of lens){need(l>=0&&l<=15,"huff len");if(l)cnt[l]++}let c=0;for(let i=1;i<=15;i++){c=(c+cnt[i-1])<<1;next[i]=c;need(c+cnt[i]<=1<<i,"oversubscribed")}lens.forEach((l,i)=>{if(l)maps[l].set(next[l]++,i)});return ()=>{let code=0;for(let l=1;l<=15;l++){code=(code<<1)|read(1);if(maps[l].has(code))return maps[l].get(code)}throw Error("huffman decode")}}
 const lb=[3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258],le=[0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0],db=[1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,1025,1537,2049,3073,4097,6145,8193,12289,16385,24577],de=[0,0,0,0,1,1,2,2,3,3,4,4,5,5,6,6,7,7,8,8,9,9,10,10,11,11,12,12,13,13],order=[16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15];
 let out=new Uint8Array(expectedSize),q=0,final=0;
 const write=x=>{need(q<out.length,"bounded output");out[q++]=x};
 do{final=read(1);const type=read(2);if(type===0){bit=(bit+7)&~7;const n=read(16);need((n^read(16))===65535,"stored len");for(let i=0;i<n;i++)write(read(8));continue}let lit,dist;
 if(type===1){lit=tree(Array.from({length:288},(_,i)=>i<144?8:i<256?9:i<280?7:8));dist=tree(Array(32).fill(5))}
 else if(type===2){const hl=read(5)+257,hd=read(5)+1,hc=read(4)+4,cl=Array(19).fill(0);for(let i=0;i<hc;i++)cl[order[i]]=read(3);const code=tree(cl),lens=[];while(lens.length<hl+hd){let n=code();if(n<16)lens.push(n);else{const v=n===16?lens[lens.length-1]:0,k=n===16?3+read(2):n===17?3+read(3):11+read(7);need(v!==undefined,"repeat");for(let j=0;j<k;j++)lens.push(v)}}need(lens.length===hl+hd,"dynamic len");lit=tree(lens.slice(0,hl));dist=tree(lens.slice(hl))}
 else throw Error("reserved block");
 for(;;){let s=lit();if(s<256)write(s);else if(s===256)break;else{let k=s-257;need(k<lb.length,"length symbol");let n=lb[k]+read(le[k]);let di=dist();need(di<db.length,"distance symbol");let d=db[di]+read(de[di]);need(d<=q,"distance");for(let i=0;i<n;i++)write(out[q-d])}}
 }while(!final);
 need(q===expectedSize&&Math.ceil(bit/8)===g.length-8,"exact gzip length");const dv=new DataView(g.buffer,g.byteOffset,g.byteLength);need(dv.getUint32(g.length-4,true)===q,"ISIZE");
 let crc=-1;const tab=Array.from({length:256},(_,i)=>{let x=i;for(let j=0;j<8;j++)x=(x>>>1)^((x&1)?0xedb88320:0);return x});for(let x of out)crc=(crc>>>8)^tab[(crc^x)&255];need(((~crc)>>>0)===dv.getUint32(g.length-8,true),"gzip CRC32");return out
}

function sqliteTables(db){
 const dv=new DataView(db.buffer,db.byteOffset,db.byteLength), page=dv.getUint16(16)||65536,usable=page-db[20], pages=db.length/page;
 need(decode(db.slice(0,15))==="SQLite format 3"&&db[15]===0&&Number.isInteger(pages)&&dv.getUint32(28)===pages&&dv.getUint32(56)===1,"SQLite header");
 function v(b,p){let x=0;for(let i=0;i<9;i++){need(p+i<b.length,"varint bounds");let k=b[p+i];if(i===8)return [x*256+k,p+9];x=x*128+(k&127);if(k<128)return [x,p+i+1]}throw Error("varint")}
 function record(b){let [header,p]=v(b,0),types=[];need(header<=b.length&&header>=p,"record header");while(p<header){let z=v(b,p);types.push(z[0]);p=z[1]}need(p===header,"header length");let off=header;const vals=types.map(t=>{if(t===0)return null;if(t===8)return 0;if(t===9)return 1;let n=t<7?[0,1,2,3,4,6,8][t]:t===7?8:Math.floor((t-12)/2);need(t!==10&&t!==11&&n>=0&&off+n<=b.length,"serial field");let s=b.subarray(off,off+n);off+=n;if(t<7){let x=s[0]&128?-1:0;for(let z of s)x=x*256+z;need(Number.isSafeInteger(x),"integer precision");return x}if(t===7)return new DataView(s.buffer,s.byteOffset,s.length).getFloat64(0);return t%2?decode(s):s.toHex()});need(off===b.length,"record payload");return vals}
 function readTable(root){let rows=[],seen=new Set(),overflow=new Set();function walk(pg){need(pg>0&&pg<=pages&&!seen.has(pg)&&!overflow.has(pg),"btree page");seen.add(pg);let start=(pg-1)*page,h=start+(pg===1?100:0),type=db[h],n=dv.getUint16(h+3);need(type===5||type===13,"rowid table page type "+type);let cellPtr=h+(type===5?12:8);need(cellPtr+2*n<=start+usable,"pointer bounds");
 for(let j=0;j<n;j++){let cp=start+dv.getUint16(cellPtr+2*j);need(cp>=cellPtr+2*n&&cp<start+usable,"cell ptr");if(type===5){walk(dv.getUint32(cp));continue}
 let [total,k]=v(db,cp),[rid,off]=v(db,k),max=usable-35,min=Math.floor((usable-12)*32/255)-23,local=total<=max?total:min+(total-min)%(usable-4);if(local>max)local=min;need(off+local<=start+usable,"local payload");let chunks=[db.slice(off,off+local)],left=total-local;if(left){let op=dv.getUint32(off+local);while(left){need(op>0&&op<=pages&&!seen.has(op)&&!overflow.has(op),"overflow page");overflow.add(op);let base=(op-1)*page,take=Math.min(left,usable-4);chunks.push(db.slice(base+4,base+4+take));left-=take;op=dv.getUint32(base)}need(op===0,"extra overflow")}rows.push({rid,values:record(concat(chunks))})}
 if(type===5)walk(dv.getUint32(h+8))}
 walk(root);for(let i=1;i<rows.length;i++)need(rows[i-1].rid<rows[i].rid,"rowid order");return {rows:rows.map(x=>x.values),btreePages:seen.size,overflowPages:overflow.size}}
 const schema=readTable(1), tables={};for(const row of schema.rows){if(row[0]==="table")tables[row[1]]=readTable(row[3])}return {pageSize:page,pages,schema:schema.rows,tables}
}

function analyze(parsed){
 const check=(x,m)=>{if(!x)throw Error(m)},roles=parsed.tables,source=roles.source.rows,target=roles.target.rows,held=roles.held_ref.rows,obs=roles.observation.rows;
 const unique=xs=>[...new Set(xs)].sort(),count=(rows,k)=>{const o={};for(const r of rows){let x=k(r);o[x]=(o[x]||0)+1}return Object.fromEntries(Object.entries(o).sort())};
 const bySource=new Map(source.map(r=>[r[0],r])),keys=new Set, targetMap=new Map(target.map(r=>[r[0],r]));check(bySource.size===55&&targetMap.size===24&&held.length===461&&obs.length===2779,"census");
 for(const s of source){check(/^000\d{7}$/.test(s[1])||/^\d{10}$/.test(s[1]),"CIK");check(s[6]===`https://www.sec.gov/Archives/edgar/data/${Number(s[1])}/${s[0]}.txt`&&["N-PX","N-PX/A"].includes(s[2])&&s[3].slice(0,4)==="2026"&&/^\d{4}-\d\d-\d\d$/.test(s[4]),"source/date");check([s[5],s[7],s[8]].every(x=>/^[0-9a-f]{64}$/.test(x)),"source digests")}
 for(const h of held){check(h[11]===null&&h[12]===0&&h[13]===null&&h[14]===null,"held admission or denominator");if(h[2]==="identifier"){check(targetMap.has(h[3])&&h[3]===h[4]&&h[5]===null,"identity hold")}else check(h[2]==="direction"&&h[3]===null,"direction hold")}
 for(const o of obs){const s=bySource.get(o[2]), t=targetMap.get(o[0]);check(s&&t&&o[1]===t[1]&&o[3]>0&&o[3]<=s[10]&&o[9]===s[11]&&o[10]===null&&o[11]===0,"observation lineage");const k=JSON.stringify(o.slice(0,4));check(!keys.has(k),"duplicate observation");keys.add(k); const d=o[4]===o[0]&&o[5]===o[1]?"exact_literal_pair":(o[4]===o[0]&&o[5]&&!([o[1]].includes(o[5])))||(o[5]===o[1]&&o[4]&&o[4]!==o[0])?"literal_discordance":"partial_literal";check(d===o[8]&&(o[4]===o[0]||o[5]===o[1]),"literal disposition")}
 const summary=target.map(t=>{
  const hh=held.filter(x=>x[3]===t[0]),oo=obs.filter(x=>x[0]===t[0]),pp=oo.filter(x=>x[8]==="exact_literal_pair"),primary=pp.filter(x=>bySource.get(x[2])[4]==="2026-06-30"),primaryOriginal=primary.filter(x=>bySource.get(x[2])[2]==="N-PX"),primaryAmend=primary.filter(x=>bySource.get(x[2])[2]==="N-PX/A");
  const cik=rows=>unique(rows.map(x=>bySource.get(x[2])[1]));const origCik=cik(primaryOriginal),amendCik=cik(primaryAmend);const labels=unique(hh.map(x=>x[6])),labelCase=new Set(labels.map(x=>x.toLowerCase()));
  let evidence=oo.filter(x=>x[8]==="literal_discordance").map(x=>({accession:x[2],ordinal:x[3],reported_isin:x[4],reported_cusip:x[5],issuer:x[6],content_sha256:x[7],filer_cik:bySource.get(x[2])[1],form:bySource.get(x[2])[2],cycle:bySource.get(x[2])[4],filed_date:bySource.get(x[2])[3],source_url:bySource.get(x[2])[6],source_sha256:bySource.get(x[2])[5]}));
  check(t[2]===hh.length&&t[3]===null&&t[4]===0,"target count admission");
  return {isin:t[0],held_rows:hh.length,exact_pair_occurrences:pp.length,all_cycle_ciks:cik(pp),default_cycle_pair_occurrences:primary.length,default_cycle_ciks:cik(primary),default_cycle_original_ciks:origCik,default_cycle_amendment_ciks:amendCik,default_cycle_amendment_only_ciks:amendCik.filter(x=>!origCik.includes(x)),default_cycle_original_and_amendment_ciks:amendCik.filter(x=>origCik.includes(x)),other_cycle_ciks:cik(pp.filter(x=>bySource.get(x[2])[4]!=="2026-06-30")),default_cycle_literal_pair_accessions:unique(primary.map(x=>x[2])),held_literal_issuer_labels:labels,peer_default_cycle_exact_label_rows:primary.filter(x=>labels.includes(x[6])).length,peer_default_cycle_casefold_label_rows:primary.filter(x=>x[6]&&labelCase.has(x[6].toLowerCase())).length,conflicts:evidence,canonical_security_id:null,annual_admission:false};
 });
 const sums=(filter)=>({targets:summary.filter(filter).length,held_rows:summary.filter(filter).reduce((a,x)=>a+x.held_rows,0)});
 const grouped={all_cycle_ge2:sums(x=>x.all_cycle_ciks.length>=2),default_cycle_ge2:sums(x=>x.default_cycle_ciks.length>=2),default_cycle_lt2:sums(x=>x.default_cycle_ciks.length<2),default_cycle_original_ge2:sums(x=>x.default_cycle_original_ciks.length>=2),default_cycle_original_lt2:sums(x=>x.default_cycle_original_ciks.length<2),default_cycle_amend_only_cik:sums(x=>x.default_cycle_amendment_only_ciks.length>0),default_cycle_original_amend_overlap:sums(x=>x.default_cycle_original_and_amendment_ciks.length>0),default_cycle_zero_exact_label:sums(x=>x.peer_default_cycle_exact_label_rows===0),default_cycle_zero_casefold_label:sums(x=>x.peer_default_cycle_casefold_label_rows===0),conflict_any_cycle:sums(x=>x.conflicts.length>0),conflict_default_cycle:sums(x=>x.conflicts.some(c=>c.cycle==="2026-06-30"))};
 const sourceGroups=count(source,s=>s[4]+"|"+s[2]),obsGroups=count(obs,o=>bySource.get(o[2])[4]+"|"+bySource.get(o[2])[2]+"|"+o[8]);
 const groups=Object.entries(sourceGroups).map(([key,source_accessions])=>{let ss=source.filter(s=>s[4]+"|"+s[2]===key);return {cycle_form:key,source_accessions,distinct_reported_filer_ciks:unique(ss.map(s=>s[1])).length,as_filed_source_proposal_ordinals:ss.reduce((a,s)=>a+s[10],0),observations:obs.filter(o=>bySource.get(o[2])[4]+"|"+bySource.get(o[2])[2]===key).length}});
 return {scope:"diagnostic-only; accession-level peer context, not independent ultimate parents, amendments unresolved, no effective votes or mapping inferred",cycle_first:"2026-06-30",source_counts_by_cycle_form:sourceGroups,observations_by_cycle_form_disposition:obsGroups,source_groups:groups,grouped,target_summary:summary,held_direction:held.filter(x=>x[2]==="direction").length,canonical_admissions:0,annual_admissions:0}
}

function verify(manifest, parts, priorReceipt) {
  need(parts.length===manifest.parts.length,"part count");
  need(digest(utf8("abc"))==="ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"&&digest(utf8("abc"),"sha1")==="a9993e364706816aba3e25717850c26c9cd0d89d","digest selftest");
  const bytes=parts.map((o,i)=>{const b=Uint8Array.fromBase64(o.content.replace(/\s/g,""));need(b.length===manifest.parts[i].bytes&&digest(b)===manifest.parts[i].sha256&&gitsha(b)===o.sha,"part hash "+i);return b});
  const gz=concat(bytes);need(gz.length===manifest.gzip.bytes&&digest(gz)===manifest.gzip.sha256,"gzip hash");
  const db=inflateGzip(gz,manifest.database.bytes);need(digest(db)===manifest.database.sha256,"database hash");
  const parsed=sqliteTables(db),report=analyze(parsed);
  const obs=parsed.tables.observation.rows,src=new Map(parsed.tables.source.rows.map(x=>[x[0],x]));
  const cmp=(a,b)=>a===b?0:a<b?-1:1;
  const qs={
    target:obs.filter(x=>x[0]==="CA8911605092"&&x[8]==="exact_literal_pair").sort((x,y)=>cmp(x[2],y[2])||x[3]-y[3]).slice(0,100).map(x=>[x[2],x[3],x[8]]),
    filer:obs.filter(x=>src.get(x[2])[1]==="0001091439"&&src.get(x[2])[4]==="2026-06-30").sort((x,y)=>cmp(x[0],y[0])||x[3]-y[3]).slice(0,100).map(x=>[x[0],x[3]]),
    discordance:obs.filter(x=>x[8]==="literal_discordance").sort((x,y)=>cmp(x[0],y[0])||cmp(x[2],y[2])||x[3]-y[3]).map(x=>[x[0],x[2],x[3]])};
  const queryReplicas=Object.fromEntries(Object.entries(qs).map(([k,rows])=>[k,{rows:rows.length,sha256:digest(utf8(JSON.stringify(rows)))}]));
  for(const [k,x] of Object.entries(queryReplicas))need(x.rows===priorReceipt.queries[k].rows&&x.sha256===priorReceipt.queries[k].rows_sha256,"query digest "+k);
  const neg={};for(const [name,mutate] of Object.entries({
    false_disposition:x=>x.tables.observation.rows[0][8]="literal_discordance",
    admit_held:x=>x.tables.held_ref.rows[0][12]=1,
    orphan_observation:x=>x.tables.observation.rows[0][2]="missing",
    bad_cycle:x=>x.tables.source.rows[0][4]="bad",
    fake_eligible:x=>x.tables.held_ref.rows[0][13]="1",
    duplicate_ordinal:x=>x.tables.observation.rows[1]=x.tables.observation.rows[0].slice()
  })){const z=JSON.parse(JSON.stringify(parsed));mutate(z);try{analyze(z);throw Error("accepted "+name)}catch(e){need(!String(e).includes("accepted "),name+" test");neg[name]=String(e)}}
  return {physical:{database_sha256:digest(db),database_bytes:db.length,gzip_sha256:digest(gz),gzip_bytes:gz.length,page_size:parsed.pageSize,pages:parsed.pages,tables:Object.fromEntries(Object.entries(parsed.tables).map(([k,v])=>[k,{rows:v.rows.length,btree_pages:v.btreePages,overflow_pages:v.overflowPages}]))},queryReplicas,negativeMutationChecks:neg,report}
}

export {verify};
