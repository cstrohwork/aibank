#!/usr/bin/env python3
"""FI Sweden public quarterly UCITS holdings, source observations only (#20 -> #75).
Preserve instrument units, fund vs manager, report-vintage dates and reported SEK
valuation separately from instrument currency; no inferred shares/equity/parent.
"""
from __future__ import annotations
import argparse, collections, hashlib, json, re, zipfile
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
import stat
from xml.etree import ElementTree as ET
from international_ownership_stage import (
    StageError, finalized_bundle, iso_timestamp, sha256_bytes, stable_id, valid_isin
)

SOURCE = "se_fi_ucits_quarterly"
INDEX = "https://www.fi.se/en/vara-register/fund-holdings/quarterly-fund-holdings/"
SCOPE = "https://www.fi.se/en/vara-register/fund-holdings/"
LICENSE = "https://www.fi.se/en/about-fi/about-fi.se/open-data/"
VALUATION = "https://www.fi.se/contentassets/38aa28b209b24936a8813e192384eb5b/anvisning3_innehavsrapp_inv-fond_fffs1310.pdf"
NS = "{http://schemas.fi.se/publika/vardepappersfonder/20200331}"
ASSET_TYPES = {"ÖverlåtbartVärdepapper","DerivatinstrumentSamtTeknikerOchInstrument","Penningmarknadsinstrument","Fondandel"}
MAX_ZIP=10*1024*1024
MAX_UNCOMPRESSED=160*1024*1024
MAX_MEMBERS=1000
MAX_XML=5*1024*1024
MAX_ROWS=175000
REVIEWED_MIXED_2025Q2_SHA="b0d59ee3cf6ff2253bc45083e833a16232755ae2af9835e35e77e2dc266b99ab"
REVIEWED_DUPLICATE_FUNDS={"60423","60424","60638","60667"}

def field(node, name, required=False):
    v = node.findtext(NS+name, default="").strip()
    if required and not v:
        raise StageError("empty required FI field: "+name)
    return v or None

def number(node, name, required=False):
    v = field(node,name,required)
    if v is None:return None
    try:
        d=Decimal(v)
        if not d.is_finite():raise InvalidOperation
    except InvalidOperation as e:raise StageError("nonfinite or invalid FI numeric field: "+name) from e
    return format(d,"f")

def member_timestamp(member):
    # FI documentation: archive name identifies most recently *reported* file;
    # member filenames also report file timestamps. Source strings are not
    # evidence of when the report became public or when a position changed.
    match=re.fullmatch(r".+_(\d+)_VPFO_(\d{4}Q[1-4])_(\d{4}-\d{2}-\d{2} \d{2}\.\d{2})\.xml",member.replace("\\","/").split("/")[-1])
    if not match:raise StageError("unrecognized public FI fund file name")
    datetime.strptime(match.group(3),"%Y-%m-%d %H.%M")
    return match.groups()

def _reviewed_mixed_members(z, policy):
    """Exact archive-specific source census, never extract member paths.
    Directory entries are metadata; identical XML bytes retained as aliases.
    All distinct same-fund reports preserved, never asserted as amendments.
    """
    asof, quarter_expected, entries, dirs_expected, files_expected, unique_expected, fund_expected, rows_expected, duplicate_funds, alias_rows = policy
    items=z.infolist()
    if len(items)!=entries or sum(x.file_size for x in items)>MAX_UNCOMPRESSED or len({x.filename for x in items})!=len(items):
        raise StageError("reviewed mixed archive membership changed")
    dirs={i.filename for i in items if i.is_dir()}; files=[]; seen_paths=set()
    for i in items:
        n=i.filename
        if n.startswith(("/", "\\")) or ".." in n or ":" in n or "\x00" in n or i.flag_bits&1 or stat.S_ISLNK(i.external_attr>>16):
            raise StageError("unsafe archive member")
        parts=n.replace("\\","/").rstrip("/").split("/")
        if any(not p or p=="." for p in parts):raise StageError("unsafe member components")
        if i.is_dir():
            if len(parts)!=1 or i.file_size!=0 or not any(j.filename.startswith(n) and not j.is_dir() for j in items):
                raise StageError("unrecognized directory entry")
            continue
        if len(parts)!=2 or not n.endswith(".xml") or not 0<i.file_size<=MAX_XML or ("/" in n and parts[0]+"/" not in dirs):
            raise StageError("unrecognized mixed report member")
        key="/".join(parts)
        if key in seen_paths:raise StageError("normalized member collision")
        seen_paths.add(key)
        files.append(i)
    if len(dirs)!=dirs_expected or len(files)!=files_expected:raise StageError("reviewed mixed directory/XML count changed")
    groups=collections.defaultdict(list); hashes=collections.defaultdict(list); unique=[]; rows=0
    for m in files:
        raw=z.read(m)
        if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():raise StageError("unsafe XML")
        r=ET.fromstring(raw); f=r.find(NS+"Fondinformation"); manager=r.find(NS+"Bolagsinformation")
        if r.tag!=NS+"VärdepappersfondInnehav" or r.findtext(NS+"Rapportinformation/"+NS+"Kvartalsslut")!=asof:
            raise StageError("mixed XML date/schema mismatch")
        fund=field(f,"Fond_institutnummer",True); file_fund,quarter,ts=member_timestamp(m.filename)
        folder=m.filename.replace("\\","/").split("/")[0]
        g=re.fullmatch(r".+_(\d+)_(\d{4}-\d{2}-\d{2} \d{2}\.\d{2})",folder)
        if not g or g[1]!=field(manager,"Fondbolag_institutnummer",True) or file_fund!=fund or quarter!=quarter_expected:
            raise StageError("mixed archive source identity conflict")
        h=sha256_bytes(raw); count=len(f.findall(NS+"FinansiellaInstrument/"+NS+"FinansielltInstrument"))
        entry={"source_member":m.filename,"source_member_sha256":h,"source_member_report_timestamp_text":ts,"reported_fund_number":fund,"source_instrument_rows":count}
        groups[fund].append(entry); hashes[h].append(entry); rows+=count
        if len(hashes[h])==1:unique.append(m)
    duplicates={k:v for k,v in groups.items() if len(v)>1}
    aliases={k:v for k,v in hashes.items() if len(v)>1}
    if (len(groups)!=fund_expected or set(duplicates)!=duplicate_funds or any(len(v)!=2 for v in duplicates.values())
        or len(unique)!=unique_expected or rows!=rows_expected):
        raise StageError("reviewed mixed report identity census differs")
    if alias_rows:
        if len(aliases)!=1 or sum(len(v) for v in aliases.values())!=2 or next(iter(aliases.values()))[0]["reported_fund_number"]!="60424" or next(iter(aliases.values()))[0]["source_instrument_rows"]!=alias_rows:
            raise StageError("reviewed identical report alias differs")
    elif aliases:
        raise StageError("unexpected identical report alias")
    return unique,{"archive_directory_entries":dirs_expected,"archive_xml_member_occurrences":files_expected,"distinct_xml_payloads":unique_expected,
        "distinct_reported_fund_numbers":fund_expected,"raw_member_instrument_row_occurrences":rows_expected,
        "identical_xml_alias_row_occurrences_not_recounted":alias_rows,"distinct_payload_instrument_rows":rows_expected-alias_rows,
        "duplicate_fund_report_groups":duplicates,"identical_xml_aliases":aliases}

def reviewed_mixed_members(z):
    return _reviewed_mixed_members(z,("2025-06-30","2025Q2",753,48,705,704,701,111950,REVIEWED_DUPLICATE_FUNDS,117))

def reviewed_mixed_members_2025q1(z):
    return _reviewed_mixed_members(z,("2025-03-31","2025Q1",745,47,698,697,694,111117,REVIEWED_DUPLICATE_FUNDS,118))

REVIEWED_MIXED_2024Q4_SHA="8177d66b7c47df2e5221525e7e0f96bc1f55fb0db82f1864c082a6ee6eb2fd93"
def reviewed_mixed_members_2024q4(z):
    return _reviewed_mixed_members(z,("2024-12-31","2024Q4",754,47,707,707,704,110871,{"60423","60667","60638"},0))

REVIEWED_MIXED_2024Q3_SHA="83d5e4a51325226661489d94498bc4b68891b5668039b04d1b167aede0b89cc7"
def reviewed_mixed_members_2024q3(z):
    return _reviewed_mixed_members(z,("2024-09-30","2024Q3",747,48,699,699,696,111408,{"60423","60667","60638"},0))

REVIEWED_MIXED_2024Q2_SHA="f57db12ea3945fef2d7fa1918b7e43f0773ada72c8ef312d693dc540d72b1ca7"
def reviewed_mixed_members_2024q2(z):
    return _reviewed_mixed_members(z,("2024-06-30","2024Q2",751,51,700,700,697,111748,{"60423","60667","60638"},0))

REVIEWED_MIXED_2024Q1_SHA="c9e4dc15464b65ed8a1b1f831eb959d99d563e1997657fd6dcd5cfc9c55e33bf"
REVIEWED_EMPTY_2024Q1={"51934":("7249055","7288587","-39532"),"60962":("802155","833799","-31645"),"51066":("0","0","0")}
def reviewed_mixed_members_2024q1(z):
    return _reviewed_mixed_members(z,("2024-03-31","2024Q1",761,50,711,711,708,112489,{"60423","60667","60638"},0))

def reviewed_empty_2024q1(fund, nav, cash, other):
    reviewed=REVIEWED_EMPTY_2024Q1.get(fund)
    return reviewed is not None and None not in (nav,cash,other) and tuple(Decimal(v) for v in (nav,cash,other))==tuple(Decimal(v) for v in reviewed)

def verified_manifest(path, expected_sha):
    m=json.loads((path/"manifest.json").read_text())
    if m["source_sha256"]!=expected_sha or m["canonical_merge_performed"] is not False:
        raise StageError("invalid stage manifest")
    for name,e in m["files"].items():
        p=path/name
        h=hashlib.sha256(); count=0
        with p.open("rb") as f:
            for line in (f if name.endswith(".jsonl") else iter(lambda:f.read(1024*1024),b"")):
                h.update(line)
                if name.endswith(".jsonl"):count+=1
        if h.hexdigest()!=e["sha256"] or p.stat().st_size!=e["bytes"] or (name.endswith(".jsonl") and count!=e["rows"]):
            raise StageError("immutable bundle checksum/count mismatch: "+name)
    return m

def parse(raw_path, descriptor):
    raw=raw_path.read_bytes()
    if not 0<len(raw)<=MAX_ZIP or len(raw)!=descriptor["source_bytes"] or sha256_bytes(raw)!=descriptor["source_sha256"]:
        raise StageError("source vintage differs or source budget exceeded; retain separately and review")
    retrieved=iso_timestamp(descriptor["retrieved_at"],field="retrieved_at")
    asof=date.fromisoformat(descriptor["portfolio_as_of_date"]).isoformat()
    source_id=stable_id("source",SOURCE,descriptor["source_url"],descriptor["source_sha256"])
    if not descriptor["source_url"].startswith("https://www.fi.se/FondInnehavLista/download?filnamn=Fondinnehav_"):
        raise StageError("unexpected FI origin")
    attribution="Source: Finansinspektionen (FI), portfolio date "+asof+"; archive observed "+retrieved[:10]
    managers={}; manager_variants=collections.defaultdict(set); funds={}; positions=[]; securities={}; quarantines=[]; counters=collections.Counter()
    smokes=[]; class_counts=collections.Counter(); ccy_counts=collections.Counter(); issuer_countries=collections.Counter()
    with zipfile.ZipFile(raw_path) as z:
        reviewed_q1=descriptor["source_sha256"]=="4ffd19d404d6d051196533caa5630a4b49fe41b11505326fe78c4b7638f9bc2c"
        reviewed_q4=descriptor["source_sha256"]==REVIEWED_MIXED_2024Q4_SHA
        reviewed_q3=descriptor["source_sha256"]==REVIEWED_MIXED_2024Q3_SHA
        reviewed_q2=descriptor["source_sha256"]==REVIEWED_MIXED_2024Q2_SHA
        reviewed_2024q1=descriptor["source_sha256"]==REVIEWED_MIXED_2024Q1_SHA
        reviewed_mixed=reviewed_2024q1 or reviewed_q2 or reviewed_q3 or reviewed_q4 or reviewed_q1 or descriptor["source_sha256"]==REVIEWED_MIXED_2025Q2_SHA
        mixed_census=None
        if reviewed_2024q1:
            if asof!="2024-03-31" or descriptor["quarter"]!="2024Q1":raise StageError("reviewed archive quarter differs")
            members,mixed_census=reviewed_mixed_members_2024q1(z)
        elif reviewed_q2:
            if asof!="2024-06-30" or descriptor["quarter"]!="2024Q2":raise StageError("reviewed archive quarter differs")
            members,mixed_census=reviewed_mixed_members_2024q2(z)
        elif reviewed_q3:
            if asof!="2024-09-30" or descriptor["quarter"]!="2024Q3":raise StageError("reviewed archive quarter differs")
            members,mixed_census=reviewed_mixed_members_2024q3(z)
        elif reviewed_q4:
            if asof!="2024-12-31" or descriptor["quarter"]!="2024Q4":raise StageError("reviewed archive quarter differs")
            members,mixed_census=reviewed_mixed_members_2024q4(z)
        elif reviewed_q1:
            if asof!="2025-03-31" or descriptor["quarter"]!="2025Q1":raise StageError("reviewed archive quarter differs")
            members,mixed_census=reviewed_mixed_members_2025q1(z)
        elif reviewed_mixed:
            if asof!="2025-06-30" or descriptor["quarter"]!="2025Q2":raise StageError("reviewed archive quarter differs")
            members,mixed_census=reviewed_mixed_members(z)
        else:
            members=z.infolist()
        if not 0<len(members)<=MAX_MEMBERS or sum(m.file_size for m in members)>MAX_UNCOMPRESSED or len({m.filename for m in members})!=len(members):
            raise StageError("archive membership budget/duplicates")
        if len(members)!=descriptor["expected_fund_files"]:raise StageError("unexpected fund file count")
        for m in members:
            if not m.filename.endswith(".xml") or not 0<m.file_size<=MAX_XML or ("/" in m.filename and not reviewed_mixed) or ".." in m.filename:
                raise StageError("bad source member")
            file_id,quarter,report_ts=member_timestamp(m.filename)
            xml=z.read(m)
            if b"<!DOCTYPE" in xml.upper() or b"<!ENTITY" in xml.upper():raise StageError("prohibited XML declaration")
            member_sha=sha256_bytes(xml)
            r=ET.fromstring(xml)
            if r.tag!=NS+"VärdepappersfondInnehav":raise StageError("unexpected FI XML schema")
            report=r.find(NS+"Rapportinformation"); b=r.find(NS+"Bolagsinformation"); f=r.find(NS+"Fondinformation")
            if field(report,"Kvartalsslut",True)!=asof or quarter!=descriptor["quarter"]:raise StageError("portfolio as-of mismatch")
            manager_number=field(b,"Fondbolag_institutnummer",True)
            fund_number=field(f,"Fond_institutnummer",True)
            overlap=reviewed_mixed and fund_number in mixed_census["duplicate_fund_report_groups"]
            fund_key=(fund_number,member_sha) if overlap else fund_number
            if not manager_number.isdecimal() or not fund_number.isdecimal() or file_id!=fund_number or fund_key in funds:
                raise StageError("ambiguous FI institution/fund identifier")
            fund_id=stable_id("fi-fund-report-version",fund_number,member_sha) if overlap else "fi-fund:"+fund_number
            manager_name=field(b,"Fondbolag_namn",True); manager_lei=field(b,"Fondbolag_LEI-kod")
            manager_id=stable_id("fi-reported-manager",manager_number,manager_name,manager_lei)
            manager_variants[manager_number].add(manager_id)
            manager={"entity_observation_id":manager_id,"entity_type":"reported_fund_management_company",
                     "reported_name":manager_name,"reported_fi_institute_number":manager_number,"reported_lei":manager_lei,
                     "canonical_entity_id":None,"ultimate_parent_id":None,"resolution_status":"source_manager_only_parent_unresolved",
                     "source_document_id":source_id}
            managers[manager_id]=manager
            fund_name=field(f,"Fond_namn",True); fund_isin=field(f,"Fond_ISIN-kod"); status=field(f,"Fond_status")
            nav=number(f,"Fondförmögenhet"); cash=number(f,"Likvida_medel"); other=number(f,"Övriga_tillgångar_och_skulder")
            rows=f.findall(NS+"FinansiellaInstrument/"+NS+"FinansielltInstrument")
            if status:
                if status!="Ej aktiv fond" or rows or any(v is not None for v in (nav,cash,other)):raise StageError("unknown inactive-fund structure")
                counters["inactive_fund_files"]+=1
            else:
                if any(v is None for v in (nav,cash,other)):raise StageError("active fund missing NAV fields")
                if not rows:
                    known_zero=(reviewed_q1 and fund_number in {"77691","61037"}) or (reviewed_q3 and fund_number in {"69241","57468"} and all(Decimal(v)==0 for v in (nav,cash,other)))
                    known_zero=known_zero or (reviewed_q2 and fund_number=="60895" and Decimal(nav)==Decimal(cash)==Decimal("19916937") and Decimal(other)==0)
                    known_exact_2024q1=reviewed_2024q1 and reviewed_empty_2024q1(fund_number,nav,cash,other)
                    # Exact source member 60962 has a 1 SEK rounding residual;
                    # retain source NAV/cash/other without synthesizing a position.
                    if not (known_exact_2024q1 or (known_zero and Decimal(nav)==Decimal(cash)+Decimal(other))):
                        raise StageError("active fund missing holdings")
                    counters["active_zero_instrument_fund_files"]+=1
                counters["active_fund_files"]+=1
            sum_mv=sum((Decimal(number(row,"Marknadsvärde_instrument",True)) for row in rows),Decimal(0))
            residual=Decimal(nav)-Decimal(cash)-Decimal(other)-sum_mv if nav is not None else None
            if residual is not None:
                counters["nav_residual_abs_le_2_sek"]+=abs(residual)<=2
                counters["nav_residual_abs_gt_2_sek"]+=abs(residual)>2
            funds[fund_key]={"entity_observation_id":fund_id,"entity_type":"reported_ucits_fund",
                  "reported_name":fund_name,"reported_fi_institute_number":fund_number,"reported_fund_isin":fund_isin,
                  "reported_fund_isin_valid":valid_isin(fund_isin or ""),"reported_manager_observation_id":manager_id,
                  "reported_manager_name":manager_name,"canonical_entity_id":None,"ultimate_parent_id":None,
                  "resolution_status":"source_fund_identity_no_share_class_or_parent_rollup","source_document_id":source_id,
                  "source_member":m.filename,"source_member_sha256":member_sha,"source_member_report_timestamp_text":report_ts,
                  "portfolio_as_of_date":asof,"reported_fund_status":status,"reported_instrument_rows":len(rows),
                  "reported_fund_nav_sek":nav,"reported_cash_sek":cash,"reported_other_assets_liabilities_sek":other,
                  "sum_reported_instrument_market_values_sek":str(sum_mv) if nav is not None else None,
                  "nav_residual_sek":str(residual) if residual is not None else None,
                  "nav_reconciliation_status":("not_applicable_inactive" if residual is None else
                      "within_two_sek" if abs(residual)<=2 else "discrepancy_preserved_no_balancing_position")}
            if reviewed_mixed:
                funds[fund_key]["fund_report_overlap_status"]="multiple_report_occurrences_hold_no_rollup" if overlap else "one_report_occurrence"
                funds[fund_key]["source_member_occurrences"]=mixed_census["identical_xml_aliases"].get(member_sha,[{"source_member":m.filename,"source_member_sha256":member_sha,"source_member_report_timestamp_text":report_ts}])
            isin_counts=collections.Counter(field(row,"ISIN-kod_instrument") for row in rows)
            for index,row in enumerate(rows,1):
                if len(positions)>=MAX_ROWS:raise StageError("source row budget exceeded")
                kind=field(row,"Tillgångsslag_enligt_LVF_5_kap",True)
                if kind not in ASSET_TYPES:raise StageError("unknown FI instrument asset category")
                name=field(row,"Instrumentnamn"); isin=field(row,"ISIN-kod_instrument"); currency=field(row,"Valuta",True)
                country=field(row,"Landkod_Emittent",True)
                if not re.fullmatch("[A-Z]{3}",currency) or not re.fullmatch("[A-Z]{2}",country):
                    raise StageError("unexpected currency/country shape")
                quantity=number(row,"Antal"); nominal=number(row,"Nominellt_belopp")
                if (quantity is None)==(nominal is None):raise StageError("quantity/nominal ambiguity")
                mv=number(row,"Marknadsvärde_instrument",True); pct=number(row,"Andel_av_fondförmögenhet_instrument",True)
                price=number(row,"Kurs_som_använts_vid_värdering_av_instrumentet",True)
                fx=number(row,"Valutakurs_instrument",True)
                isvalid=valid_isin(isin or "")
                repeated=bool(isin and isin_counts[isin]>1)
                reason=[]
                if overlap:reason.append("multiple_same_fund_report_occurrences_no_additive_rollup")
                if not isvalid:reason.append("missing_or_invalid_instrument_isin")
                if repeated:reason.append("repeated_isin_same_fund_do_not_sum")
                if not name:reason.append("missing_reported_instrument_name")
                if nominal is not None:reason.append("nominal_amount_not_share_count")
                if kind!="ÖverlåtbartVärdepapper":reason.append("non_transferable_security_category_not_equity")
                # Transferable securities include both debt and equity. Quantity
                # can mean contracts or units, and loan splits are not public flags.
                # Per-row identifiers preserve duplicate and share-class ambiguity.
                security_id=stable_id("reported-security",SOURCE,member_sha,index)
                position_id=stable_id("position",SOURCE,member_sha,index)
                securities[security_id]={"security_id":security_id,"reported_instrument_name":name,
                    "reported_isin":isin,"reported_isin_valid":isvalid,"reported_issuer_country":country,
                    "reported_asset_category":kind,"reported_share_class":None,"canonical_security_id":None,
                    "resolution_status":"candidate_isin_needs_53_asset_type_and_class" if isvalid else "unresolved_identifier",
                    "source_document_id":source_id}
                positions.append({"position_id":position_id,"source_document_id":source_id,"source":SOURCE,"frequency":"quarterly",
                    "source_member":m.filename,"source_member_sha256":member_sha,"source_row":index,
                    "source_member_report_timestamp_text":report_ts,"archive_latest_report_timestamp_text":descriptor["archive_latest_report_timestamp_text"],
                    "holder_observation_id":fund_id,"reported_holder_name":fund_name,"reported_manager_observation_id":manager_id,
                    "reported_manager_name":manager_name,"ultimate_parent_id":None,"parent_rollup_status":"manager_relationship_reported_not_parent",
                    "security_id":security_id,"reported_instrument_name":name,"reported_issuer_name":None,"reported_isin":isin,
                    "reported_share_class":None,"reported_issuer_country":country,"reported_asset_category":kind,
                    "portfolio_as_of_date":asof,"original_public_filing_date":None,"latest_position_specific_amendment_date":None,
                    "public_observed_at":retrieved,"trade_date":None,"effective_or_transaction_date":None,
                    "reported_quantity":quantity,"reported_nominal_amount":nominal,"shares":None,
                    "quantity_basis":"source instrument count, not verified equity shares" if quantity is not None else "reported nominal amount",
                    "native_currency":currency,"native_currency_basis":"source Valuta, instrument currency",
                    "market_value":mv,"market_value_currency":"SEK","reported_valuation_price":price,"reported_conversion_rate_to_sek":fx,
                    "pct_portfolio":pct,"reported_holding_pct":None,"ownership_denominator_shares":None,
                    "coverage_type":"public_reported_ucits_fund_instruments_not_issuer_shareholder_register",
                    "aggregation_eligibility":"withheld_pending_53_instrument_class_and_75_fund_manager_cross_source_reconciliation",
                    "confidence":"source_reported_instrument_position_unreconciled"})
                if reviewed_mixed:
                    positions[-1]["reported_fi_fund_number"]=fund_number
                    positions[-1]["fund_report_overlap_status"]="multiple_report_occurrences_hold_no_rollup" if overlap else "one_report_occurrence"
                if overlap:counters["multiple_fund_report_version_rows"]+=1
                if reason:
                    quarantines.append({"source_document_id":source_id,"position_id":position_id,"security_id":security_id,
                        "source_member":m.filename,"source_row":index,"reasons":reason,
                        "disposition":"preserve_observation_hold_from_equity_linkage_and_aggregation"})
                counters["valid_instrument_isin_rows"]+=isvalid
                counters["missing_or_invalid_instrument_isin_rows"]+=not isvalid
                counters["same_fund_repeated_isin_rows"]+=repeated
                counters["nominal_rows"]+=nominal is not None
                counters["quantity_rows"]+=quantity is not None
                class_counts[kind]+=1;ccy_counts[currency]+=1;issuer_countries[country]+=1
                if fund_number=="60423" and isin in {"US67066G1040","US0378331005","US49271V1008"}:
                    smokes.append({"fund_number":fund_number,"reported_isin":isin,"instrument_name":name,"quantity":quantity,"market_value_sek":mv})
    conflicting={mid for ids in manager_variants.values() if len(ids)>1 for mid in ids}
    for mid in conflicting:managers[mid]["resolution_status"]="conflicting_LEI_or_name_under_same_reported_FI_manager_number_hold"
    for e in funds.values():
        e["manager_relationship_status"]="ambiguous_manager_metadata_hold" if e["reported_manager_observation_id"] in conflicting else "reported_only"
    for p in positions:
        if p["reported_manager_observation_id"] in conflicting:p["parent_rollup_status"]="conflicting_manager_metadata_hold"
    counters["fund_files"]=len(funds);counters["reported_manager_numbers"]=len(manager_variants);counters["manager_observations"]=len(managers);counters["conflicting_manager_numbers"]=sum(len(ids)>1 for ids in manager_variants.values());counters["source_instrument_rows"]=len(positions)
    counters["quarantined_rows"]=len(quarantines);counters["canonical_equity_eligible_rows"]=0
    if sum(class_counts.values())!=len(positions) or len(positions)!=descriptor["expected_instrument_rows"]:
        raise StageError("source denominator mismatch")
    doc={"source_document_id":source_id,"source":SOURCE,"jurisdiction":"SE","source_url":descriptor["source_url"],
         "source_index_url":INDEX,"source_index_sha256":descriptor["source_index_sha256"],
         "source_record_id":descriptor["quarter"],"source_sha256":descriptor["source_sha256"],"source_bytes":len(raw),
         "license_url":LICENSE,"license_status":"FI expressly permits free processing/reuse with FI and date attribution",
         "attribution":attribution,"coverage_type":"public_reported_ucits_fund_instruments","frequency":"quarterly",
         "portfolio_as_of_date":asof,"retrieved_at":retrieved,"public_observed_at":retrieved,
         "original_public_filing_date":None,"latest_position_specific_amendment_date":None,
         "archive_latest_report_timestamp_text":descriptor["archive_latest_report_timestamp_text"],
         "fund_file_denominator":len(funds),"source_instrument_row_denominator":len(positions),
         "scope_url":SCOPE,"valuation_currency_documentation":VALUATION,
         "denominator_basis":"all XML members and financial instrument rows of one current quarterly vintage; not all Swedish funds or issuer ownership",
         "limitations":["FI publishes UCITS only, not special fund holdings; only current revision is supplied.",
          "Archive/member report timestamp is not initial public date nor position-specific amendment.",
          "Source market values reported in SEK; source instrument currency is kept separately.",
          "Transferable securities include debt/equity; quantities are not necessarily shares.",
          "Repeated ISINs may include lending/other splits; no automatic sum. Fund class/manager/firm/parent not rolled up. NAV residuals preserved."]}
    if mixed_census:
        doc["reviewed_archive_occurrence_census"]=mixed_census
        doc["denominator_basis"]=f"{mixed_census['distinct_xml_payloads']} distinct XML payloads across {mixed_census['archive_xml_member_occurrences']} report-file occurrences, {mixed_census['distinct_reported_fund_numbers']} distinct reported fund numbers. {mixed_census['identical_xml_alias_row_occurrences_not_recounted']} identical alias rows not recounted; distinct same-fund versions all nonadditive and held."
        if reviewed_q4 or reviewed_q3 or reviewed_q2 or reviewed_2024q1:
            doc["limitations"].append("Three reported fund numbers have two distinct member occurrences; all distinct report versions withheld; no identical XML aliases. No amendment dates inferred.")
        else:
            doc["limitations"].append("Four reported fund numbers have two member occurrences; all distinct report versions withheld; identical XML alias recorded without duplicate observations. No amendment dates inferred.")
        counters["archive_xml_member_occurrences"]=mixed_census["archive_xml_member_occurrences"]
        counters["distinct_reported_fund_numbers"]=mixed_census["distinct_reported_fund_numbers"]
        counters["identical_xml_alias_row_occurrences_not_recounted"]=mixed_census["identical_xml_alias_row_occurrences_not_recounted"]
    receipt={"source":SOURCE,"canonical_merge_performed":False,"portfolio_as_of_date":asof,
             "archive_sha256":descriptor["source_sha256"],"counts":dict(counters),"asset_category_counts":dict(class_counts),
             "instrument_currency_counts":dict(ccy_counts),"reported_issuer_country_counts":dict(issuer_countries),"smoke_tests":smokes}
    if mixed_census:receipt["reviewed_archive_occurrence_census"]=mixed_census
    return raw,doc,positions,list(managers.values())+list(funds.values()),list(securities.values()),quarantines,receipt

def run(path,descriptor,output):
    raw,doc,positions,entities,securities,quarantines,receipt=parse(path,descriptor)
    bundle=finalized_bundle(output,SOURCE,raw,".zip",doc,positions,entities,securities,quarantines,doc["retrieved_at"])
    m=verified_manifest(bundle,descriptor["source_sha256"])
    expected={"source_documents":1,"positions":len(positions),"entities":len(entities),"securities":len(securities),"quarantined":len(quarantines)}
    if m["counts"]!=expected:raise StageError("staged counts differ from parsed rows")
    # Compare deterministic JSONL bytes with the actual immutable stage, not
    # simply the manifest (which could otherwise describe stale data).
    for file,rows in (("source_documents.jsonl",[doc]),("entities.jsonl",entities),("securities.jsonl",securities),
                      ("positions.jsonl",positions),("quarantine.jsonl",quarantines)):
        digest=hashlib.sha256()
        for row in rows:digest.update((json.dumps(row,sort_keys=True,ensure_ascii=False)+"\n").encode())
        if digest.hexdigest()!=m["files"][file]["sha256"]:raise StageError("immutable replay differs: "+file)
    receipt.update({"manifest_path":str(bundle.relative_to(output)/"manifest.json"),
                    "manifest_sha256":sha256_bytes((bundle/"manifest.json").read_bytes()),"stage_counts":m["counts"]})
    return receipt

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path);p.add_argument("descriptor",type=Path)
    p.add_argument("output",type=Path);p.add_argument("receipt",type=Path)
    a=p.parse_args();r=run(a.archive,json.loads(a.descriptor.read_text()),a.output)
    a.receipt.write_text(json.dumps(r,sort_keys=True,indent=2,ensure_ascii=False)+"\n")
if __name__=="__main__": main()
