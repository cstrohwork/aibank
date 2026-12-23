#!/usr/bin/env python3
"""Independent OOXML-to-redacted-fact census/reconciliation, restricted raw local only."""
import argparse, collections, datetime, hashlib, json, pathlib, posixpath, re, zipfile
from decimal import Decimal
from xml.etree import ElementTree as ET

URL="https://www.eapf.org.uk/investment/~/media/6636A16B41214C5790595CBECA586E1F.ashx"
INDEX="https://www.eapf.org.uk/investment/companies-we-invest-in"
OGL="https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/"
DATE="2026-06-30"
GROUPS=("Equities","Fixed income","Other","Private markets  (incl. property)")
SHA=lambda b:hashlib.sha256(b).hexdigest()
M="{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R="{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"

def scan(path):
    with zipfile.ZipFile(path) as z:
        assert len(z.infolist())<=1000 and sum(x.file_size for x in z.infolist())<=120*1024*1024 and z.testzip() is None
        def xml(n):return ET.fromstring(z.read(n))
        strings=[]
        if "xl/sharedStrings.xml" in z.namelist():
            strings=["".join(t.text or "" for t in si.iter(M+"t")) for si in xml("xl/sharedStrings.xml")]
        rels={x.attrib["Id"]:x.attrib["Target"] for x in xml("xl/_rels/workbook.xml.rels")}
        tables={}
        for sheet in xml("xl/workbook.xml").find(M+"sheets"):
            target=rels[sheet.attrib[R+"id"]]
            target=target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("xl",target))
            rows={}
            for row in xml(target).find(M+"sheetData"):
                vals={}
                for cell in row:
                    addr=re.match(r"([A-Z]+)[0-9]+$",cell.attrib["r"]).group(1)
                    val=cell.findtext(M+"v","")
                    typ=cell.get("t")
                    if typ=="s" and val:val=strings[int(val)]
                    if typ=="inlineStr":val="".join(t.text or "" for t in cell.iter(M+"t"))
                    vals[addr]=val.strip()
                rows[int(row.attrib["r"])]=vals
            tables[sheet.attrib["name"]]=rows
    assert set(tables)=={"Lookthrough Holdings","Portfolio Holdings","Disclaimer"}
    disclaimer=" ".join(v for r in tables["Disclaimer"].values() for v in r.values())
    assert all(x in disclaimer for x in ("Open Government Licence","LPPI","third party data sources"))
    rows=tables["Lookthrough Holdings"];summary=tables["Portfolio Holdings"]
    assert rows[1]["B"]==summary[1]["B"]=="Environment Agency Pension Fund"
    assert [rows[2].get(x) for x in "ABCF GHI".replace(" ","")]==["ISIN","Issuer","Security Name","Country","Quantity","Market Value (£)","% of Pension Fund"]
    assert [summary[2].get(x) for x in "ABC"]==["Group","Portfolio","Market Value (£)"]
    positions=[];totals=[];groups=[];group=None
    for n,r in rows.items():
        if n<=2:continue
        a=r.get("A","")
        if a in GROUPS:
            assert group is None;group=a;groups.append(a);continue
        if a.startswith("Total"):
            assert a==("Total "+group+":" if group else "Total:")
            totals.append(dict(row=n,label=a,group=group,market_value_gbp_raw=r["H"],weight_fraction_raw=r["I"]))
            group=None;continue
        assert group and all(r.get(k) for k in "CGHI")
        positions.append(dict(row=n,group=group,reported_identifier=a or None,reported_issuer_name=r.get("B") or None,
                              reported_security_name=r["C"],reported_country=r.get("F") or None,quantity_raw=r["G"],
                              market_value_gbp_raw=r["H"],weight_fraction_raw=r["I"]))
    assert len(positions)==4871
    assert tuple(groups)==GROUPS and group is None and len(totals)==5 and totals[-1]["label"]=="Total:"
    summaries=[dict(row=n,source_label=r["A"],portfolio_name=r.get("B") or None,market_value_gbp_raw=r.get("C") or None) for n,r in summary.items() if n>2]
    assert summaries[-1]["source_label"]=="Total:"
    for t in totals:
        selected=[p for p in positions if t["group"] is None or p["group"]==t["group"]]
        assert abs(sum(Decimal(p["market_value_gbp_raw"]) for p in selected)-Decimal(t["market_value_gbp_raw"]))<=Decimal(".10")
    assert abs(Decimal(totals[-1]["market_value_gbp_raw"])-Decimal(summaries[-1]["market_value_gbp_raw"]))<=Decimal(".25")
    return positions,totals,summaries

def main():
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["descriptor","verify"]);p.add_argument("raw",type=pathlib.Path);p.add_argument("root",type=pathlib.Path);a=p.parse_args()
    raw=a.raw.read_bytes();assert 0<len(raw)<=10*1024*1024 and raw.startswith(b"PK")
    positions,totals,summary=scan(a.raw)
    dpath=a.root/"descriptor.json"
    if a.mode=="descriptor":
        desc=dict(bytes=len(raw),sha256=SHA(raw),source_url=URL,source_index_url=INDEX,license_url=OGL,portfolio_as_of_date=DATE,
                  expected_lookthrough_rows=len(positions),retrieved_at="2026-12-23T06:07:13+00:00",prior_raw_artifact_id=17633621031,prior_release_sha256="e142e3f00eadeb5e02a77b0e7fbb5ed22bb706e2c03db7d97a8ced99900709af",prior_release_manifest_superseded=True,recovery_source_requests=0,
                  original_public_filing_date=None,latest_position_specific_amendment_date=None)
        assert desc["sha256"]=="17d8547179983d184eac83a40e26d3bf665775616c625ebf5531856eb9bd9224"
        dpath.write_text(json.dumps(desc,sort_keys=True,indent=2)+"\n")
        return
    d=json.loads(dpath.read_text());assert d["sha256"]=="17d8547179983d184eac83a40e26d3bf665775616c625ebf5531856eb9bd9224"==SHA(raw) and d["bytes"]==len(raw) and d["portfolio_as_of_date"]==DATE
    receipt=json.loads((a.root/"receipt.json").read_text());m_path=a.root/"staged"/receipt["manifest_path"]
    assert SHA(m_path.read_bytes())==receipt["manifest_sha256"]
    m=json.loads(m_path.read_text());base=m_path.parent
    assert set(m["files"])=={"source.json","source_documents.jsonl","entities.jsonl","positions.jsonl","securities.jsonl","quarantine.jsonl"}
    for fn,meta in m["files"].items():
        data=(base/fn).read_bytes()
        assert SHA(data)==meta["sha256"] and len(data)==meta["bytes"]
    facts=json.loads((base/"source.json").read_text())
    assert facts["descriptor"]==d and facts["lookthrough_rows"]==positions and facts["lookthrough_totals"]==totals and facts["portfolio_summary_rows_nonadditive"]==summary
    stage=[json.loads(x) for x in (base/"positions.jsonl").read_text().splitlines()]
    assert len(stage)==len(positions)==d["expected_lookthrough_rows"]==receipt["counts"]["positions"]==receipt["counts"]["quarantined"]
    assert len({p["position_id"] for p in stage})==len(stage)
    for p,q in zip(positions,stage):
        assert q["source_row"]==p["row"] and q["source_group"]==p["group"]
        assert all(q[b]==p[c] for b,c in [("reported_isin","reported_identifier"),("reported_issuer_name","reported_issuer_name"),("reported_security_name","reported_security_name"),("reported_country","reported_country")])
        assert Decimal(q["reported_quantity"])==Decimal(p["quantity_raw"]) and Decimal(q["market_value"])==Decimal(p["market_value_gbp_raw"])
        assert Decimal(q["pct_portfolio"])==100*Decimal(p["weight_fraction_raw"])
        assert q["portfolio_as_of_date"]==DATE and q["market_value_currency"]=="GBP"
        assert all(q[k] is None for k in ("shares","native_currency","original_public_filing_date","latest_position_specific_amendment_date","trade_date","ultimate_parent_id"))
    assert not list(a.root.rglob("*.xlsx")) and receipt["canonical_eligible_rows"]==0
    result=dict(raw_digest=d["sha256"],redacted_manifest_sha256=receipt["manifest_sha256"],exact_row_matches=len(stage),
                groups=dict(collections.Counter(p["group"] for p in positions)),totals_matched=len(totals),
                nonadditive_summary_matches=len(summary),differences=0,original_workbook_retained_in_artifact=False,
                canonical_merge_performed=False,throughput_scope="one published quarter workbook; no market denominator")
    (a.root/"independent-raw-verification.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")

if __name__=="__main__":main()
