// Candidate-only browser reader. No network except an injected, pinned asset transport.
// Exact row counts for bounded primary or compound queries; missing coverage is never zero.
const enc=new TextEncoder(),dec=new TextDecoder("utf-8",{fatal:true});
const PAGE=100, MAX_ROOT=256001, MAX_INDEX=4e6, MAX_FRAME=8e6,
  MAX_TRANSFER=24e6, MAX_SCAN=10000, MAX_OFFSET=10000, MAX_LIMIT=1000,
  MAX_META_CACHE=4e6, MAX_META_ENTRIES=128;
const fields={security:"security_id",investor:"reporting_investor_id",topic:"category"};
const supported={security:["security","topic","proposals","activism","classifications"],
  investor:["security","investor","topic","proposals","activism","classifications","filings"],topic:["topic","proposals"]};
const coverKeys=["archive_inventory","archived","unarchived","filings","proposals","annual_votes","unattempted_archived","held_error_accessions"];
const fail=(s)=>{throw new Error(s)};
export class ScopeLimit extends Error{}
const integer=(n,min,max)=>{if(!Number.isSafeInteger(n)||n<min||n>max)fail("Invalid bounded descriptor");return n;};
const hex=x=>{if(typeof x!=="string"||!/^[a-f0-9]{64}$/.test(x))fail("Invalid digest");return x;};
export async function digest(bytes){return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),x=>x.toString(16).padStart(2,"0")).join("")}
const parse=bytes=>JSON.parse(dec.decode(bytes));
const bucket=async value=>(await digest(enc.encode(JSON.stringify(value)))).slice(0,2);
const periodOK=s=>typeof s==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&!Number.isNaN(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s;
function cusip(s){
  if(!/^cusip:[0-9A-Z*@#]{8}[0-9]$/.test(s))return false;
  const v=s.slice(6),alphabet="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ*@#";
  return [...v.slice(0,8)].reduce((a,c,i)=>{const z=alphabet.indexOf(c)*(i%2?2:1);return a+Math.floor(z/10)+z%10},0)%10===(10-Number(v[8]))%10;
}
const asciiFold=s=>s.replace(/[A-Z]/g,c=>c.toLowerCase());
async function gunzip(data,max){
  const stream=new Blob([data]).stream().pipeThrough(new DecompressionStream("gzip")).getReader();
  const chunks=[];let total=0;
  try{while(true){const {done,value}=await stream.read();if(done)break;total+=value.length;if(total>max)fail("Uncompressed frame exceeds bound");chunks.push(value);}}
  finally{await stream.cancel().catch(()=>{});}
  const result=new Uint8Array(total);let pos=0;for(const c of chunks){result.set(c,pos);pos+=c.length}return result;
}
const validAsset=/^(?:npx-range-(?:security|investor|topic|proposals|activism|classifications|filings)-(?:security|investor|topic)\.(?:root\.json|directory\.bin|bin)|npx-search\.(?:root\.json|bin)|serving-index\.json)$/;
export const assetNameOK=name=>typeof name==="string"&&validAsset.test(name);
function routeMap(index){
  const result=new Map();
  for(const r of index.routes){
    if(!supported[r.scope]?.includes(r.kind))fail("Unsupported index route");
    const stem="npx-range-"+r.kind+"-"+r.scope, assets=new Map(r.assets.filter(x=>assetNameOK(x.name)).map(x=>[x.name,x]));
    for(const ending of [".root.json",".directory.bin",".bin"])if(!assets.has(stem+ending))fail("Missing serving asset");
    if(result.has(r.kind+"/"+r.scope)||hex(r.root_sha256)!==assets.get(stem+".root.json").sha256)fail("Duplicate or inconsistent route");
    result.set(r.kind+"/"+r.scope,{stem,assets});
  }
  return result;
}
export function assetTransport(fetcher=fetch){
  return async(name,offset,length,total)=>{
    if(!assetNameOK(name))fail("Asset not approved");
    const response=await fetcher("/api/npx/v1/asset/"+name,{headers:{Range:"bytes="+offset+"-"+(offset+length-1)},credentials:"same-origin"});
    if(response.status!==206||response.headers.get("Content-Range")!=="bytes "+offset+"-"+(offset+length-1)+"/"+total||
       response.headers.get("Content-Length")!==String(length))fail("Verified range transport unavailable");
    const body=await response.arrayBuffer();if(body.byteLength!==length)fail("Range body size mismatch");return new Uint8Array(body);
  };
}
export async function createRangeClient(indexBytes,expectedDigest,read){
  if(indexBytes.byteLength>MAX_ROOT||await digest(indexBytes)!==hex(expectedDigest))fail("Serving index pin mismatch");
  const index=parse(indexBytes);
  if(index.schema!==1||!Number.isSafeInteger(index.partitions)||index.partitions<1||index.partitions>64)fail("Serving index unsupported");
  const slice=index.release_scope;
  if(slice&&(slice.type!=="complete_single_accession"||index.partitions!==1||!/^cik:[0-9]{10}$/.test(slice.reporting_investor_id)||slice.source_rows<1||slice.canonical_rows_released!==0))fail("Invalid bounded release scope");
  const routes=routeMap(index),roots=new Map();
  // Per-reader-instance compressed directory/search metadata only. No row,
  // credential, redirect URL, persistent browser storage, or shared cache.
  const metadata=new Map();let metadataBytes=0,searchRoot=null;
  function cacheMetadata(key,comp){
    if(comp.byteLength>MAX_META_CACHE/2)return;
    if(metadata.has(key)){metadataBytes-=metadata.get(key).byteLength;metadata.delete(key);}
    while(metadata.size&&(metadata.size>=MAX_META_ENTRIES||metadataBytes+comp.byteLength>MAX_META_CACHE)){
      const oldest=metadata.keys().next().value;metadataBytes-=metadata.get(oldest).byteLength;metadata.delete(oldest);
    }
    metadata.set(key,new Uint8Array(comp));metadataBytes+=comp.byteLength;
  }
  function metaKey(asset,d){return JSON.stringify([asset.name,asset.sha256,d.offset,d.length,hex(d.sha256),hex(d.raw_sha256)]);}
  function rangeBounds(asset,off,len){
    if(!assetNameOK(asset.name))fail("Unapproved asset");
    integer(asset.bytes,1,1500000000);integer(off,0,asset.bytes-1);integer(len,1,Math.min(MAX_FRAME,asset.bytes-off));
  }
  function bounded(asset,off,len,state){
    rangeBounds(asset,off,len);
    state.bytes+=len;if(state.bytes>MAX_TRANSFER)throw new ScopeLimit("Query exceeds bounded transfer; narrow filters.");
    return read(asset.name,off,len,asset.bytes).then(b=>{if(b.byteLength!==len)fail("Short range");return b;});
  }
  async function decodeFrame(comp,d,max,state){
    if(comp.byteLength!==d.length||await digest(comp)!==hex(d.sha256))fail("Compressed pin mismatch");
    const raw=await gunzip(comp,max);state.raw=(state.raw||0)+raw.length;if(state.raw>48e6)throw new ScopeLimit("Query exceeds bounded decompression; narrow filters.");if(await digest(raw)!==hex(d.raw_sha256))fail("Raw pin mismatch");
    return parse(raw);
  }
  async function frame(asset,d,max,state){
    rangeBounds(asset,d.offset,d.length);
    const key=metaKey(asset,d),hit=metadata.get(key);
    if(hit){metadata.delete(key);metadata.set(key,hit);return decodeFrame(hit,d,max,state);}
    const comp=await bounded(asset,d.offset,d.length,state),value=await decodeFrame(comp,d,max,state);
    cacheMetadata(key,comp);return value;
  }
  async function root(kind,scope,state){
    const r=routes.get(kind+"/"+scope);if(!r)fail("Route not present in verified release");
    if(roots.has(r.stem))return roots.get(r.stem);
    const asset=r.assets.get(r.stem+".root.json");integer(asset.bytes,1,MAX_ROOT);
    const bytes=await bounded(asset,0,asset.bytes,state);if(await digest(bytes)!==hex(asset.sha256))fail("Root pin mismatch");
    const v=parse(bytes),data=r.assets.get(r.stem+".bin"),directory=r.assets.get(r.stem+".directory.bin");
    if(![1,2].includes(v.index_schema)||v.partition_count!==64||v.page_size!==PAGE||v.kind!==kind||v.scope!==scope||v.key_field!==fields[scope]||
       v.source_commit!==index.source_commit||v.archive_commit!==index.archive_commit||v.pack_bytes!==data.bytes||v.index_bytes!==directory.bytes||
       v.pack_sha256!==data.sha256||v.index_sha256!==directory.sha256||v.partitions.length!==index.partitions||
       !v.partitions.every(n=>Number.isInteger(n)&&n>=0&&n<64&&v.reader_pins[n]===index.reader_pins[n])||
       new Set(v.partitions).size!==v.partitions.length)fail("Mixed route snapshot");
    const result={v,data,directory};roots.set(r.stem,result);return result;
  }
  async function group(r,period,key,state){
    const id=await bucket([period,key]),d=r.v.buckets[id];if(!d)return null;
    const groups=await frame(r.directory,d,MAX_INDEX,state);
    if(!Array.isArray(groups)||groups.length!==d.groups)fail("Invalid directory group count");
    const matches=groups.filter(g=>g.period===period&&g.id===key);
    if(matches.length>1)fail("Duplicate directory group");
    if(!matches.length)return null;
    const g=matches[0],pages=Math.ceil(integer(g.count,1,100000000)/PAGE);
    if(Array.isArray(g.pages)){
      if(g.pages.length!==pages)fail("Invalid page count");
    }else{
      if(r.v.index_schema!==2||g.page_count!==pages||!Array.isArray(g.chunks))fail("Invalid chunked directory");
      let next=0;for(const c of g.chunks){if(c.first_page!==next||c.pages!==Math.min(500,pages-next))fail("Invalid directory coverage");next+=c.pages}
      if(next!==pages)fail("Missing directory pages");
    }
    return g;
  }
  async function pages(r,g,first,last,state){
    if(g.pages)return g.pages.slice(first,last);
    let result=[];
    for(const c of g.chunks){const end=c.first_page+c.pages;if(end<=first||c.first_page>=last)continue;
      const list=await frame(r.directory,c,MAX_INDEX,state);if(!Array.isArray(list)||list.length!==c.pages)fail("Invalid chunk count");
      result=result.concat(list.slice(Math.max(first,c.first_page)-c.first_page,Math.min(last,end)-c.first_page));
    }
    if(result.length!==last-first)fail("Missing page descriptors");return result;
  }
  async function rowsFor(r,g,skip,wanted,state){
    if(!wanted)return [];
    const first=Math.floor(skip/PAGE),last=Math.ceil((skip+wanted)/PAGE),descriptors=await pages(r,g,first,last,state);
    if(descriptors.length!==last-first)fail("Missing page descriptors");
    // Coalesce only adjacent, already-pinned requested pages. No gap bytes,
    // no multi-range headers and no read beyond the 8 MB relay cap. Every
    // subframe is checked independently (compressed and raw SHA, size, scope).
    const batches=[];let batch=null;
    for(let i=0;i<descriptors.length;i++){
      const d=descriptors[i],expected=Math.min(PAGE,g.count-(first+i)*PAGE);
      rangeBounds(r.data,d.offset,d.length);hex(d.sha256);hex(d.raw_sha256);
      if(d.rows!==expected)fail("Page count mismatch");
      if(batch&&d.offset<batch.end)fail("Overlapping or unordered page ranges");
      if(!batch||d.offset!==batch.end||d.offset+d.length-batch.start>MAX_FRAME){
        batch={start:d.offset,end:d.offset,frames:[]};batches.push(batch);
      }
      batch.frames.push(d);batch.end=d.offset+d.length;
    }
    let rows=[];
    for(const b of batches){
      const comp=await bounded(r.data,b.start,b.end-b.start,state);
      for(const d of b.frames){
        const off=d.offset-b.start,values=await decodeFrame(comp.subarray(off,off+d.length),d,MAX_FRAME,state);
        if(!Array.isArray(values)||values.length!==d.rows||values.some(x=>x.report_period!==g.period||x[r.v.key_field]!==g.id))fail("Page scope mismatch");
        rows=rows.concat(values);
      }
    }
    return rows.slice(skip%PAGE,skip%PAGE+wanted);
  }
  async function queryBounded(a,exporting=false){
    const {kind,period,security=null,investor=null,topic=null,limit=100,offset=0}=a;
    integer(limit,1,exporting?MAX_SCAN:MAX_LIMIT);integer(offset,0,MAX_OFFSET);
    if(!periodOK(period)||!(security||investor||topic)||security&&!cusip(security)||investor&&!/^cik:\d{10}$/.test(investor)||
       topic&&(typeof topic!=="string"||topic.length>256)||(["investor","filings"].includes(kind)&&(security||topic))||
       (topic&&!["topic","proposals"].includes(kind)))fail("Invalid canonical scope");
    const filters=Object.entries({security,investor,topic}).filter(([,v])=>v);
    const state={bytes:0},options=[];
    for(const [scope,key] of filters){
      if(!routes.has(kind+"/"+scope))continue;
      const r=await root(kind,scope,state), periods=kind==="filings"?[null,period]:[period],groups=[];
      for(const per of periods){const g=await group(r,per,key,state);if(g)groups.push(g);}
      options.push({r,scope,key,groups,count:groups.reduce((a,g)=>a+g.count,0)});
    }
    if(!options.length)fail("Scope unavailable");
    // For compound ballots choose investor/security where membership is explicit.
    // If absent, a topic-primary route already supplies the category field.
    options.sort((a,b)=>a.count-b.count);
    const chosen=options[0],{r,scope,groups}=chosen;
    const req=investor?[Number(investor.slice(4))%64]:Array.from({length:64},(_,i)=>i);
    const parts=req.filter(n=>r.v.partitions.includes(n)),coverage=Object.fromEntries(coverKeys.map(k=>[k,0]));
    coverage.vote_metric_coverage={};
    for(const n of parts){const c=r.v.coverage_by_partition[n];for(const k of coverKeys)coverage[k]+=integer(c[k],0,100000000);
      for(const [k,v] of Object.entries(c.vote_metric_coverage))coverage.vote_metric_coverage[k]=(coverage.vote_metric_coverage[k]||0)+integer(v,0,100000000);}
    coverage.annual_gate_excluded_proposals=coverage.proposals-coverage.annual_votes;
    let rows=[],total=chosen.count;
    // A complete one-scope export has a 10k hard row cap *before* any ballot
    // payload fetch. Never increase per-query transfer/decompression limits.
    // A compound filter still must compute its exact count using the bounded scan.
    if(exporting&&filters.length===1&&total>MAX_SCAN)fail("Filtered export must include 1–10,000 observed rows in a pinned generation.");
    if(!parts.length){total=0;}
    else if(filters.length===1){
      let skip=offset;for(const g of groups){if(skip>=g.count){skip-=g.count;continue;}
        const want=Math.min(limit-rows.length,g.count-skip);rows.push(...await rowsFor(r,g,skip,want,state));skip=0;if(rows.length===limit)break;}
    }else{
      if(total>MAX_SCAN)throw new ScopeLimit("Compound result cannot be counted within the bounded candidate scan; narrow the scope.");
      const accept=x=>{
        if(security&&x.security_id!==security||investor&&x.reporting_investor_id!==investor)return false;
        if(!topic)return true;
        if(kind!=="proposals"||scope==="topic")return x.category===topic;
        if(typeof x.topic_memberships!=="string")fail("Topic membership unavailable in this verified generation");
        return JSON.parse(x.topic_memberships).includes(topic);
      };
      let found=[];for(const g of groups)for(let skip=0;skip<g.count;skip+=500){
        const foundPage=await rowsFor(r,g,skip,Math.min(500,g.count-skip),state);found.push(...foundPage.filter(accept));
      }
      total=found.length;rows=found.slice(offset,offset+limit);
    }
    if(rows.length!==Math.max(0,Math.min(limit,total-offset)))fail("Result count mismatch");
    if(exporting&&(!total||total>MAX_SCAN||rows.length!==total))fail("Filtered export must include 1–10,000 observed rows in a pinned generation.");
    if(kind==="proposals")for(const row of rows){delete row.category;delete row.topic_memberships;}
    return {kind,report_period:period,security_id:security,reporting_investor_id:investor,topic,source_commit:index.source_commit,archive_commit:index.archive_commit,serving_index_sha256:expectedDigest,partitions_available:parts.length,partitions_required:req.length,
      release_scope:slice||null,coverage,processing_coverage_complete:!slice&&parts.length===req.length&&!["unarchived","unattempted_archived","held_error_accessions"].some(k=>coverage[k]),
      scope:slice?"Bounded initial release: one complete accession, not a complete CIK partition or market-wide coverage":kind==="filings"?"Calendar filing ledger; unknown report periods not inferred":"Verified annual-gated N-PX; not all shareholder votes",
      offset,limit,total_observed_rows:total,next_offset:offset+limit<total&&offset+limit<=MAX_OFFSET?offset+limit:null,rows};
  }
  // The normal query still caps pages at 1,000. The download-only path
  // always starts at zero, coalesces independently pinned contiguous frames
  // and cannot exceed the existing 24 MB compressed/48 MB raw query bounds.
  const query=a=>queryBounded(a);
  const exportRows=a=>queryBounded({...a,offset:0,limit:MAX_SCAN},true);
  async function search(kind,q,limit=20){
    if(!["security","investor","topic"].includes(kind)||typeof q!=="string"||q.trim().length<2||q.trim().length>80)fail("Invalid directory scope");
    integer(limit,1,50);
    const state={bytes:0},desc=index.search;
    if(!desc)fail("No search directory in this generation");
    const asset=desc.assets.find(x=>x.name==="npx-search.root.json"),data=desc.assets.find(x=>x.name==="npx-search.bin");
    if(!searchRoot){
      integer(asset.bytes,1,MAX_ROOT);const bytes=await bounded(asset,0,asset.bytes,state);
      if(await digest(bytes)!==hex(desc.root_sha256)||desc.root_sha256!==asset.sha256)fail("Search root mismatch");
      const root=parse(bytes);
      if(root.schema!==1||root.source_commit!==index.source_commit||root.archive_commit!==index.archive_commit||
         root.pack_sha256!==data.sha256||root.pack_bytes!==data.bytes||root.partitions.length!==index.partitions||
         root.partitions.some(n=>!Object.hasOwn(index.reader_pins,n)))fail("Search snapshot mismatch");
      searchRoot=root;
    }
    const root=searchRoot;
    const prefix=Array.from(asciiFold(q.trim())).slice(0,2).join(""),id=await bucket([kind,prefix]),bd=root.buckets[id];
    let rows=[];
    if(bd){const groups=await frame(data,bd,MAX_INDEX,state);if(groups.length!==bd.groups)fail("Search directory count mismatch");
      const g=groups.find(x=>x.kind===kind&&x.prefix===prefix);
      if(g){const values=await frame(data,g,MAX_INDEX,state);if(values.length!==g.rows)fail("Search count mismatch");
        rows=values.filter(x=>asciiFold(x.label).startsWith(asciiFold(q.trim()))).slice(0,limit);}
    }
    return {kind,partitions_available:index.partitions,partitions_required:64,scope:"Exact as-filed names; no identity roll-up",rows};
  }
  return {query,exportRows,search,index};
}
