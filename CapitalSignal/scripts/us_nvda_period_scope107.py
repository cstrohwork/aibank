"""Private US filing-period exceptions. Never substitute diagnostic amounts for held TTM."""
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
import json
import sqlite3
import sys
from time import perf_counter

sys.path.insert(0,str(Path(__file__).resolve().parent))
from us_source_crosswalk_scope106 import DB, REV, PINS, RECEIPT, cache_index, check, digest, line, read

CIK = "0001045810"
END = "2026-10-25"
ASOF = "2026-12-27"
WHY = "hold_quarter_sum_difference"
DA = "depreciation_amortization"
OP = "operating_income"
GP = "gross_profit"
TAGS = {"revenue":("Revenues","Revenue"), GP:("GrossProfit","Gross profit"),
        OP:("OperatingIncomeLoss","Operating income"),
        DA:("DepreciationDepletionAndAmortization","Depreciation and amortization")}
DEPS = {"revenue":["revenue"],GP:[GP],OP:[OP],"gross_margin":[GP,"revenue"],
        "operating_margin":[OP,"revenue"],"operating_income_plus_da_proxy":[OP,DA]}
VINTAGES = {
    "original":(2026,"2025-01-27",("25-000116","25-000209","25-000230")),
    "comparative":(2027,"2025-01-27",("26-000052","26-000075","26-000101")),
    "current":(2027,"2026-01-26",("26-000052","26-000075","26-000101"))}


def point(index,metric,begin,end,acc,fy,fp):
    matches = [(fid,i,r) for fid,(i,r) in index.items() if r["metric"]==metric and
               r["start_date"]==begin and r["end_date"]==end and r["accession"]==CIK+"-"+acc]
    check(len(matches)==1,"ambiguous or absent fact")
    fid,i,r = matches[0]
    check(r["cik"]==CIK and r["tag"]==TAGS[metric][0] and r["taxonomy"]=="us-gaap"
          and r["unit"]=="USD" and r["form"]==("10-K" if fp=="FY" else "10-Q")
          and r["fiscal_year"]==fy and r["fiscal_period"]==fp and end<r["filed"]<=ASOF
          and r["value"].is_integer() and abs(r["value"])<2**53,"fiscal basis")
    return dict(fact_id=fid,ordinal=i,fact=r)


def locate(index,metric):
    paths = {"annual":point(index,metric,"2025-01-27","2026-01-25","26-000021",2026,"FY")}
    for label,(fy,start,accs) in VINTAGES.items():
        first = date.fromisoformat(start)
        for n,acc in enumerate(accs,1):
            end = (first+timedelta(days=91*n-1)).isoformat()
            names = {"q1":start} if n==1 else {("h1" if n==2 else "nine"):start}
            if metric!=DA and n>1:
                names["q"+str(n)] = (first+timedelta(days=91*(n-1))).isoformat()
            for kind,begin in names.items():
                paths[label+"."+kind] = point(index,metric,begin,end,acc,fy,"Q"+str(n))
    return paths


def filed_cell(table,metric,path,leg):
    f = path["fact"]
    rows = table["rows"]
    headers = [x["text"] for x in rows[0]]
    ends = [x["text"] for x in rows[1]]
    annual = leg=="annual"
    expected = ["12 Months Ended"] if annual else (
        ["9 Months Ended"] if metric==DA else ["3 Months Ended","9 Months Ended"])
    dates = ["Oct. 25, 2026","Oct. 26, 2025"]
    check("USD ($)" in headers[0] and "$ in Millions" in headers[0] and headers[1:]==expected
          and ends==(["Jan. 25, 2026","Jan. 26, 2025","Jan. 28, 2024"] if annual
                     else dates*len(expected)), "filed headers")
    n = 1 if annual else {"current.q3":1,"comparative.q3":2,
        "current.nine":len(ends)-1,"comparative.nine":len(ends)}[leg]
    indices = [j for j,row in enumerate(rows) if row[0]["text"]==TAGS[metric][1]]
    check(len(indices)==1,"filed label")
    i, = indices
    raw = rows[i][n]["text"]
    check(int(raw.removeprefix("$ ").replace(",",""))*1000000==f["value"] and
          f["accession"].replace("-","") in table["source_url"],"filed amount or accession")
    return dict(row=i,column=n,text=raw,scale=1000000,url=table["source_url"],
                rows_sha256=digest(line(rows)))


def bind(db,facts,filing):
    check(facts["cik"]==filing["cik"]==CIK and
          filing["quarterly_history"]["source_sha256"]==PINS[CIK][0],"source pair")
    index = cache_index(facts)
    sql = {digest(line(dict(r))):dict(r) for r in db.execute("SELECT * FROM fact WHERE cik=?",(CIK,))}
    result = {}
    for name in TAGS:
        series = result[name] = locate(index,name)
        history = filing["quarterly_history"]["history"][name]
        for leg,x in series.items():
            f = x["fact"]
            raw = facts["fields"][name][x["ordinal"]]
            check(type(raw["val"]) is int and raw["val"]==f["value"] and
                  line(sql[x["fact_id"]])==line(f),"source fact")
            if leg.startswith(("current.q","comparative.q")):
                matches = [i for i,r in enumerate(history) if r==raw]
                check(len(matches)==1,"normalized history")
                x["history_ordinal"] = matches[0]
            if leg not in ("annual","current.nine","comparative.nine","current.q3","comparative.q3"):
                continue
            freq = "annual" if leg=="annual" else "quarterly"
            statement = "cash_flow" if name==DA else "income_statement"
            p = filing["periods"][freq]
            tab = p["statements"][statement]
            observed = db.execute("SELECT * FROM filed_statement WHERE cik=? AND period_type=? "
                "AND statement=?",(CIK,freq,statement)).fetchall()
            check(len(observed)==1 and tuple(observed[0])==(CIK,freq,statement,f["accession"],
                  f["form"],p["period_end"],f["filed"],tab["title"],tab["source_url"],
                  json.dumps(tab["rows"],separators=(",",":"))) and
                  p["period_end"]==("2026-01-25" if freq=="annual" else END) and
                  p["accession"]==f["accession"] and p["filed"]==f["filed"],"SQL filed identity")
            x["cell"] = filed_cell(tab,name,x,leg)
    return result


def differences(series):
    v = {k:int(x["fact"]["value"]) for k,x in series.items()}
    for k in v:
        if k.startswith("original."):
            check(v[k]==v[k.replace("original.","comparative.")],"comparative drift")
    parts = {}
    for label in VINTAGES:
        data = {k.split(".")[1]:value for k,value in v.items() if k.startswith(label+".")}
        if "q2" in data:
            h = data["q1"]+data["q2"]-data["h1"]
            q = data["h1"]+data["q3"]-data["nine"]
            parts[label] = dict(q1_plus_q2_minus_h1=h,h1_plus_q3_minus_nine=q,
                                quarters_minus_nine=h+q)
        else:
            parts[label] = dict(discrete_test=None,reason="cumulative_only_after_q1")
    return parts


def exclusions(decisions,body,series):
    check(len(decisions)==608 and sum(x["slot"] is None for x in decisions)==316
          and all(x["value"] is None and x["exportable"] is False for x in decisions),"ledger")
    held = {}
    for i,x in enumerate(decisions):
        if x["reason"]!=WHY:
            continue
        k = x["key"]
        name = k[3]
        check(name in DEPS and name not in held and k==[CIK,"ttm",END,name,"actual",ASOF,
              "cs227-actual-metric-batch-1.1.0"] and x["slot"] is None and not x["operand_ids"],
              "held decision")
        held[name] = dict(index=i,decision=x,components=DEPS[name])
    check(held.keys()==DEPS.keys(),"hold coverage")
    check(body["cik"]==CIK and len(body["rows"])==73 and
          not any(r["key"][:5]==x["decision"]["key"][:5] for r in body["rows"]
                  for x in held.values()),"held key selected")
    control, = [r for r in body["rows"] if r["key"][:5]==[CIK,"ttm",END,DA,"actual"]]
    a = series[DA]
    def value(k):
        return a[k]["fact"]["value"]

    check(control["method"]=="four_contiguous_quarters" and control["start_date"]=="2025-10-27"
          and control["unit"]==control["currency"]=="USD" and
          control["value"]==value("annual")+value("current.nine")-value("comparative.nine"),
          "D&A control")
    return held


def build(sql,cache,pack,out):
    check(digest(sql.read_bytes())==DB,"SQL digest")
    meta = read(pack/"receipt.json",RECEIPT)
    check(meta["sql"]==DB and meta["approved"] is False,"grant")
    def member(file):
        return read(pack/file,meta["files"][file])
    facts = read(cache/"companyfacts"/(CIK+".json.gz"),PINS[CIK][0])
    filed = read(cache/"filed_statements"/(CIK+".json"),PINS[CIK][1])
    with closing(sqlite3.connect(sql.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        check(db.execute("SELECT * FROM snapshot_contract").fetchall()==[(1,"3.0",REV)],"contract")
        db.row_factory = sqlite3.Row
        series = bind(db,facts,filed)
    held = exclusions(member("decisions.json"),member(CIK+".metric-body.json"),series)
    deltas = {k:differences(v) for k,v in series.items()}
    for key in ("revenue",GP,OP):
        d = deltas[key]
        check(not any(d["original"].values()) and d["current"]["quarters_minus_nine"]!=0,
              "reassess exception")
    files = {}
    out.mkdir(mode=0o700)
    for name,obj in (("sources",series),("residuals",deltas),("holds",held)):
        raw = line(obj)
        (out/(name+".json")).write_bytes(raw)
        files[name+".json"] = digest(raw)
    points = [x for group in series.values() for x in group.values()]
    check(len(points)==len({p["fact_id"] for p in points})==58 and
          sum("history_ordinal" in x for x in points)==20 and
          sum("cell" in x for x in points)==18,"source coverage")
    summary = dict(schema="cs227-nvda-period-107.1",cik=CIK,currency="USD",as_of=ASOF,
        period_end=END,sql=DB,cache=PINS[CIK],parent=RECEIPT,files=files,held=len(held),
        facts=len(points),cells=sum("cell" in x for x in points),
        normalized=sum("history_ordinal" in x for x in points),admitted=0,grants=0,exports=0)
    (out/"receipt.json").write_bytes(line(summary))
    return summary


if __name__=="__main__":
    start = perf_counter()
    print(build(*map(Path,sys.argv[1:])))
    print(perf_counter()-start)
