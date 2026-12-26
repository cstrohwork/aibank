#!/usr/bin/env python3
"""Acquire one explicitly public quarterly FI UCITS archive (no canonical writes).

Read the official index and reuse terms, pin the exact current source URL and
raw SHA, independently census all XML members and positions, and retain them
with a descriptor. Never relabel the archive update timestamp as a filing date.
"""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, random, re, shutil, subprocess, tempfile, time
import urllib.error, urllib.parse, urllib.request, zipfile
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET

INDEX="https://www.fi.se/en/vara-register/fund-holdings/quarterly-fund-holdings/"
LICENSE="https://www.fi.se/en/about-fi/about-fi.se/open-data/"
HOST="www.fi.se"
NS="{http://schemas.fi.se/publika/vardepappersfonder/20200331}"
MAX_METADATA=512*1024
MAX_ZIP=10*1024*1024
MAX_UNCOMPRESSED=160*1024*1024
MAX_XML=5*1024*1024
MAX_MEMBERS=1000
MAX_ROWS=175000
QUARTER_END={1:"03-31",2:"06-30",3:"09-30",4:"12-31"}
sha=lambda b:hashlib.sha256(b).hexdigest()

class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        to=urllib.parse.urlsplit(newurl)
        if to.scheme!="https" or to.netloc!=HOST:
            raise ValueError("FI external/untrusted redirect; stop")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

class Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[]; self.text=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            a=dict(attrs)
            if a.get("href"):self.links.append(a["href"])
    def handle_data(self,data):
        self.text.append(data)

def document(raw):
    p=Links();p.feed(raw.decode("utf-8"));return p

def select_link(index_bytes, quarter):
    match=re.fullmatch(r"(20[0-9]{2})Q([1-4])",quarter)
    if not match:raise ValueError("quarter shape")
    end=match[1]+"-"+QUARTER_END[int(match[2])]
    matches=[]
    for link in document(index_bytes).links:
        url=urllib.parse.urljoin(INDEX,link)
        p=urllib.parse.urlsplit(url)
        if p.scheme!="https" or p.netloc!=HOST or p.path!="/FondInnehavLista/download":continue
        params=urllib.parse.parse_qs(p.query)
        if set(params)!={"filnamn"} or len(params["filnamn"])!=1:continue
        name=params["filnamn"][0]
        m=re.fullmatch(r"Fondinnehav_"+re.escape(quarter)+r"_(20[0-9]{2}-[0-9]{2}-[0-9]{2} [0-9]{2}\.[0-9]{2})\.zip",name)
        if m:
            dt.datetime.strptime(m[1],"%Y-%m-%d %H.%M")
            # Quote the literal known link rather than infer a filename.
            matches.append((urllib.parse.quote(url,safe=":/?=&%"),m[1],end))
    if len(set(matches))!=1:raise ValueError("missing or ambiguous FI published file")
    return matches[0]

def check_license(raw):
    text=" ".join(" ".join(document(raw).text).split()).casefold()
    if ("may be freely processed and re-used without special permission or agreements" not in text
        or "state the source, fi and date" not in text):
        raise ValueError("FI reuse/attribution terms not confirmed")

def fetch_archive_once(url,cap):
    # The earlier Q3 capture used a standard, anonymous curl GET. Keep the
    # source URL identical, record the first response and stop on a redirect
    # or non-success rather than following a failing route or evading controls.
    with tempfile.TemporaryDirectory() as td:
        p=Path(td); body=p/"response.zip";headers=p/"headers.txt"
        proc=subprocess.run(["curl","--silent","--show-error","--max-time","90","--max-filesize",str(cap),
                             "--dump-header",str(headers),"--output",str(body),"--write-out","%{http_code}",url],
                            capture_output=True,text=True,timeout=100)
        status=proc.stdout.strip()
        header_text=headers.read_text(errors="replace") if headers.exists() else ""
        location=next((x.split(":",1)[1].strip() for x in header_text.splitlines() if x.lower().startswith("location:")),None)
        print("FI archive first-response HTTP",status,"redirect",location or "none","source",url,flush=True,file=__import__("sys").stderr)
        if proc.returncode or status!="200":
            raise ValueError("FI exact public archive unavailable (HTTP "+status+"); stop; no workaround")
        raw=body.read_bytes()
        if not 0<len(raw)<=cap or not raw.startswith(b"PK"):
            raise ValueError("not a bounded ZIP response")
        return raw

def fetch(url,cap):
    if urllib.parse.urlsplit(url).netloc!=HOST or not url.startswith("https://"):
        raise ValueError("unexpected source origin")
    if urllib.parse.urlsplit(url).path=="/FondInnehavLista/download":
        return fetch_archive_once(url,cap)
    opener=urllib.request.build_opener(SafeRedirect())
    for attempt in range(2):
        try:
            req=urllib.request.Request(url,headers={"User-Agent":"CapitalSignal public data research (bounded)","Accept":"*/*"})
            with opener.open(req,timeout=75) as response:
                data=response.read(cap+1)
                if len(data)>cap or not data:raise ValueError("source byte budget exceeded or empty")
                return data
        except urllib.error.HTTPError as exc:
            if attempt or exc.code not in {429,500,502,503,504}:raise
            retry=exc.headers.get("Retry-After","")
            if retry and not retry.isdecimal():raise
            delay=max(float(retry or 0),3+random.random())
            if delay>20:raise
            time.sleep(delay)
        except (TimeoutError,urllib.error.URLError):
            if attempt:raise
            time.sleep(3+random.random())
    raise RuntimeError("unreachable")

def census(path,asof,quarter):
    total=0; members=0
    with zipfile.ZipFile(path) as z:
        items=z.infolist()
        if (not 0<len(items)<=MAX_MEMBERS or sum(x.file_size for x in items)>MAX_UNCOMPRESSED
               or len({x.filename for x in items})!=len(items)):
            raise ValueError("ZIP limits/duplicate members")
        for item in items:
            if not item.filename.endswith(".xml") or "/" in item.filename or ".." in item.filename or not 0<item.file_size<=MAX_XML:
                raise ValueError("unexpected FI member")
            raw=z.read(item)
            if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():raise ValueError("unsafe XML")
            tree=ET.fromstring(raw)
            if tree.tag!=NS+"VärdepappersfondInnehav" or tree.findtext(NS+"Rapportinformation/"+NS+"Kvartalsslut")!=asof or ("_VPFO_"+quarter+"_") not in item.filename:
                raise ValueError("quarter mismatch")
            total+=len(tree.findall(NS+"Fondinformation/"+NS+"FinansiellaInstrument/"+NS+"FinansielltInstrument"))
            members+=1
            if total>MAX_ROWS:raise ValueError("instrument count budget")
    return members,total

def member_diagnostics(path):
    """Bounded central-directory facts only; never extract or parse rejected members."""
    result={"member_count":None,"uncompressed_bytes":None,"rejected_member_count":None,"rejected_examples":[]}
    try:
        with zipfile.ZipFile(path) as z:
            items=z.infolist()
            result.update(member_count=len(items),uncompressed_bytes=sum(x.file_size for x in items),
                          duplicate_member_count=len(items)-len({x.filename for x in items}))
            if len(items)>MAX_MEMBERS:
                result["member_count_budget_exceeded"]=True
                return result
            failures=[]
            for item in items:
                n=item.filename
                reasons=[]
                if not n.endswith(".xml"):reasons.append("unexpected_suffix")
                if "/" in n:reasons.append("slash_in_member")
                if ".." in n:reasons.append("dotdot_in_member")
                if not 0<item.file_size<=MAX_XML:reasons.append("member_size_out_of_bound")
                if item.flag_bits & 1:reasons.append("encrypted_member")
                if reasons:
                    failures.append({"member_name_sha256":sha(n.encode("utf-8")),"member_size":item.file_size,
                                     "directory_entry":item.is_dir(),"reasons":reasons})
            result["rejected_member_count"]=len(failures)
            result["rejected_examples"]=failures[:20]
    except (OSError,ValueError,zipfile.BadZipFile) as exc:
        result["diagnostic_error_type"]=type(exc).__name__
    return result

def acquire(quarter,out):
    # Existing checkpoint is immutable, including captured license/index bytes.
    # Fail closed on partial/corrupted directory, never replace its files.
    if out.exists():
        if (out/"failure.json").is_file():
            f=json.loads((out/"failure.json").read_text())
            if (f["quarter"]!=quarter or sha((out/"source.zip").read_bytes())!=f["source_sha256"]
                or sha((out/"index.html").read_bytes())!=f["source_index_sha256"]
                or sha((out/"license.html").read_bytes())!=f["license_sha256"]):
                raise ValueError("immutable failure checkpoint differs; no refetch")
            raise ValueError("retained rejected FI source checkpoint; review exact bytes offline, no refetch")
        d=json.loads((out/"descriptor.json").read_text())
        index=(out/"index.html").read_bytes();license=(out/"license.html").read_bytes()
        raw=(out/"source.zip").read_bytes()
        valid_url,reported_ts,asof=select_link(index,quarter);check_license(license)
        if (d["quarter"]!=quarter or d["source_url"]!=valid_url
              or d["archive_latest_report_timestamp_text"]!=reported_ts or d["portfolio_as_of_date"]!=asof
              or sha(index)!=d["source_index_sha256"] or sha(license)!=d["license_sha256"]
              or len(raw)!=d["source_bytes"] or sha(raw)!=d["source_sha256"]):
            raise ValueError("immutable acquisition checkpoint differs")
        if census(out/"source.zip",asof,quarter)!=(d["expected_fund_files"],d["expected_instrument_rows"]):
            raise ValueError("immutable source census differs")
        return d
    out.parent.mkdir(parents=True,exist_ok=True)
    temp=Path(tempfile.mkdtemp(prefix=".fi-capture-",dir=out.parent))
    try:
        index=fetch(INDEX,MAX_METADATA);license=fetch(LICENSE,MAX_METADATA);check_license(license)
        url,reported_ts,asof=select_link(index,quarter)
        raw=fetch(url,MAX_ZIP)
        retrieved=dt.datetime.now(dt.timezone.utc).isoformat()
        path=temp/"source.zip";path.write_bytes(raw)
        d={"source_url":url,"source_index_url":INDEX,"source_index_sha256":sha(index),"license_sha256":sha(license),
           "quarter":quarter,"portfolio_as_of_date":asof,"retrieved_at":retrieved,"archive_latest_report_timestamp_text":reported_ts,
           "source_sha256":sha(raw),"source_bytes":len(raw)}
        (temp/"index.html").write_bytes(index);(temp/"license.html").write_bytes(license)
        try:
            count,rows=census(path,asof,quarter)
        except (ValueError,zipfile.BadZipFile,ET.ParseError,RuntimeError,NotImplementedError,OSError) as exc:
            # FI public/open reuse was confirmed before the single archive GET.
            # Preserve the exact rejected bytes and known source metadata for
            # subsequent offline diagnosis; this is NOT a stage descriptor.
            failure={**d,"state":"rejected_source_no_rows_verified","error_type":type(exc).__name__,
                     "error_text":str(exc)[:200],"canonical_merge_performed":False,
                     "verified_position_observations":0,"member_diagnostics":member_diagnostics(path)}
            (temp/"failure.json").write_text(json.dumps(failure,indent=2,sort_keys=True)+"\n")
            temp.rename(out)
            raise
        d.update(expected_fund_files=count,expected_instrument_rows=rows)
        (temp/"descriptor.json").write_text(json.dumps(d,indent=2,sort_keys=True)+"\n")
        temp.rename(out)
    except Exception:
        shutil.rmtree(temp,ignore_errors=True)
        raise
    return d

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("quarter");p.add_argument("output",type=Path)
    a=p.parse_args()
    print(json.dumps(acquire(a.quarter,a.output),indent=2))
if __name__=="__main__":main()
