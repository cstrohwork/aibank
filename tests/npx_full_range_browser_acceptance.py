#!/usr/bin/env python3
"""Actual Chromium against immutable full candidate packs, loopback relay only."""
import argparse,csv,hashlib,io,json,mimetypes,re,sys,threading,time
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import npx_range_index as ix
import npx_serving_pack_readback as rb
from npx_range_pack import sha

ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--packs",type=Path,required=True);ap.add_argument("--accepted",type=Path,required=True);ap.add_argument("--chrome",required=True);ap.add_argument("--out",type=Path,required=True)
a=ap.parse_args();base=a.packs;index_path=base/"serving-index.json";idx=json.loads(index_path.read_text());accepted=json.loads(a.accepted.read_text())
assert idx["partitions"]==64 and accepted["partitions_verified"]==64 and idx["predecessor_receipt_sha256"]==sha(a.accepted)
assert idx["source_commit"]==accepted["source_commit"] and idx["archive_commit"]==accepted["archive_commit"]
pins={"serving-index.json":{"bytes":index_path.stat().st_size,"sha256":sha(index_path)}}
for route in idx["routes"]+[idx["search"]]:
 for asset in route["assets"]:
  name=asset["name"]
  if name.endswith(".bin") or name.endswith(".root.json"):pins[name]=asset
assert all((base/name).stat().st_size==d["bytes"] for name,d in pins.items())
static=ROOT/"CapitalSignal/corpgov";requests=[]
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_GET(self):
  u=urlsplit(self.path)
  if u.query:return self.send_error(400)
  if u.path.startswith("/api/npx/v1/asset/"):
   name=u.path.rsplit("/",1)[-1];match=re.fullmatch(r"bytes=([0-9]+)-([0-9]+)",self.headers.get("Range",""))
   if name not in pins or not match:return self.send_error(416)
   lo,hi=map(int,match.groups());size=pins[name]["bytes"]
   if not 0<=lo<=hi<size or hi-lo+1>8_000_000:return self.send_error(416)
   with (base/name).open("rb") as f:f.seek(lo);body=f.read(hi-lo+1)
   self.send_response(206);self.send_header("Content-Range",f"bytes {lo}-{hi}/{size}");self.send_header("Accept-Ranges","bytes")
   self.send_header("Content-Type","application/octet-stream");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
   requests.append((name,len(body)));return
  prefix="/CapitalSignal/corpgov/"
  if not u.path.startswith(prefix):return self.send_error(404)
  name=u.path[len(prefix):]
  if name not in ("research.html","research.js","research.css","opposition.css","range-client.mjs","range-release-pin.mjs"):return self.send_error(404)
  body=(f"export const RELEASE_PIN={{sha256:{json.dumps(pins['serving-index.json']['sha256'])},bytes:{pins['serving-index.json']['bytes']}}};\n".encode()
        if name=="range-release-pin.mjs" else (static/name).read_bytes())
  self.send_response(200);self.send_header("Content-Type","application/javascript" if name.endswith((".js",".mjs")) else mimetypes.guess_type(name)[0]);self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
server=ThreadingHTTPServer(("127.0.0.1",0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
report={"scope":"Actual Chromium full 64-partition range client against local pinned immutable packs; no WAN or production host claims","source_commit":idx["source_commit"],"archive_commit":idx["archive_commit"],"serving_index_sha256":pins["serving-index.json"]["sha256"],"queries":[]}
period="2026-06-30";nv="cusip:67066G104";kd="cusip:49271V100"
def expected(kind,scope,key,limit=100,offset=0):
 stem=f"npx-range-{kind}-{scope}";root=base/(stem+".root.json")
 r=ix.root_open(root.read_bytes(),pins[root.name]["sha256"])
 return ix.query(r,period,key,ix.local_range(base/(stem+".bin"),base/(stem+".directory.bin")),limit,offset)
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=a.chrome,headless=True,args=["--no-sandbox"])
  page=browser.new_page(accept_downloads=True,viewport={"width":1440,"height":900});errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(f"http://127.0.0.1:{server.server_port}/CapitalSignal/corpgov/research.html")
  def probe(kind,scope,key,limit=100,offset=0):
   want=expected(kind,scope,key,limit,offset);args={"kind":kind,"period":period,scope:key,"limit":limit,"offset":offset}
   start=time.perf_counter();before=len(requests)
   got=page.evaluate("async args => (await rangeReady).query(args)",args)
   for k in ("rows","coverage","total_observed_rows","partitions_available","partitions_required","processing_coverage_complete","next_offset"):assert got[k]==want[k],(kind,scope,k)
   report["queries"].append({"args":args,"observed_rows":got["total_observed_rows"],"page_rows":len(got["rows"]),"ms":round((time.perf_counter()-start)*1000,2),"range_requests":len(requests)-before})
   return got
  for issuer,ticker in ((nv,"NVDA"),(kd,"KDP")):
   for kind in ("security","proposals","classifications","topic","activism"):r=probe(kind,"security",issuer)
   ballots=probe("proposals","security",issuer,100,100)
   assert ballots["total_observed_rows"]==accepted["annual_2026_issuer_probes"][ticker],(ticker,ballots["total_observed_rows"])
  nvballots=probe("proposals","security",nv,1000)
  inv=nvballots["rows"][0]["reporting_investor_id"]
  for kind in ("investor","filings","security","classifications","topic","activism"):probe(kind,"investor",inv)
  topic=probe("topic","security",nv)["rows"][0]["category"]
  probe("topic","topic",topic);probe("proposals","topic",topic)
  # Exact compound query on a deliberately bounded actual reporting investor.
  # Reference is the independent Python decoded investor route, filtered here.
  chosen=None
  for candidate in dict.fromkeys(r["reporting_investor_id"] for r in nvballots["rows"]):
   count=expected("proposals","investor",candidate,1)["total_observed_rows"]
   if 0<count<=2500:
    chosen=candidate;break
  assert chosen is not None,"No bounded real NVDA reporting investor in first 1,000 ballots"
  allrows=[]
  for off in range(0,count,1000):allrows.extend(expected("proposals","investor",chosen,1000,off)["rows"])
  filtered=[r for r in allrows if r["security_id"]==nv]
  assert filtered
  args={"kind":"proposals","period":period,"investor":chosen,"security":nv,"limit":100,"offset":0}
  start=time.perf_counter();before=len(requests);compound=page.evaluate("async args => (await rangeReady).query(args)",args)
  assert compound["rows"]==filtered[:100] and compound["total_observed_rows"]==len(filtered) and compound["partitions_required"]==1 and compound["partitions_available"]==1
  report["queries"].append({"args":args,"observed_rows":len(filtered),"page_rows":len(compound["rows"]),"ms":round((time.perf_counter()-start)*1000,2),"range_requests":len(requests)-before})
  search=rb.verify_search(base/"npx-search.bin",base/"npx-search.root.json",idx["source_commit"],idx["archive_commit"],list(range(64)))
  for q,key in (("NVIDIA","nvidia"),("Keurig Dr Pepper","keurig dr pepper")):
   got=page.evaluate("async q => (await rangeReady).search('security',q,20)",q)
   assert got["rows"]==search["exact_prefix_probes"][key][:20] and got["rows"]
  report["search_probe_counts"]={k:len(v) for k,v in search["exact_prefix_probes"].items()}
  # Exercise actual DOM, pagination, source links, scoped full CSV and mobile.
  def rendered(n):page.wait_for_function("n=>document.querySelector('#status').textContent.startsWith(n+' observed matching rows')",arg=f"{n:,}")
  kdp_summary=expected("security","security",kd)["total_observed_rows"];page.locator("#kdp").click();rendered(kdp_summary)
  page.locator("#kind").select_option("proposals");page.locator("#search button[type=submit]").click()
  kdp=expected("proposals","security",kd);rendered(kdp["total_observed_rows"])
  assert page.locator("#results a").first.get_attribute("href")==kdp["rows"][0]["source_url"]
  page.locator("#next").click();page.wait_for_function("document.querySelector('#pages').textContent.startsWith('Rows 101')")
  with page.expect_download(timeout=120000) as dl:page.locator("#full-csv").click()
  rows=list(csv.DictReader(io.StringIO(Path(dl.value.path()).read_text())))
  assert len(rows)==kdp["total_observed_rows"] and all(r["_source_commit"]==idx["source_commit"] and r["_archive_commit"]==idx["archive_commit"] and r["source_url"].startswith("https://www.sec.gov/Archives/") for r in rows)
  report["KDP_filtered_CSV_rows"]=len(rows);report["KDP_first_SEC_source"]=kdp["rows"][0]["source_url"]
  page.set_viewport_size({"width":390,"height":844});assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
  assert not errors,errors;report.update(browser_errors=errors,mobile_no_overflow=True,range_requests=len(requests),range_transfer_bytes=sum(n for _,n in requests))
  browser.close()
finally:server.shutdown();server.server_close()
with a.out.open("x") as f:json.dump(report,f,indent=2);f.write("\n")
print(json.dumps(report,indent=2))
