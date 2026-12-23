#!/usr/bin/env python3
"""Bounded SEC exchange-directory fundamentals expansion and catalog upgrades; preserve proxy membership."""
import argparse
import collections
import datetime as dt
import gzip
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

from ingest_sp1500_fundamentals import OUT, TAGS, has_current_catalog, extract, key, now, dump

SOURCE = "https://www.sec.gov/files/company_tickers_exchange.json"
DIRECTORY = "sec_listed_universe.json"
STATUS = "sec_listed_status.json"
CIK = re.compile(r"[0-9]{10}\Z")
TICKER = re.compile(r"[A-Z0-9][A-Z0-9._ /-]{0,31}\Z")
SCOPE = ("Current exchange-tagged SEC EDGAR ticker associations, excluding OTC and absent exchange; "
         "deduplicated issuer CIK denominator, not guaranteed exhaustive listing, common-equity, "
         "international-domicile or point-in-time historical coverage. No market-cap threshold.")

def read(path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text())

def date(value):
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))

def valid_recent(value, days):
    try:
        seconds = (dt.datetime.now(dt.timezone.utc) - date(value)).total_seconds()
        return 0 <= seconds < days * 86400
    except (TypeError, ValueError, AttributeError):
        return False

def request(url):
    # One sequential lane; 403/429 is a hard stop, 404 is durable availability evidence.
    for attempt in range(4):
        try:
            time.sleep(.35)
            req = urllib.request.Request(url, headers={
                "User-Agent": os.getenv("SEC_USER_AGENT", "CapitalSignal Research hello@ainvestmentbank.ai"),
                "Accept-Encoding": "identity",
            })
            with urllib.request.urlopen(req, timeout=45) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            if exc.code < 500 or attempt == 3:
                raise
        except (OSError, TimeoutError):
            if attempt == 3:
                raise
        time.sleep(2 ** (attempt + 1))

def parse_directory(blob, observed=None, enforce_bounds=True):
    obj = json.loads(blob)
    fields, rows = obj["fields"], obj["data"]
    required = {"cik", "name", "ticker", "exchange"}
    if not isinstance(fields, list) or len(set(fields)) != len(fields) or not required <= set(fields) or not isinstance(rows, list):
        raise ValueError("SEC exchange directory schema mismatch")
    members, aliases, excluded, exchanges = {}, collections.defaultdict(set), collections.Counter(), collections.Counter()
    for row in rows:
        if not isinstance(row, list) or len(row) != len(fields):
            raise ValueError("SEC exchange directory malformed row")
        r = dict(zip(fields, row))
        cik = str(r["cik"] or "").strip().zfill(10)
        name, ticker = r["name"], r["ticker"]
        exchange = str(r["exchange"] or "").strip()
        exchanges[exchange or "(unspecified)"] += 1
        if not exchange or exchange.upper().startswith("OTC") or exchange.upper() in {"NONE","UNKNOWN","OTHER","N/A"}:
            excluded["otc_or_unspecified_exchange"] += 1
            continue
        if not CIK.fullmatch(cik) or int(cik) == 0 or not isinstance(name,str) or not name.strip() or not isinstance(ticker,str) or not ticker.strip() or len(ticker)>32 or any(ord(ch)<32 for ch in ticker):
            excluded["malformed_identity"] += 1
            continue
        ticker = key(ticker)
        member = (cik, ticker, exchange.upper())
        if member in members:
            excluded["duplicate_association"] += 1
            continue
        aliases[ticker].add(cik)
        members[member] = {"cik":cik, "ticker":ticker, "name":name.strip(), "exchange":exchange}
    securities = []
    for (_,ticker,_), member in sorted(members.items()):
        member["mapping_status"] = ("unique_sec_exchange_ticker_match_current"
                                    if len(aliases[ticker]) == 1 else "ambiguous_sec_exchange_ticker")
        securities.append(member)
    ciks = sorted({r["cik"] for r in securities})
    if enforce_bounds and (not 2500 <= len(ciks) <= 12000 or not 4000 <= len(rows) <= 50000):
        raise ValueError("SEC directory count outside reviewed safety bounds")
    if len(securities)+sum(excluded.values()) != len(rows):
        raise RuntimeError("SEC directory row reconciliation mismatch")
    return {"schema_version":1, "source_url":SOURCE, "source_sha256":hashlib.sha256(blob).hexdigest(),
            "retrieved_at":observed or now(), "scope":SCOPE, "source_association_rows":len(rows),
            "listed_association_count":len(securities), "unique_listed_issuers":len(ciks),
            "exchange_association_counts":dict(exchanges), "excluded_association_counts":dict(excluded),
            "ambiguous_alias_count":sum(len(ids)>1 for ids in aliases.values()), "securities":securities}

def validate_directory(obj):
    if obj.get("schema_version") != 1 or obj.get("source_url") != SOURCE:
        raise ValueError("invalid stored SEC directory")
    if not re.fullmatch(r"[a-f0-9]{64}", obj.get("source_sha256","")):
        raise ValueError("invalid directory digest")
    ciks = {row["cik"] for row in obj["securities"]}
    if len(ciks) != obj.get("unique_listed_issuers") or not all(CIK.fullmatch(x) and int(x) for x in ciks):
        raise ValueError("stored directory denominator mismatch")
    return ciks

def cache_info(folder, cik):
    """Read one valid stored cache; distinguish observations from catalog coverage."""
    path = folder / "companyfacts" / (cik + ".json.gz")
    try:
        d = json.loads(gzip.decompress(path.read_bytes()))
        if d.get("cik") != cik or not isinstance(d.get("fields"), dict):
            return None
        retrieved = date(d["retrieved_at"])
        if retrieved.tzinfo is None or retrieved > dt.datetime.now(dt.timezone.utc):
            return None
        fields = d["fields"]
        state = ("supported_observations" if any(isinstance(fields.get(k),list) and fields[k]
                 for k in TAGS) else "no_supported_observations")
        return {"state": state, "current": has_current_catalog(d), "retrieved": retrieved}
    except (OSError, ValueError, EOFError, TypeError, KeyError, AttributeError):
        return None

def cache_state(folder, cik):
    info = cache_info(folder, cik)
    return info["state"] if info else None

def eligible_replacement(existing, candidate):
    """Upgrade only legacy caches, never replace current/newer or erase observations."""
    if not candidate or not candidate["current"]:
        return False
    if existing is None:
        return True
    return (not existing["current"] and candidate["retrieved"] > existing["retrieved"]
            and not (existing["state"] == "supported_observations"
                     and candidate["state"] == "no_supported_observations"))

def acquisition_queue(states, prior):
    """Reserve one of four attempts for catalog repairs while gaps remain."""
    due = lambda cik: not (prior.get(cik, {}).get("status") == "companyfacts_not_found"
                           and valid_recent(prior[cik].get("at"), 30))
    missing = sorted((c for c,v in states.items() if v is None and due(c)),
                     key=lambda c: (c in prior, c))
    upgrades = sorted((c for c,v in states.items() if v is not None and not v["current"] and due(c)),
                      key=lambda c: (c in prior, states[c]["retrieved"], c))
    queue = []
    # Interleave to prevent a continuously missing-only queue from starving upgrades.
    for offset in range(max((len(missing)+2)//3, len(upgrades))):
        queue.extend(missing[3*offset:3*offset+3])
        queue.extend(upgrades[offset:offset+1])
    return queue

def due_for_acquisition(existing, failure):
    """Recheck the refreshed local checkpoint before spending another SEC request."""
    if existing is not None and existing["current"]:
        return False
    return not (failure.get("status") == "companyfacts_not_found"
                and valid_recent(failure.get("at"), 30))

def new_facts(cik, stage):
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
    blob = request(url)
    data = json.loads(blob)
    if str(data["cik"]).zfill(10) != cik:
        raise ValueError("SEC companyfacts CIK mismatch")
    record = extract(data,url)
    record["source_sha256"] = hashlib.sha256(blob).hexdigest()
    path = stage / "companyfacts" / (cik + ".json.gz")
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(gzip.compress(json.dumps(record,separators=(",",":"),allow_nan=False).encode(),mtime=0))
    temporary.replace(path)
    if not eligible_replacement(None, cache_info(stage,cik)):
        path.unlink()
        raise ValueError("new cache readback verification failed")

def summarize(folder, directory, errors, attempts, acquired, provider_status, start, upgraded=0, skipped=0):
    if directory is None:
        return {"updated_at":now(),"status":"directory_unavailable","provider_status":provider_status,
                "scope":SCOPE,"failures":errors,"attempted_this_run":attempts,"new_cache_files_this_checkpoint":acquired,
                "skipped_satisfied_or_deferred_this_run":skipped}
    targets = validate_directory(directory)
    states = {cik:cache_info(folder,cik) for cik in sorted(targets)}
    supported = sorted(k for k,v in states.items() if v and v["state"] == "supported_observations")
    empty = sorted(k for k,v in states.items() if v and v["state"] == "no_supported_observations")
    missing = sorted(k for k,v in states.items() if v is None)
    upgrades = sorted(k for k,v in states.items() if v and not v["current"])
    failures = {cik: errors[cik] for cik in missing + upgrades if cik in errors}
    deferred = [cik for cik in missing if failures.get(cik,{}).get("status") == "companyfacts_not_found"
                and valid_recent(failures[cik].get("at"),30)]
    pending = sorted(set(missing)-set(deferred))
    upgrade_deferred = [cik for cik in upgrades if failures.get(cik,{}).get("status") == "companyfacts_not_found"
                        and valid_recent(failures[cik].get("at"),30)]
    return {"updated_at":now(),"status":"complete_available_caches" if not missing and not upgrades else
            "source_unavailable_with_gaps" if not pending and len(upgrade_deferred)==len(upgrades) else "partial",
            "provider_status":provider_status,"scope":SCOPE,"directory_source_url":SOURCE,
            "directory_source_sha256":directory["source_sha256"],"directory_retrieved_at":directory["retrieved_at"],
            "listed_association_count":directory["listed_association_count"],
            "unique_listed_issuers":len(targets),"cached_listed_issuers":len(supported)+len(empty),
            "issuers_with_supported_observations":len(supported),"cached_without_supported_observations":empty,
            "missing_cache_issuers":missing,"companyfacts_not_found_deferred":deferred,"pending_issuers":pending,
            "concept_catalog_current_issuers":len(supported)+len(empty)-len(upgrades),
            "concept_catalog_upgrade_pending_issuers":upgrades,
            "concept_catalog_upgrade_not_found_deferred":upgrade_deferred,
            "catalog_upgraded_files_this_checkpoint":upgraded,
            "skipped_satisfied_or_deferred_this_run":skipped,
            "failures":failures,"attempted_this_run":attempts,"new_cache_files_this_checkpoint":acquired,
            "cache_reused":len(supported)+len(empty)-acquired-upgraded,"elapsed_seconds":round(time.monotonic()-start)}

def git(*args):
    return subprocess.check_output(["git",*args],text=True).strip()

def publish(stage, directory, errors, attempts, provider_status, start, skipped=0):
    if os.getenv("GITHUB_ACTIONS") != "true":
        raise RuntimeError("writeback only permitted in disposable Actions checkout")
    for attempt in range(5):
        git("fetch","--depth=1","origin","main")
        git("reset","--hard","FETCH_HEAD")
        current = read(OUT/DIRECTORY)
        if directory is not None and (current is None or date(directory["retrieved_at"]) > date(current["retrieved_at"])):
            dump(OUT/DIRECTORY,directory)
            current = directory
        prior = read(OUT/STATUS,{})
        merged = dict(prior.get("failures",{}),**errors)
        acquired=0
        upgraded=0
        paths=[]
        tracked=set(git("ls-tree","-r","--name-only","HEAD","--","CapitalSignal/data/fundamentals/companyfacts").splitlines())
        for cache in sorted((stage/"companyfacts").glob("*.json.gz")):
            cik=cache.name.split(".")[0]
            # Recheck the exact fresh-head state after each push retry.
            existing = cache_info(OUT,cik) if f"CapitalSignal/data/fundamentals/companyfacts/{cache.name}" in tracked else None
            candidate = cache_info(stage,cik)
            if not eligible_replacement(None, candidate):
                raise ValueError("staging cache failed verification")
            if not eligible_replacement(existing, candidate):
                continue
            destination=OUT/"companyfacts"/cache.name
            destination.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(cache,destination)
            paths.append(str(destination))
            if existing is None:
                acquired+=1
            else:
                upgraded+=1
        report=summarize(OUT,current,merged,attempts,acquired,provider_status,start,upgraded,skipped)
        dump(OUT/STATUS,report)
        paths += [str(OUT/STATUS)] + ([str(OUT/DIRECTORY)] if current is not None else [])
        git("add","--",*paths)
        if git("diff","--cached","--name-only"):
            git("commit","-m","Publish SEC-listed fundamentals cache and catalog checkpoints")
            result=subprocess.run(["git","push","origin","HEAD:main"],capture_output=True,text=True)
            if result.returncode:
                if attempt==4:raise RuntimeError("publication rejected after bounded fresh-head retries")
                time.sleep((attempt+1)*3)
                continue
        print("SEC_LISTED_FUNDAMENTALS "+json.dumps({k:v for k,v in report.items() if k not in
              {"failures","missing_cache_issuers","pending_issuers","cached_without_supported_observations","companyfacts_not_found_deferred","concept_catalog_upgrade_pending_issuers","concept_catalog_upgrade_not_found_deferred"}},sort_keys=True),flush=True)
        return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit",type=int,default=1500)
    parser.add_argument("--max-seconds",type=int,default=2350)
    args=parser.parse_args()
    if os.getenv("GITHUB_ACTIONS")!="true" or not 1<=args.limit<=3000 or not 60<=args.max_seconds<=2600:
        parser.error("bounded disposable production runner required")
    start=time.monotonic()
    errors={};attempts=0;skipped=0;provider_status="available";directory=read(OUT/DIRECTORY)
    prior=read(OUT/STATUS,{}).get("failures",{})
    with tempfile.TemporaryDirectory(prefix="sec-listed-checkpoint-") as location:
        stage=pathlib.Path(location)
        try:
            if not directory or not valid_recent(directory["retrieved_at"],7):
                directory=parse_directory(request(SOURCE))
            targets=validate_directory(directory)
            states = {cik:cache_info(OUT,cik) for cik in targets}
            queue = acquisition_queue(states, prior)
            print("SEC_LISTED_QUEUE "+json.dumps({"issuer_denominator":len(targets),
                "due_missing_ciks":sum(states[c] is None for c in queue),
                "due_catalog_upgrades":sum(states[c] is not None for c in queue)}),flush=True)
            checkpoint = publish(stage,directory,errors,attempts,provider_status,start,skipped)
            for cik in queue:
                if attempts>=args.limit or time.monotonic()-start>=args.max_seconds:break
                # publish() fetches and resets to fresh main. The initial queue
                # can now contain completed or newly deferred work.
                existing = cache_info(OUT,cik)
                if not due_for_acquisition(existing, checkpoint.get("failures",{}).get(cik,{})):
                    skipped += 1
                    continue
                attempts+=1
                try:
                    new_facts(cik,stage)
                    if not eligible_replacement(existing, cache_info(stage,cik)):
                        (stage/"companyfacts"/(cik+".json.gz")).unlink(missing_ok=True)
                        raise ValueError("catalog upgrade would erase observations or replace newer cache")
                except urllib.error.HTTPError as exc:
                    errors[cik]={"at":now(),"status":"companyfacts_not_found" if exc.code==404 else "http_"+str(exc.code)}
                    if exc.code in (403,429):
                        provider_status="stopped_sec_provider_limit"
                        break
                except Exception as exc:
                    errors[cik]={"at":now(),"status":"failed","reason":str(exc)[:150]}
                if attempts%250==0:
                    checkpoint = publish(stage,directory,errors,attempts,provider_status,start,skipped)
                if attempts%100==0:
                    print("SEC_LISTED_PROGRESS "+json.dumps({"attempts":attempts,"staged_cache_files":len(list((stage/"companyfacts").glob("*.json.gz")))}),flush=True)
        except urllib.error.HTTPError as exc:
            provider_status="stopped_sec_provider_limit" if exc.code in (403,429) else "directory_http_"+str(exc.code)
        except KeyboardInterrupt:
            provider_status="interrupted_partial_checkpoint"
        except (ValueError,KeyError,TypeError,OSError) as exc:
            provider_status="directory_or_cache_error:"+str(exc)[:120]
        publish(stage,directory,errors,attempts,provider_status,start,skipped)

if __name__=="__main__":
    main()
