#!/usr/bin/env python3
"""Bounded official CNMV quarterly catalogue discovery, legal gate, raw checksum and independent census.
No redirects, credentials, network retries or source access in local checkpoint replay.
"""
import argparse, calendar, datetime, hashlib, json, pathlib, re, subprocess, zipfile
from html.parser import HTMLParser
from urllib.parse import urlsplit, parse_qs
from xml.etree import ElementTree as ET

INDEX="https://www.cnmv.es/Portal/Publicaciones/Descarga-Informacion-Individual?lang=en"
LEGAL="https://www.cnmv.es/portal/utilidades/notalegal?lang=en"
MONTHS={"03":"March","06":"June","09":"September","12":"December"}
META_BUDGET=512*1024
ZIP_BUDGET=50*1024*1024
sha=lambda b:hashlib.sha256(b).hexdigest()

class Index(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.table=False;self.caption=False;self.heading="";self.links={};self.all_months=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="table" and a.get("id","").endswith("_grdDescargas"):self.table=True
        if self.table and tag=="caption":self.caption=True
        if self.table and tag=="a" and a.get("id","").endswith("_lnkZip"):
            month=a.get("title");u=a.get("href");assert month and u and month not in self.links
            parts=urlsplit(u);assert parts.scheme=="https" and parts.netloc=="www.cnmv.es" and parts.path=="/webservices/verdocumento/ver"
            assert set(parse_qs(parts.query))=={"e"} and not parts.fragment and len(parse_qs(parts.query)["e"])==1
            self.links[month]=u
    def handle_endtag(self,tag):
        if tag=="table" and self.table:self.table=False
        if tag=="caption":self.caption=False
    def handle_data(self,data):
        if self.caption:self.heading+=data

class Text(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.values=[]
    def handle_data(self,data):self.values.append(data)

def index_urls(raw,year):
    p=Index();p.feed(raw.decode("utf-8-sig"))
    assert "Individual information files ("+year+")" in p.heading and p.links
    return p.links

def legal_gate(raw):
    p=Text();p.feed(raw.decode("utf-8-sig"));txt=" ".join(" ".join(p.values).lower().split())
    assert "faithfully without manipulating or altering" in txt
    assert "free of charge" in txt and "before paying any subscription or price" in txt
    assert "used to carry out calculations" in txt and "separate window" in txt

def fetch(url,p,limit):
    assert not p.exists()
    result=subprocess.run(["curl","--fail","--silent","--show-error","--max-time","150","--max-filesize",str(limit), "--output",str(p),"--write-out","%{http_code}",url],check=True,capture_output=True,text=True)
    assert result.stdout=="200" and 0<p.stat().st_size<=limit

def census(path,month):
    out={}
    with zipfile.ZipFile(path) as z:
        members=z.infolist()
        assert 0<len(members)<=40 and sum(x.file_size for x in members)<=150*1024*1024
        assert len({x.filename for x in members})==len(members) and z.testzip() is None
        assert all("/" not in x.filename and "\\" not in x.filename and ".." not in x.filename and not (x.flag_bits&1) for x in members)
        for pref in ("FOND","SOC"):
            def record(stem,child=None):
                b=z.read(pref+stem+"_"+month+".xml")
                assert b"<!DOCTYPE" not in b.upper() and b"<!ENTITY" not in b.upper()
                r=ET.fromstring(b);assert r.findtext("FechaDatos")==month
                keys=[];rows=0
                for e in r.findall("Entidad"):
                    for c in e.findall("Compartimento"):
                        keys.append((e.findtext("Tipo"),e.findtext("NumeroRegistro"),c.findtext("NumeroCompartimento")))
                        if child:rows+=len(c.findall(child))
                assert len(set(keys))==len(keys)
                return set(keys),rows
            reg,_=record("REGISTRO");cash,n=record("CART","InversionesFinancieras")
            der,m=record("DERI","OperativaDerivados");nav,_=record("PATRIMDISVAR")
            assert cash==der==nav and cash<=reg
            out[pref]={"registry_portfolios":len(reg),"portfolio_report_keys":len(cash),"cash_rows":n,"derivative_commitment_rows":m}
    return out

def run(month,root):
    assert re.fullmatch(r"2026(03|06|09|12)",month)
    year=month[:4];mo=month[4:];asof=datetime.date(int(year),int(mo),calendar.monthrange(int(year),int(mo))[1]).isoformat()
    index=root/"index.html";legal=root/"license.html";source=root/"source.zip";desc=root/"descriptor.json"
    if desc.exists():
        d=json.loads(desc.read_text())
        assert d["report_month"]==month and sha(index.read_bytes())==d["source_index_sha256"] and sha(legal.read_bytes())==d["license_sha256"]
        legal_gate(legal.read_bytes())
        assert index_urls(index.read_bytes(),year)[MONTHS[mo]]==d["source_url"]
        assert sha(source.read_bytes())==d["source_sha256"] and source.stat().st_size==d["source_bytes"] and census(source,month)==d["expected_source_counts"]
        return d
    root.mkdir(parents=True,exist_ok=True)
    fetch(INDEX,index,META_BUDGET);fetch(LEGAL,legal,META_BUDGET)
    legal_gate(legal.read_bytes())
    links=index_urls(index.read_bytes(),year);url=links[MONTHS[mo]]
    fetch(url,source,ZIP_BUDGET)
    retrieved=datetime.datetime.now(datetime.timezone.utc).isoformat()
    d={"report_month":month,"portfolio_as_of_date":asof,"retrieved_at":retrieved,"source_url":url,"source_index_url":INDEX,
       "source_index_sha256":sha(index.read_bytes()),"license_sha256":sha(legal.read_bytes()),"source_bytes":source.stat().st_size,
       "source_sha256":sha(source.read_bytes()),"expected_source_counts":census(source,month),
       "listed_2026_months":list(links),"listed_2026_quarter_end_months":[name for name in MONTHS.values() if name in links]}
    desc.write_text(json.dumps(d,indent=2,sort_keys=True)+"\n")
    return d

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("month");p.add_argument("root",type=pathlib.Path);a=p.parse_args()
    print(json.dumps(run(a.month,a.root),indent=2,sort_keys=True))
