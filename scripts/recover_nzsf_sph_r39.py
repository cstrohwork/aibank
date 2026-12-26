"""Single permitted exact-byte parser recovery after initial source HTTP 200."""
from __future__ import annotations
import argparse,re,subprocess,time,json,tempfile
from pathlib import Path
from html.parser import HTMLParser
import stage_nzsf_sph_r39 as m

INITIAL_PAGE_SHA="3960a313edab6452483e05a8a3d69499c8e4c612c570a1377f6153ccc0e371df"
INITIAL_LICENSE_SHA="4d3facd3a9e1be4c9c51fd40ebea2866874842d944fa8f75fe4d291515252c56"
INDEXED=[
("2026-11-02","KMD Brands Ltd","6.169","NZX Main Board"),("2026-09-10","SKY Network Television Limited","6.705","NZX Main Board"),
("2026-09-07","KMD Brands Limited","7.187","NZX Main Board"),("2026-08-19","KMD Brands Limited","9.046","NZX Main Board"),
("2026-08-11","SKY Network Television Limited","7.768","NZX Main Board"),("2026-08-10","Skycity Entertainment Group Limited","4.211","NZX Main Board"),
("2026-07-31","Skycity Entertainment Group Limited","5.103","NZX Main Board"),("2026-07-01","Summerset Group Holdings Limited","4.994","NZX Main Board"),
("2026-06-02","Summerset Group Holdings Limited","5.048","NZX Main Board"),("2026-05-19","SKY Network Television Limited","8.778","NZX Main Board"),
("2026-05-13","KMD Brands Limited","10.097","NZX Main Board"),("2026-05-04","Skycity Entertainment Group","4.526","NZX Main Board"),
("2026-04-30","KMD Brands Limited","11.198","NZX Main Board"),("2026-04-17","Vista Group International Limited","5.347","NZX Main Board"),
("2026-02-12","Sky Network Television Limited","9.825","NZX Main Board"),("2026-02-04","Vista Group International Limited","6.420","NZX Main Board"),
("2025-12-01","Cloudberry Clean Energy ASA","4.99","Oslo Børs"),("2025-09-02","Skycity Entertainment Group","5.748","NZX Main Board"),
("2022-05-13","New Zealand King Salmon","9.08","NZX Main Board")]
class Anchors(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.hidden=0;self.text=[];self.anchors=[];self.a=None
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style"):self.hidden+=1
        if not self.hidden and tag=="a":self.a={"href":dict(attrs).get("href"),"text":[]}
    def handle_endtag(self,tag):
        if tag in ("script","style") and self.hidden:self.hidden-=1
        elif not self.hidden and tag=="a" and self.a is not None:
            self.anchors.append((m.clean(self.a["text"]),self.a["href"])); self.a=None
    def handle_data(self,s):
        if not self.hidden:
            self.text.append(s)
            if self.a is not None:self.a["text"].append(s)
def parse_visible(raw,indexed=INDEXED):
    p=Anchors();p.feed(raw.decode('utf-8','strict'));p.close()
    flat=" ".join(" ".join(p.text).split())
    pattern=r"Date last SPH filing made\s+Issuer name\s+Percentage holding at date of filing\s+Exchange\s+"
    starts=list(re.finditer(pattern,flat,re.I))
    if len(starts)!=1:raise ValueError("visible table header absent or ambiguous")
    body=flat[starts[0].end():]
    # strict sequence, no skipped or inferred rows; confirm independently indexed facts
    row_pattern=re.compile(r"(\d{1,2} [A-Za-z]+ \d{4})\s+(.+?)\s+(\d{1,3}(?:\.\d{1,6})?)\s+(NZX Main Board|Oslo Børs)\s*")
    rows=[]; pos=0; anchor_cursor=0
    for expected in indexed:
        row=row_pattern.match(body,pos)
        if not row: raise ValueError("visible source row grammar mismatch")
        d,name,pct,exchange=row.groups(); date=m.datetime.strptime(d,"%d %B %Y").date().isoformat()
        if (date,name,pct,exchange)!=expected:raise ValueError("source tuple does not match independently visible indexed facts")
        matches=[(i,href) for i,(label,href) in enumerate(p.anchors) if i>=anchor_cursor and label==name and href]
        if not matches:raise ValueError("issuer link absent")
        i,href=matches[0];anchor_cursor=i+1;link=m.urlsplit(m.urljoin(m.URL,href))
        if link.scheme not in ("http","https"):raise ValueError("unsafe link scheme")
        rows.append({"source_row_ordinal":len(rows)+1,"reported_last_sph_filing_date":date,"reported_issuer_name":name,
                     "reported_holding_pct_at_filing":pct,"reported_exchange":exchange,
                     "linked_notice_url":m.urlunsplit((link.scheme,link.netloc,link.path,"","")) if not link.query and not link.fragment else None,
                     "linked_notice_href_sha256":m.sha256_bytes(href.encode()),"linked_notice_host":link.hostname})
        pos=row.end()
    if not body[pos:].startswith("In this section"):raise ValueError("unexpected additional source rows or footer")
    return rows

def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True);args=p.parse_args()
    out=args.output;out.mkdir(parents=True,exist_ok=True);ledger=[]
    try:
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/"raw";start=m.now();t=time.monotonic()
            cp=subprocess.run(["curl","-sS","--fail","--proto","=https","--connect-timeout","12","--max-time","30",
                               "--max-filesize",str(m.MAX_BYTES),"--retry","0","-w","%{http_code}","-o",str(f),m.URL],capture_output=True,text=True,timeout=35)
            data=f.read_bytes() if f.exists() else b""
            ledger.append({"url":m.URL,"start":start,"elapsed_seconds":round(time.monotonic()-t,3),"http_status":cp.stdout.strip(),
                           "curl_exit":cp.returncode,"bytes":len(data),"sha256":m.sha256_bytes(data)})
            if cp.returncode or cp.stdout.strip()!="200":raise ValueError("bounded recovery HTTP failure")
            if m.sha256_bytes(data)!=INITIAL_PAGE_SHA or len(data)!=158472:raise ValueError("raw bytes changed; no reinterpretation of failed initial vintage")
            rows=parse_visible(data)
        capture=m.now()
        initial_ledger=[{"url":m.LICENSE,"http_status":"200","bytes":126208,"sha256":INITIAL_LICENSE_SHA},
                        {"url":m.URL,"http_status":"200","bytes":158472,"sha256":INITIAL_PAGE_SHA}]
        extract={"source":m.SOURCE,"source_url":m.URL,"license_url":m.LICENSE,"attribution":m.ATTRIBUTION,
                 "retrieved_at":capture,"initial_source_request_started_at":"2026-12-26T00:03:17.388291+00:00",
                 "raw_page_sha256":INITIAL_PAGE_SHA,"raw_page_bytes":158472,
                 "license_page_sha256":INITIAL_LICENSE_SHA,"license_page_bytes":126208,
                 "rows":rows,"raw_html_retained":False,"external_notice_requests":0,
                 "initial_failure_artifact_id":17880915385,"recovery_basis":"exact raw match; visible grammar; 76 independent indexed cells"}
        b=m.stage(extract,out/"staged");man=m.verify_bundle(b)
        with tempfile.TemporaryDirectory() as td:
            bb=m.stage(extract,Path(td))
            assert {x.name:m.sha256_bytes(x.read_bytes()) for x in b.iterdir()}=={x.name:m.sha256_bytes(x.read_bytes()) for x in bb.iterdir()}
        r={"status":"verified_source_stage","capture":capture,"source_requests":3,"recovery_requests":1,"ledger":initial_ledger+ledger,
           "counts":man["counts"],"canonical_eligible":0,"marketwide_ownership_denominator":None,"source_selected_rows":len(rows),
           "raw_page_sha256":INITIAL_PAGE_SHA,"raw_page_bytes":158472,"license_page_sha256":INITIAL_LICENSE_SHA,"license_page_bytes":126208,
           "bundle":str(b.relative_to(out)),"manifest_sha256":m.sha256_bytes((b/"manifest.json").read_bytes()),
           "payload_count":len(man["files"]),"exact_replay_files":len(list(b.iterdir())),"external_notice_requests":0,"canonical_merge_performed":False}
        (out/"receipt.json").write_bytes(m.enc(r))
    except Exception as e:
        (out/"failure.json").write_bytes(m.enc({"status":"failed_closed","reason":str(e),"ledger":ledger,"recovery_requests":len(ledger),
                                                "prior_artifact":17880915385,"prior_requests":2,"source_positions_verified":0,"canonical_eligible":0}));raise
if __name__=="__main__":main()
