#!/usr/bin/env python3
"""FI raw manager/fund identity and overlapping instrument scopes, aggregate-only."""
import argparse,collections,hashlib,io,json,re
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
PINS=("e66502e7b2782dfe38c6fa80e405cd26ff554c2e5c44c6c4b9a9ca5a95895cf2","5dc710b9d9091fcd3851b511c20598aaf4ef1eb41389319046bb0d8f10a1a7ae")
D="2026-03-31"
sha=lambda b:hashlib.sha256(b).hexdigest()
def tag(e):return e.tag.rsplit("}",1)[-1]
def norm(v):return (v or "").strip() or None
def letters(v):return "".join(str(ord(c)-55) if c.isalpha() else c for c in v)
def valid_lei(v):return bool(v and re.fullmatch(r"[A-Z0-9]{18}[0-9]{2}",v) and int(letters(v))%97==1)
def valid_isin(v):
    if not v or not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]",v):return False
    return sum(sum(divmod(int(c)*(1+i%2),10)) for i,c in enumerate(reversed(letters(v))))%10==0
def pin(p,h):
    with p.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==h
def get_d(e):return {tag(q):norm(q.text) for q in e}
def main():
    ap=argparse.ArgumentParser()
    for n in ("fi","pointers","out"):ap.add_argument(n,type=Path)
    ap.add_argument("--private-pointers",type=Path)
    a=ap.parse_args()
    for p,h in zip((a.fi,a.pointers),PINS):pin(p,h)
    c=collections.Counter();facts=collections.Counter();groups=collections.defaultdict(set);fundsec=collections.Counter();rawgroups=collections.defaultdict(set)
    with ZipFile(a.pointers) as z:
        assert z.testzip() is None
        ptr={}
        for l in z.open("combined910-private-pointers.jsonl"):
            r=json.loads(l);assert not r["canonical_eligible"] and r["fi_position_id"] not in ptr;ptr[r["fi_position_id"]]=r
    assert len(ptr)==16990
    with ZipFile(a.fi) as z:
        p=next(n.rsplit("/",1)[0] for n in z.namelist() if n.endswith("/positions.jsonl"))
        entities={}
        for l in z.open(p+"/entities.jsonl"):
            e=json.loads(l);k=e["entity_observation_id"];assert k not in entities and e["canonical_entity_id"] is None and e["ultimate_parent_id"] is None;entities[k]=e
        fund={e["source_member"]:e for e in entities.values() if e["entity_type"]=="reported_ucits_fund"}
        mgr={k:e for k,e in entities.items() if e["entity_type"]=="reported_fund_management_company"}
        assert len(fund)==711 and len(mgr)==82
        raw=ZipFile(io.BytesIO(z.read(p+"/source.zip")));assert len(raw.namelist())==711 and raw.testzip() is None
        raw_identity={}; manager_id_lei=collections.defaultdict(set);lei_id=collections.defaultdict(set);fund_id_isin=collections.defaultdict(set);fund_isin_id=collections.defaultdict(set);fund_id_manager=collections.defaultdict(set);manager_names=collections.defaultdict(set)
        for n in raw.namelist():
            b=raw.read(n);f=fund[n];assert sha(b)==f["source_member_sha256"]
            root=ET.fromstring(b)
            report=next(x for x in root if tag(x)=="Rapportinformation")
            assert get_d(report)["Kvartalsslut"]==D==f["portfolio_as_of_date"]
            md=get_d(next(x for x in root if tag(x)=="Bolagsinformation"));fd=get_d(next(x for x in root if tag(x)=="Fondinformation" and len(x)))
            m=mgr[f["reported_manager_observation_id"]]
            mi,lei,fi,fisin=md.get("Fondbolag_institutnummer"),md.get("Fondbolag_LEI-kod"),fd.get("Fond_institutnummer"),fd.get("Fond_ISIN-kod")
            pairs=[(mi,m["reported_fi_institute_number"]),(lei,m["reported_lei"]),(md.get("Fondbolag_namn"),m["reported_name"]),(fi,f["reported_fi_institute_number"]),(fisin,f["reported_fund_isin"]),(fd.get("Fond_namn"),f["reported_name"])]
            assert all(norm(x)==norm(y) for x,y in pairs)
            facts["raw_identity_literal_checks"]+=len(pairs)
            c["raw_fund_members_verified"]+=1
            c["raw_period_checks"]+=1
            c["valid_fund_isin_members"]+=valid_isin(fisin)
            c["valid_manager_lei_members"]+=valid_lei(lei)
            if mi and lei:manager_id_lei[mi].add(lei);lei_id[lei].add(mi)
            if mi:manager_names[mi].add(md.get("Fondbolag_namn"))
            if fi and fisin:fund_id_isin[fi].add(fisin);fund_isin_id[fisin].add(fi)
            if fi and mi:fund_id_manager[fi].add(mi)
            raw_identity[n]=(mi,lei,fi,fisin,f["entity_observation_id"],m["entity_observation_id"])
        confmi={k for k,v in manager_id_lei.items() if len(v)>1};conflei={k for k,v in lei_id.items() if len(v)>1};conffi={k for k,v in fund_id_isin.items() if len(v)>1}|{k for k,v in fund_id_manager.items() if len(v)>1};confisin={k for k,v in fund_isin_id.items() if len(v)>1}
        c.update({"manager_institute_multilei":len(confmi),"manager_lei_multiinstitute":len(conflei),"fund_institute_multiple_isins_or_managers":len(conffi),"fund_isin_multiple_institutes":len(confisin),"manager_names_vary":sum(len(v)>1 for v in manager_names.values())})
        selected={};seen=set()
        for l in z.open(p+"/positions.jsonl"):
            r=json.loads(l);c["all_stage_rows"]+=1
            mi,lei,fi,fs,holder,manager=raw_identity[r["source_member"]]
            assert r["holder_observation_id"]==holder and r["reported_manager_observation_id"]==manager and r["portfolio_as_of_date"]==D
            s=r["reported_isin"];pid=r["position_id"]
            if s and mi and fi:
                groups[(mi,s)].add(fi);fundsec[(mi,fi,s)]+=1
            if pid not in ptr:continue
            q=ptr[pid];assert pid not in seen and q["fi_source_row"]==r["source_row"] and q["fi_member_sha256"]==r["source_member_sha256"];seen.add(pid)
            selected[pid]=(mi,lei,fi,fs,s,bool(q["sec_source_ordinals"]))
        assert seen==set(ptr) and c["all_stage_rows"]==116720
        kpi=collections.Counter();smoke=collections.defaultdict(collections.Counter);passes=set();positive=set();private=[]
        known={"US0378331005":"AAPL","US67066G1040":"NVDA","US78409V1044":"SPGI","US49271V1008":"KDP"}
        for pid,(mi,lei,fi,fs,s,pos) in selected.items():
            if not pos:continue
            positive.add(pid)
            ok=bool(mi and fi and valid_lei(lei) and valid_isin(fs) and mi not in confmi and lei not in conflei and fi not in conffi and fs not in confisin)
            duplicate=fundsec[(mi,fi,s)]>1
            overlap=len(groups[(mi,s)])>1
            kpi["source_witness_rows"]+=1;kpi["complete_unambiguous_reported_regulatory_id_pair"]+=ok
            kpi["same_fund_security_repeat_rows"]+=duplicate;kpi["other_fund_same_manager_security_rows"]+=overlap
            good=ok and not duplicate
            kpi["source_id_pair_and_unique_fund_security"]+=good
            kpi["source_id_pair_unique_fund_security_other_funds_present"]+=good and overlap
            kpi["source_id_pair_unique_fund_security_no_other_funds"]+=good and not overlap
            if good:
                passes.add(pid)
                q=ptr[pid]
                private.append({"fi_position_id":pid,"fi_member_sha256":q["fi_member_sha256"],"fi_source_row":q["fi_source_row"],"portfolio_as_of_date":D,"reported_manager_fi_institute":mi,"reported_manager_lei":lei,"reported_fund_fi_institute":fi,"reported_fund_isin":fs,"reported_security_isin":s,"same_manager_other_fund_security":overlap,"source_witness_pointer_package_sha256":PINS[1],"canonical_eligible":False,"parent_aggregation_eligible":False})
            if s in known:smoke[known[s]]["source_witness_rows"]+=1;smoke[known[s]]["source_id_pair_and_unique_fund_security"]+=good
        assert len(positive)==14096
        kpi["source_identity_review_hold"] = len(positive)-len(passes)
        result={"schema":"fi_march_reporter_source_identity_scope_r72","portfolio_date":D,"source_artifact_sha256":PINS[0],"pointer_package_sha256":PINS[1],"raw_manager_entities":len(mgr),"raw_fund_entities":len(fund),"counts":dict(c),"fact_counts":dict(facts),"positive_pointer_scope_counts":dict(kpi),"test_issuer_counts":{s:dict(smoke[s]) for s in known.values()},"canonical_admission":0,"canonical_writes":0,"source_requests":0,"scope":"Source regulatory IDs, raw portfolio dates and fund/security overlap only. FI institute number and checksum-valid LEI/ISIN are reported literals not master admission, no parent or beneficial inference. Other funds of same manager cannot be added or treated as firm holdings. Pass counts nonadditive subset of existing source-only witnesses."}
        if a.private_pointers:
            payload="".join(json.dumps(r,sort_keys=True,separators=(",",":"))+"\n" for r in sorted(private,key=lambda r:r["fi_position_id"]))
            a.private_pointers.write_text(payload)
            result["private_source_scope_pointer_sha256"]=sha(payload.encode())
            result["private_source_scope_pointer_rows"]=len(private)
        a.out.write_text(json.dumps(result,sort_keys=True,indent=2)+"\n");print(json.dumps(result,sort_keys=True))
if __name__=="__main__":main()
