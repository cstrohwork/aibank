#!/usr/bin/env python3
"""Real Chromium acceptance for the isolated, checksummed governance reader."""
from pathlib import Path
import argparse,sys,time,json,threading,csv,io
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from npx_governance_api import create_server
from npx_governance_read_model import validate_models
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--models",type=Path,required=True)
parser.add_argument("--chrome",required=True)
parser.add_argument("--out",type=Path,required=True)
a=parser.parse_args()
models=validate_models(a.models)
server=create_server(models,ROOT/"CapitalSignal/corpgov")
thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
origin=f"http://127.0.0.1:{server.server_port}"
receipt={"scope":f"actual Chromium read-only preview; {len(models)}/64 CIK partitions; not full site or production","timings_ms":{},"counts":{}}
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=a.chrome,headless=True,args=["--no-sandbox"])
  page=browser.new_page(accept_downloads=True,viewport={"width":1440,"height":900})
  errors=[];page.on("pageerror",lambda err:errors.append(str(err)))
  start=time.perf_counter();page.goto(origin+"/CapitalSignal/corpgov/research.html");receipt["timings_ms"]["page_load"]=round((time.perf_counter()-start)*1000,1)
  def click_query(label,action):
   start=time.perf_counter()
   with page.expect_response(lambda r:"/api/npx/v1/query?" in r.url) as res:action()
   response=res.value
   assert response.status==200,(label,response.status)
   d=response.json()
   page.wait_for_function("document.querySelector('#status').textContent.includes('observed matching rows')")
   receipt["timings_ms"][label]=round((time.perf_counter()-start)*1000,1);receipt["counts"][label]=d["total_observed_rows"]
   assert page.locator("#coverage").inner_text().startswith("Verified CIK partitions")
   return d
  nv=click_query("NVDA summary",lambda:page.locator("#nvda").click());assert nv["security_id"]=="cusip:67066G104"
  assert nv["partitions_available"]==len(models) and nv["partitions_required"]==64
  kd=click_query("KDP summary",lambda:page.locator("#kdp").click());assert kd["security_id"]=="cusip:49271V100"
  click_query("NVDA summary repeat",lambda:page.locator("#nvda").click())
  page.locator("#kind").select_option("proposals")
  ballot=click_query("NVDA ballots",lambda:page.locator("#search button[type=submit]").click())
  assert ballot["total_observed_rows"]>100
  link=page.locator("#results a").first
  href=link.get_attribute("href");assert href.startswith("https://www.sec.gov/Archives/");assert href==ballot["rows"][0]["source_url"]
  receipt["first_SEC_source"]=href;receipt["first_SEC_accession"]=ballot["rows"][0]["accession"]
  receipt["source_sha256"]=ballot["rows"][0]["source_raw_sha256"]
  assert "Unavailable" in page.locator("#results").inner_text()
  click_query("NVDA second page",lambda:page.locator("#next").click())
  assert page.locator("#pages").inner_text().startswith("Rows 101")
  with page.expect_download() as download:page.locator("#csv").click()
  page_csv=Path(download.value.path()).read_text()
  assert "SEC source" in page_csv and "https://www.sec.gov/Archives/" in page_csv
  receipt["CSV_rows"]=len(page_csv.splitlines())-1
  if next(iter(models.values()))[1]["schema_version"]>=2:
   with page.expect_download() as full_download:page.locator("#full-csv").click()
   exported=list(csv.DictReader(io.StringIO(Path(full_download.value.path()).read_text())))
   assert len(exported)==ballot["total_observed_rows"] and all(r["_partitions_required"]=="64" and r["source_url"].startswith("https://www.sec.gov/Archives/") for r in exported)
   receipt["filtered_CSV_rows"]=len(exported)
  page.locator("#kind").select_option("classifications")
  click_query("NVDA classifications",lambda:page.locator("#search button[type=submit]").click())
  page.locator("#kind").select_option("topic")
  topics=click_query("NVDA topics",lambda:page.locator("#search button[type=submit]").click())
  assert topics["rows"]
  topic=topics["rows"][0]["category"];page.locator("#topic").fill(topic)
  topicfilter=click_query("NVDA exact topic",lambda:page.locator("#search button[type=submit]").click())
  assert all(x["category"]==topic for x in topicfilter["rows"])
  page.locator("#kind").select_option("investor")
  page.locator("#investor").fill(ballot["rows"][0]["reporting_investor_id"])
  investor=click_query("reporting investor",lambda:page.locator("#search button[type=submit]").click())
  assert investor["partitions_required"]==1 and investor["partitions_available"]==1
  if next(iter(models.values()))[1]["schema_version"]>=2:
   page.locator("#kind").select_option("filings")
   filing=click_query("reporting investor filing ledger",lambda:page.locator("#search button[type=submit]").click())
   assert filing["rows"] and all(r["reporting_investor_id"]==ballot["rows"][0]["reporting_investor_id"] for r in filing["rows"])
   assert all("disposition" in r and "form" in r for r in filing["rows"])
   assert "unknown reporting periods shown" in page.locator("#status").inner_text()
   page.locator("#kind").select_option("security")
   with page.expect_response(lambda r:"/api/npx/v1/search?" in r.url) as directory_response:
    page.locator("#security").fill("NVIDIA")
   assert directory_response.value.status==200
   found=directory_response.value.json()
   assert any(r["id"]=="cusip:67066G104" for r in found["rows"])
   page.wait_for_function("Array.from(document.querySelector('#security-list').options).some(o=>o.value==='67066G104')")
   receipt["counts"]["NVIDIA directory"]=len(found["rows"])
   page.locator("#security").fill("67066G104")
  page.locator("#kind").select_option("activism")
  page.locator("#investor").fill("")
  act=click_query("NVDA historical dissent",lambda:page.locator("#search button[type=submit]").click())
  assert act["rows"] and all(r["activism_risk_status"]=="not_scored" for r in act["rows"])
  assert "not an activism risk score" in page.locator("main").inner_text()
  assert not errors,errors
  page.set_viewport_size({"width":390,"height":844})
  assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
  receipt["mobile_viewport_no_document_overflow"]=True
  receipt["browser_errors"]=errors
  browser.close()
finally:server.shutdown();server.server_close()
a.out.write_text(json.dumps(receipt,indent=2)+"\n")
print(json.dumps(receipt,indent=2))
