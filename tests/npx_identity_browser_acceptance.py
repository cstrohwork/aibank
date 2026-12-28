#!/usr/bin/env python3
"""Actual Chromium against targeted immutable N-PX ranges previously read back.
No WAN/production/auth claims. Refuse bytes not covered by exact range receipt.
"""
import argparse,csv,gzip,hashlib,io,json,mimetypes,re,threading
from pathlib import Path
from urllib.parse import urlsplit
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sha=lambda b:hashlib.sha256(b).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument("--data",type=Path,required=True);p.add_argument("--chrome",required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
 d=a.data;static=ROOT/"CapitalSignal/corpgov";names=("research.html","research.js","research.css","opposition.css","range-client.mjs")
 import sys;sys.path.insert(0,str(ROOT/"scripts"));import npx_range_index as ix
 source=(d/"serving-index.json").read_bytes();idx=json.loads(source);proofpath=d/"identity-exact-scope-proof.json";proof=json.loads(proofpath.read_text());original=d/"identity-original-proof.json";orig=json.loads(original.read_text())
 assert sha(source)==proof["serving_index_sha256"];assert (idx["source_commit"],idx["archive_commit"])==(proof["source_commit"],proof["archive_commit"])
 group={g["security_id"]:g for g in proof["groups"]};assert group["cusip:67066G104"]["annual_proposals"]==19223 and group["cusip:49271V100"]["annual_proposals"]==4446
 pins={x["name"]:x for r in idx["routes"]+[idx["search"]] for x in r["assets"]};pins["serving-index.json"]={"bytes":len(source),"sha256":sha(source)}
 pieces={}
 def add(name,start,body):
  assert name in pins and start+len(body)<=pins[name]["bytes"]
  pieces.setdefault(name,[]).append((start,body))
 for n in ("serving-index.json","npx-search.bin","npx-search.root.json"):
  b=(d/n).read_bytes();assert len(b)==pins[n]["bytes"] and sha(b)==pins[n]["sha256"];add(n,0,b)
 for e in proof["origin_ranges"]:
  b=(d/"identity-ranges"/f'{e["asset"]}.{e["offset"]}.{e["bytes"]}.range').read_bytes();assert len(b)==e["bytes"] and sha(b)==e["sha256"];add(e["asset"],e["offset"],b)
 def read(name,start,size):
  for off,b in pieces.get(name,[]):
   if off<=start<=start+size<=off+len(b):return b[start-off:start-off+size]
  raise ValueError(f"Range unavailable {name} {start} {size}")
 stem="npx-range-proposals-security";root=ix.root_open(read(stem+".root.json",0,pins[stem+".root.json"]["bytes"]),pins[stem+".root.json"]["sha256"])
 def rread(kind,o,n):return read(stem+(".bin" if kind=="data" else ".directory.bin"),o,n)
 positions={}
 # Fresh independently decode every frame for each anomalous source ordinal.
 for o in orig["results"]:
  key=o["security_id"];g=ix.read_bucket(root,proof["report_period"],key,rread);pages=ix.group_pages(root,g,0,(g["count"]+99)//100,rread)
  hits=[]
  for i,pg in enumerate(pages):
   b=rread("data",pg["offset"],pg["length"]);assert sha(b)==pg["sha256"];raw=gzip.decompress(b);assert sha(raw)==pg["raw_sha256"]
   for j,row in enumerate(json.loads(raw)):
    assert row["security_id"]==key
    if (row["accession"],row["ordinal"])==(o["accession"],o["ordinal"]):
     assert row["issuer_name"]==o["original_issuer"] and row["source_raw_sha256"]==o["source_raw_sha256"]
     hits.append((i*100,j))
  assert len(hits)==1;positions[key]=hits[0]
 requests=[]
 class Handler(BaseHTTPRequestHandler):
  def log_message(self,*args):pass
  def do_GET(self):
   u=urlsplit(self.path)
   if u.query:return self.send_error(400)
   if u.path.startswith("/api/npx/v1/asset/"):
    name=u.path.rsplit("/",1)[-1];m=re.fullmatch(r"bytes=(\d+)-(\d+)",self.headers.get("Range",""))
    if name not in pins or not m:return self.send_error(416)
    lo,hi=map(int,m.groups());size=pins[name]["bytes"]
    try:
     if not (0<=lo<=hi<size) or hi-lo+1>8_000_000:raise ValueError()
     b=read(name,lo,hi-lo+1)
    except ValueError:return self.send_error(416)
    self.send_response(206);self.send_header("Content-Range",f"bytes {lo}-{hi}/{size}");self.send_header("Content-Length",str(len(b)));self.send_header("Content-Type","application/octet-stream");self.end_headers();self.wfile.write(b);requests.append((name,len(b)));return
   prefix="/CapitalSignal/corpgov/"
   if not u.path.startswith(prefix):return self.send_error(404)
   n=u.path[len(prefix):]
   if n not in (*names,"range-release-pin.mjs"):return self.send_error(404)
   b=(f'export const RELEASE_PIN={{sha256:"{sha(source)}",bytes:{len(source)}}};\n'.encode() if n=="range-release-pin.mjs" else (static/n).read_bytes())
   self.send_response(200);self.send_header("Content-Type","application/javascript" if n.endswith((".js",".mjs")) else mimetypes.guess_type(n)[0]);self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
 server=ThreadingHTTPServer(("127.0.0.1",0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
 receipt={"scope":"Actual Chromium against individually pinned, independently read back actual retained exact CUSIP ranges and search assets; local candidate, not hosted.","source_commit":idx["source_commit"],"archive_commit":idx["archive_commit"],"serving_index_sha256":sha(source),"identity_scope_receipt_sha256":sha(proofpath.read_bytes()),"identity_original_receipt_sha256":sha(original.read_bytes()),"static_sha256":{n:sha((static/n).read_bytes()) for n in names},"issuer_probes":{}}
 errors=[]
 try:
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=a.chrome,headless=True,args=["--no-sandbox"])
   page=browser.new_page(accept_downloads=True,viewport={"width":1440,"height":900});page.on("pageerror",lambda e:errors.append(str(e)))
   page.goto(f"http://127.0.0.1:{server.server_port}/CapitalSignal/corpgov/research.html")
   page.locator("#kind").select_option("proposals")
   page.locator("#security").fill("NVIDIA")
   buttons=page.locator("#security-matches button");buttons.first.wait_for()
   ids=buttons.evaluate_all("b=>b.map(x=>x.dataset.securityId)");assert set(ids)=={"cusip:67066G104","cusip:57636Q104","cusip:88160R101"} and len(ids)==3
   assert "No cross-ID rollup" in page.locator("#security-matches").inner_text()
   receipt["search_distinct_ids"]=ids
   def rendered(n):page.wait_for_function("n=>document.querySelector('#status').textContent.startsWith(n+' observed matching rows')",arg=f"{n:,}")
   for key in ids:
    page.locator("#security").fill("NVIDIA");page.wait_for_function("document.querySelectorAll('#security-matches button').length===3")
    page.locator(f'#security-matches button[data-security-id="{key}"]').click()
    page.locator("#search button[type=submit]").click();rendered(group[key]["annual_proposals"])
    assert key[6:] in page.locator("#status").inner_text()
    if key in positions:
     off,j=positions[key];page.evaluate("off=>load(off)",off);page.wait_for_function("off=>document.querySelector('#pages').textContent.startsWith('Rows '+(off+1).toLocaleString('en-US'))",arg=off)
     row=page.locator("#results tbody tr").nth(j);originalrow=next(o for o in orig["results"] if o["security_id"]==key)
     assert row.locator("td").nth(0).inner_text()==originalrow["original_issuer"] and row.locator("td").nth(1).inner_text()==key[6:] and "issuer link held" in row.locator("td").nth(2).inner_text()
     assert row.locator("a").get_attribute("href")==originalrow["source_url"]
    with page.expect_download() as dl:page.locator("#csv").click()
    rows=list(csv.DictReader(io.StringIO(Path(dl.value.path()).read_text())))
    assert len(rows)==100 and all(r["CUSIP (as filed)"]==key[6:] for r in rows)
    if key in positions:
     assert rows[j]["Issuer (as filed)"]=="NVIDIA CORPORATION" and "issuer link held" in rows[j]["Security identity status"]
    receipt["issuer_probes"][key]={"observed_rows":group[key]["annual_proposals"],"page_csv_exact_cusip_rows":len(rows),"discordant_source_ordinal_checked":key in positions}
   # Actual full KDP export, including the selected token and explicit source-only identity.
   page.locator("#security").fill("49271V100");page.locator("#search button[type=submit]").click();rendered(4446)
   with page.expect_download(timeout=90000) as dl:page.locator("#full-csv").click()
   rows=list(csv.DictReader(io.StringIO(Path(dl.value.path()).read_text())))
   assert len(rows)==4446 and all(r["security_id"]=="cusip:49271V100" and r["_security_filter"]=="cusip:49271V100" and r["_security_identity_status"]=="Exact as-filed identifier; no issuer alias inferred" and r["source_url"].startswith("https://www.sec.gov/Archives/") for r in rows)
   receipt["KDP_filtered_CSV_rows"]=len(rows)
   # Explicit size-limit fallback only; never retry integrity/authorization errors.
   receipt["export_batch_fallback"]=page.evaluate("""async()=>{
    const {ScopeLimit}=await import('/CapitalSignal/corpgov/range-client.mjs'),calls=[];
    const params=new URLSearchParams({security:'cusip:49271V100'}),index={source_commit:'fixture',archive_commit:'fixture'};
    const payload={total_observed_rows:1,rows:[{security_id:'cusip:49271V100'}],security_id:'cusip:49271V100',coverage:{},offset:0,next_offset:null};
    const fake={index,exportRows:async()=>{calls.push('whole');throw new ScopeLimit('size')},query:async a=>{
      calls.push(a.limit);if(a.limit===1000)throw new ScopeLimit('size');return payload;
    }};
    const blob=await boundedExport(fake,params),fastCalls=[];
    const fast=await boundedExport({index,exportRows:async()=>{fastCalls.push('whole');return payload},query:async()=>{throw Error('unexpected paged retry')}},params);
    let errors=0,fallback=0;const bad={index,exportRows:async()=>{errors++;throw Error('Pin mismatch')},query:async()=>{fallback++;throw Error('Unexpected fallback')}};
    try{await boundedExport(bad,params);return false}catch(e){
      return calls.join(',')==='whole,1000,500'&&blob.size>0&&await blob.text()===await fast.text()&&fastCalls.join(',')==='whole'&&errors===1&&fallback===0&&e.message==='Pin mismatch';
    }
   }""")
   assert receipt["export_batch_fallback"]
   receipt["mixed_scope_rejected"]=page.evaluate("""()=>{try{assertExactSecurity({security_id:'cusip:67066G104',rows:[{security_id:'cusip:57636Q104'}]},'cusip:67066G104');return false}catch(e){return /scope mismatch/.test(e.message)}}""")
   assert receipt["mixed_scope_rejected"]
   page.set_viewport_size({"width":390,"height":844});assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
   receipt["mobile_no_overflow"]=True;assert not errors,errors;receipt["browser_errors"]=errors;browser.close()
 finally:server.shutdown();server.server_close()
 receipt.update(range_requests=len(requests),range_bytes=sum(n for _,n in requests),prior_same_workload_range_requests=82,prior_same_workload_range_bytes=1315647,prior_optimized_workload_range_requests=25)
 assert receipt["range_requests"]<21 and receipt["range_bytes"]<1315647,receipt
 with a.out.open("x") as f:json.dump(receipt,f,indent=2);f.write("\n")
 print(json.dumps(receipt,indent=2))
if __name__=="__main__":main()
