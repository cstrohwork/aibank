#!/usr/bin/env python3
"""Private, no-write role stage + exact Ray / actual Workers CPU / capacity join.

Never exports raw logs, cookies, identities, account tokens or headers. Operator
and independent reviewer must obtain actual existing account evidence privately.
The offline verifier checks linkage, not the truth/origin of a supplied export.
Do not enable logs, change the plan, or create permissions to run this.
"""
import argparse
from collections import Counter
import datetime as dt
import json
import os
from pathlib import Path
import re

import npx_initial_wan_gate as g
import npx_zero_traffic_stage_gate as s
import private_role_bound_stage as role
from private_module_rollback_gate import decode, timestamp

MAX_BYTES = 512000
CPU_LIMIT = 10
DAY_LIMIT = 100000
# Bounds the stage role gate (430) + browser (100) + module and rollback
# readbacks + limited post-activation checks; not a forecast of future traffic.
MIN_RELEASE_REQUEST_RESERVE = 700
RAY = re.compile(r"([0-9a-f]{16})(?:-[A-Za-z0-9]{3,8})?\Z")
SCRIPT = "aibank-dashboard"


def need(ok, code):
    if not ok:
        raise g.GateError(code)


def private(env):
    need(not env.get("CI") and not env.get("GITHUB_ACTIONS"), "PRIVATE_OPERATOR_ONLY")


def read(pin, path):
    need(isinstance(pin, str) and bool(g.HEX.fullmatch(pin)), "INDEPENDENT_SHA_REQUIRED")
    with path.open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    need(len(raw) <= MAX_BYTES and g.sha(raw) == pin, "PRIVATE_EVIDENCE_BYTES_MISMATCH")
    return decode(raw)


def write(path, value):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(value, f, indent=2, sort_keys=True)
        f.write("\n")
    return g.sha(path.read_bytes())


def ray(value):
    m = RAY.fullmatch(value if isinstance(value, str) else "")
    need(m is not None, "EXACT_CF_RAY_REQUIRED")
    return m.group(1)


def capacity(d, now, minimum=MIN_RELEASE_REQUEST_RESERVE):
    """Check exact observed free-plan UTC daily counter + reviewed reserve.
    Input is a minimal private projection of independently read provider evidence;
    never treat an estimate or per-script count as the account daily counter.
    """
    keys = {"plan", "account_tag_sha256", "utc_day", "observed_utc",
            "counter_scope", "sampling", "requests_today", "other_workers_reserve",
            "release_reserve", "reviewed_projection_sha256"}
    need(set(d) == keys and d["plan"] == "Free" and
         d["account_tag_sha256"] == g.sha(role.ACCOUNT.encode()) and
         d["counter_scope"] == "account_worker_requests_utc_day" and
         d["sampling"] == "exact" and
         g.HEX.fullmatch(d["reviewed_projection_sha256"] or ""), "CAPACITY_SCOPE_NOT_EXACT")
    observed = timestamp(d["observed_utc"])
    need(d["utc_day"] == now.date().isoformat() == observed.date().isoformat() and
         0 <= (now - observed).total_seconds() <= 300, "CAPACITY_COUNTER_STALE")
    used, protected, release = (d[k] for k in ("requests_today", "other_workers_reserve",
                                               "release_reserve"))
    need(all(type(x) is int for x in (used, protected, release)) and
         0 <= used <= DAY_LIMIT and 0 < protected <= DAY_LIMIT and
         minimum <= release <= DAY_LIMIT and used + protected + release <= DAY_LIMIT,
         "CAPACITY_RESERVE_INSUFFICIENT")
    return {"account_requests_today": used, "protected_remaining_reserve": protected,
            "bounded_release_reserve": release, "unallocated_headroom": DAY_LIMIT-used-protected-release}


def roster(raws):
    positive = Counter((g.SITE + ("" if n == "research.html" else n), "", 200)
                       for n in g.STATIC)
    positive[g.SITE+"range-release-pin.mjs", "", 200] += 1
    negative = Counter()
    for n, raw in raws.items():
        p, last = g.API+n, len(raw)-1
        for a, b in ((0,last),(0,0),(last,last)):
            positive[p, f"bytes={a}-{b}", 206] += 1
        for v in ("", "bytes=0-", f"bytes={last+1}-{last+1}"):
            negative[p,v,416] += 1
    positive[g.SITE,"",200] += 2
    positive[g.API+"serving-index.json","bytes=0-0",206] += 2
    negative[g.API+"not-an-approved-asset.bin","bytes=0-0",404] += 1
    return positive, negative


class TraceTransport:
    def __init__(self, transport, candidate, raws):
        self.transport, self.candidate = transport, candidate
        self.positives, self.negatives = roster(raws)
        self.entries, self.rays = [], set()
        self.paths = {k[0] for k in self.positives | self.negatives}

    def get(self, url, headers, limit):
        start = g.now()
        r = self.transport.get(url, headers, limit)
        finish = g.now()
        if not url.startswith(g.HOST+"/") or headers.get(s.OVERRIDE) != 'aibank-dashboard="'+self.candidate+'"':
            return r
        path = url[len(g.HOST):]
        need(path in self.paths, "UNEXPECTED_STAGE_ROUTE")
        rg = headers.get("Range","")
        key = path, rg, r.status
        if key in self.positives:
            need(r.headers.get(s.ID_HEADER) == self.candidate, "STAGE_VERSION_MARKER_MISMATCH")
        elif key in self.negatives:
            need(s.ID_HEADER not in r.headers, "DENIAL_VERSION_LEAK")
        elif r.status == 403:
            # Skip Access-edge denies; only exact Worker role denial is traceable.
            try:
                role.exact_forbidden(r, True)
            except g.GateError:
                return r
            need(rg in ("", "bytes=0-0"), "UNEXPECTED_DENIAL_RANGE")
        else:
            return r  # redirects and other pre-Worker denials are not CPU samples
        rid = ray(r.headers.get("cf-ray"))
        need(rid not in self.rays and len(self.entries)<400, "DUPLICATE_OR_EXCESS_RAY")
        self.rays.add(rid)
        self.entries.append({"ray_id":rid,"path":path,"range":rg,"status":r.status,
                             "started_utc":start,"finished_utc":finish})
        return r


def validate_trace(entries, raws, start, end):
    pos, neg = roster(raws)
    counts, denials, seen = Counter(), Counter(), set()
    for e in entries:
        need(set(e)=={"ray_id","path","range","status","started_utc","finished_utc"}
             and ray(e["ray_id"]) == e["ray_id"] and e["ray_id"] not in seen,
             "INVALID_OR_DUPLICATE_TRACE_RAY")
        seen.add(e["ray_id"])
        a,b=timestamp(e["started_utc"]),timestamp(e["finished_utc"])
        need(start <= a <= b <= end and (b-a).total_seconds() <= 20, "TRACE_TIME_INVALID")
        key=e["path"],e["range"],e["status"]
        if e["status"] == 403:
            need(e["path"] in {k[0] for k in pos} and e["range"] in ("","bytes=0-0"),
                 "INVALID_ROLE_DENIAL_TRACE")
            denials[key]+=1
        else:
            counts[key]+=1
    need(counts == pos+neg and
         denials[g.SITE,"",403]>=2 and denials[g.API+"serving-index.json","bytes=0-0",403]>=2
         and len(entries)<=400, "TRACE_ROSTER_INCOMPLETE")
    return sum(pos.values()), sum(neg.values()), sum(denials.values())


def role_pin(d, candidate):
    before=d["control_plane_before"]
    versions=before["version_percentages"]
    need(d["phase"]=="stage" and d["role_bound_readback_complete"] is True and
         d["network_readback_complete"] is True and d["existing_nonadmin_tested"] is True and
         before == d["control_plane_after"] and len(versions)==2 and
         sorted(versions.values())==[0,100] and versions.get(candidate)==0 and
         g.VERSION.fullmatch(before["deployment_id"]) and d["index_sha256"] == g.INDEX
         and d["asset_count"]==45, "ROLE_STAGE_PIN_INCOMPLETE")
    return before["deployment_id"],timestamp(d["started_utc"]),timestamp(d["finished_utc"])


def verify(d, dsha, trace, logs, pre, post, raws, now):
    candidate=trace["candidate_version"]
    need(isinstance(candidate,str) and g.VERSION.fullmatch(candidate), "INVALID_CANDIDATE_VERSION")
    deployment,start,end=role_pin(d,candidate)
    need(trace["role_receipt_sha256"]==dsha and trace["deployment_id"]==deployment and
         trace["schema"]==1, "TRACE_STAGE_LINK_MISMATCH")
    counts=validate_trace(trace["entries"],raws,start,end)
    # Both observations must be contemporaneous with their respective gates.
    before=capacity(pre,start)
    after=capacity(post,now)
    need(timestamp(post["observed_utc"])>=end and pre["utc_day"]==post["utc_day"] and
         post["requests_today"]-pre["requests_today"]>=len(trace["entries"]) and
         post["other_workers_reserve"]>=pre["other_workers_reserve"],
         "CAPACITY_POSTCHECK_NOT_CURRENT")
    need(set(logs)=={"script","version_id","projection","rows"} and
         logs["script"]==SCRIPT and logs["version_id"]==candidate and
         logs["projection"]=="one_actual_unsampled_fetch_event_per_ray", "PROVIDER_LOG_SCOPE_INVALID")
    expected={e["ray_id"]:e for e in trace["entries"]}
    actual={}
    for r in logs["rows"]:
        keys={"ray_id","script_name","version_id","event_type","outcome","cpu_time_ms",
              "wall_time_ms","event_timestamp_utc","status","request_path"}
        need(set(r)==keys and ray(r["ray_id"])==r["ray_id"] and
             r["ray_id"] in expected and r["ray_id"] not in actual, "PROVIDER_LOG_RAY_MISMATCH")
        e=expected[r["ray_id"]]
        t=timestamp(r["event_timestamp_utc"])
        margin=dt.timedelta(seconds=2)
        need(r["script_name"]==SCRIPT and r["version_id"]==candidate and
             r["event_type"]=="fetch" and r["outcome"]=="ok" and
             r["request_path"]==e["path"] and r["status"]==e["status"] and
             timestamp(e["started_utc"])-margin<=t<=timestamp(e["finished_utc"])+margin,
             "PROVIDER_EVENT_LINK_MISMATCH")
        cpu,wall=r["cpu_time_ms"],r["wall_time_ms"]
        need(type(cpu) is int and type(wall) is int and 0<=cpu<CPU_LIMIT and cpu<=wall<=20000,
             "FREE_PLAN_CPU_LIMIT_OR_LOG_VALUE_INVALID")
        actual[r["ray_id"]]=cpu
    need(set(actual)==set(expected), "PROVIDER_LOG_COVERAGE_INCOMPLETE")
    return {"structural_cpu_and_capacity_join_complete":True,"candidate_version":candidate,
            "deployment_id":deployment,"role_receipt_sha256":dsha,"positive_fetches":counts[0],
            "invalid_or_unknown_fetches":counts[1],"exact_worker_denials":counts[2],
            "matched_provider_events":len(actual),"max_reported_cpu_ms_floor":max(actual.values()),
            "pre_capacity":before,"post_capacity":after,
            "provider_export_origin_independently_verified_by_code":False,
            "production_acceptance":False,"canonical_admission":False,"production_writes":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private-operator-run",action="store_true",required=True)
    p.add_argument("--mode",choices=("capacity","capture","verify"),required=True)
    p.add_argument("--pre",type=Path,required=True);p.add_argument("--pre-sha",required=True)
    p.add_argument("--post",type=Path);p.add_argument("--post-sha")
    p.add_argument("--logs",type=Path);p.add_argument("--logs-sha")
    p.add_argument("--trace",type=Path);p.add_argument("--trace-sha")
    p.add_argument("--role-receipt",type=Path);p.add_argument("--role-sha")
    p.add_argument("--incumbent");p.add_argument("--candidate");p.add_argument("--incumbent-html-sha256")
    p.add_argument("--index",type=Path);p.add_argument("--assets",type=Path)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    now=dt.datetime.now(dt.timezone.utc)
    try:
        private(os.environ)
        pre=read(a.pre_sha,a.pre)
        if a.mode=="capacity":
            result={"capacity_projection_structure":capacity(pre,now),"provider_origin_verified_by_code":False,
                    "production_acceptance":False,"production_writes":False}
        else:
            _,raws=g.pins(a.index,a.assets)
            if a.mode=="capture":
                capacity(pre,now)
                t=TraceTransport(g.Transport(),a.candidate,raws)
                d=role.readback(t,"stage",a.incumbent,a.candidate,a.incumbent_html_sha256,
                    os.environ.pop("NPX_EXISTING_ACCESS_COOKIE",""),
                    os.environ.pop("NPX_EXISTING_NONADMIN_ACCESS_COOKIE",""),
                    os.environ.pop("CLOUDFLARE_API_TOKEN",""),
                    os.environ.pop("NPX_EXISTING_ADMIN_EMAIL_SHA256",""),a.index,a.assets)
                dsha=write(a.role_receipt,d)
                deployment,start,end=role_pin(d,a.candidate)
                counts=validate_trace(t.entries,raws,start,end)
                result={"schema":1,"candidate_version":a.candidate,"deployment_id":deployment,
                        "role_receipt_sha256":dsha,"entries":t.entries,
                        "capacity_projection_sha256":a.pre_sha}
            else:
                trace=read(a.trace_sha,a.trace)
                need(trace["capacity_projection_sha256"]==a.pre_sha,"PRE_CAPACITY_PIN_CHANGED")
                result=verify(read(a.role_sha,a.role_receipt),a.role_sha,trace,
                              read(a.logs_sha,a.logs),pre,read(a.post_sha,a.post),raws,now)
                result.update({"trace_sha256":a.trace_sha,"logs_projection_sha256":a.logs_sha,
                               "pre_projection_sha256":a.pre_sha,"post_projection_sha256":a.post_sha})
        write(a.out,result)
        return 0
    except Exception:
        # Never emit untrusted JSON, transport details, raw logs or credentials.
        return 2


if __name__=="__main__":
    raise SystemExit(main())
