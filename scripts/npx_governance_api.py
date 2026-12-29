#!/usr/bin/env python3
"""Local, read-only N-PX preview API. Never bind this unprotected preview publicly.

Use independently verified read-model manifests. Production needs the project's
authenticated serving/release review, not this loopback process.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import csv
import io
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from npx_governance_read_model import validate_models,query,search_directory

ROUTES={"/":"research.html","/CapitalSignal/corpgov/research.html":"research.html",
        "/CapitalSignal/corpgov/research.js":"research.js","/CapitalSignal/corpgov/research.css":"research.css",
        "/CapitalSignal/corpgov/opposition.css":"opposition.css",
        "/CapitalSignal/corpgov/range-release-pin.mjs":"range-release-pin.mjs",
        "/CapitalSignal/corpgov/range-client.mjs":"range-client.mjs"}
MIME={".html":"text/html; charset=utf-8",".js":"application/javascript; charset=utf-8",".mjs":"application/javascript; charset=utf-8",".css":"text/css; charset=utf-8"}

MAX_EXPORT_ROWS=10_000
MAX_EXPORT_BYTES=24_000_000


class ExportLimit(ValueError):
    pass


def csv_cell(value):
    # Spreadsheet programs may execute source text beginning with formula
    # markers even after whitespace/control characters. Never execute it.
    if isinstance(value,str) and (value.startswith(("\t","\r","\n")) or value.lstrip()[:1] in ("=","+","-","@")):
        return "'"+value
    return value


def scoped_csv(models,a):
    args=(models,a["kind"],a["period"],a.get("security") or None,a.get("investor") or None,a.get("topic") or None)
    page=query(*args,limit=1000,offset=0)
    total=page["total_observed_rows"]
    if total>MAX_EXPORT_ROWS:raise ExportLimit("Filtered result exceeds 10,000 rows; narrow the scope or export an individual page.")
    if not total:raise ValueError("No admitted records to export")
    buffer=io.StringIO(newline="")
    def context_for(d):
        c=d["coverage"]
        return {"_report_period":d["report_period"],"_partitions_available":d["partitions_available"],
                "_partitions_required":d["partitions_required"],"_processing_coverage_complete":d["processing_coverage_complete"],
                "_held_error_accessions":c["held_error_accessions"],"_annual_gate_excluded_proposals":c["annual_gate_excluded_proposals"],
                "_source_commit":d["source_commit"],"_archive_commit":d["archive_commit"],"_scope":d["scope"],
                "_kind":d["kind"],"_security_filter":d["security_id"] or "", "_investor_filter":d["reporting_investor_id"] or "",
                "_topic_filter":d["topic"] or "", "_observed_matching_rows":d["total_observed_rows"],
                "_archive_inventory":c["archive_inventory"],"_archived":c["archived"],"_unarchived":c["unarchived"],
                "_unattempted_archived":c["unattempted_archived"]}
    context=context_for(page)
    writer=csv.DictWriter(buffer,fieldnames=[*context,*page["rows"][0]])
    writer.writeheader()
    exported=0
    while True:
        if context_for(page)!=context or page["offset"]!=exported or not page["rows"]:
            raise ValueError("source snapshot, scope or pagination changed during export")
        end=exported+len(page["rows"])
        if end>total or page["next_offset"]!=(end if end<total else None):
            raise ValueError("source pagination mismatch during export")
        for row in page["rows"]:
            writer.writerow({k:csv_cell(v) for k,v in (context|row).items()})
            exported+=1
        if buffer.tell()>MAX_EXPORT_BYTES:raise ExportLimit("Filtered export exceeds bounded size; narrow the scope.")
        if page["next_offset"] is None:break
        page=query(*args,limit=1000,offset=page["next_offset"])
    if exported!=total:raise ValueError("filtered export row count mismatch")
    result=buffer.getvalue().encode("utf-8")
    if len(result)>MAX_EXPORT_BYTES:raise ExportLimit("Filtered export exceeds bounded size; narrow the scope.")
    return result


def create_server(models,root,port=0):
    root=Path(root)
    class Handler(BaseHTTPRequestHandler):
        def respond(self,status,body,mime,attachment=None):
            self.send_response(status)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(len(body)))
            if attachment:self.send_header("Content-Disposition",'attachment; filename="'+attachment+'"')
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'")
            self.end_headers()
            self.wfile.write(body)
        def json_response(self,status,obj):
            self.respond(status,json.dumps(obj,allow_nan=False,ensure_ascii=False).encode(),"application/json; charset=utf-8")
        def do_GET(self):
            u=urlsplit(self.path)
            if u.path in ROUTES:
                file=root/ROUTES[u.path]
                if not file.is_file():return self.json_response(404,{"error":"Preview asset not available"})
                return self.respond(200,file.read_bytes(),MIME[file.suffix])
            if u.path=="/api/npx/v1/status":
                return self.json_response(200,{"partitions_available":len(models),"partition_count":64,
                    "source_commit":next(iter(models.values()))[1]["source_commit"],
                    "archive_commit":next(iter(models.values()))[1]["archive_commit"],
                    "scope":"Verified read models only; local preview, not production"})
            if u.path=="/api/npx/v1/search":
                try:
                    p=parse_qs(u.query,keep_blank_values=True,max_num_fields=3)
                    if set(p)-{"kind","q","limit"} or any(len(v)!=1 for v in p.values()) or not {"kind","q"}<=set(p):
                        raise ValueError("invalid search")
                    return self.json_response(200,search_directory(models,p["kind"][0],p["q"][0],int(p.get("limit",["20"])[0])))
                except (ValueError,TypeError):return self.json_response(400,{"error":"Search scope invalid or directory unavailable in this verified generation"})
                except Exception:return self.json_response(503,{"error":"Verified search directory unavailable"})
            if u.path not in ("/api/npx/v1/query","/api/npx/v1/export.csv"):return self.json_response(404,{"error":"Not found"})
            try:
                params=parse_qs(u.query,keep_blank_values=True,max_num_fields=8)
                allowed={"kind","period","security","investor","topic","limit","offset"}
                if set(params)-allowed or any(len(v)!=1 for v in params.values()):
                    raise ValueError("Unknown or duplicate query parameters")
                a={k:v[0] for k,v in params.items()}
                if not a.get("kind") or not a.get("period"):
                    raise ValueError("Query kind and report period are required")
                if u.path.endswith("/export.csv"):
                    if "limit" in a or "offset" in a:raise ValueError("filtered CSV exports cannot have pagination")
                    return self.respond(200,scoped_csv(models,a),"text/csv; charset=utf-8","npx-filtered.csv")
                result=query(models,a["kind"],a["period"],a.get("security") or None,
                             a.get("investor") or None,a.get("topic") or None,
                             int(a.get("limit","100")),int(a.get("offset","0")))
                return self.json_response(200,result)
            except ExportLimit as e:
                return self.json_response(413,{"error":str(e)})
            except (ValueError,TypeError):
                return self.json_response(400,{"error":"Invalid query: check canonical security/CIK, scope, report period and pagination."})
            except Exception:
                return self.json_response(503,{"error":"Verified read model unavailable; no rates displayed."})
        def do_POST(self): self.json_response(405,{"error":"Read-only endpoint"})
        def log_message(self,*args): pass
    return ThreadingHTTPServer(("127.0.0.1",port),Handler)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root",type=Path,required=True,help="verified read-model directory")
    ap.add_argument("--static",type=Path,default=Path(__file__).resolve().parents[1]/"CapitalSignal"/"corpgov")
    ap.add_argument("--port",type=int,default=8767)
    args=ap.parse_args()
    models=validate_models(args.root)
    server=create_server(models,args.static,args.port)
    print(f"Read-only loopback preview: http://127.0.0.1:{server.server_port}/ ({len(models)}/64 CIK partitions)",flush=True)
    try:server.serve_forever()
    finally:server.server_close()
if __name__=="__main__":main()
