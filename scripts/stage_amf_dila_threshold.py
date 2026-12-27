#!/usr/bin/env python3
"""Stage DILA open-data AMF threshold notices; not canonical ownership."""
from __future__ import annotations

import re
import subprocess
import xml.etree.ElementTree as ET
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse
from international_ownership_stage import (
    StageError, finalized_bundle, iso_timestamp, sha256_bytes, stable_id, valid_isin,
)

SOURCE = "amf_dila_threshold_notice"
DATASET = "https://www.data.gouv.fr/datasets/info-financiere"
TERMS = "https://www.etalab.gouv.fr/wp-content/uploads/2018/11/open-licence.pdf"
API = "https://www.info-financiere.gouv.fr/api/explore/v2.1/catalog/datasets/flux-amf-new-prod/records"
MONTHS = {m: i for i, m in enumerate(
    "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(), 1)}
DATE = r"(?:1er|\d{1,2}) (?:janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre) \d{4}"
NUM = r"\d{1,3}(?: \d{3})+|\d+"
PCT = r"\d+(?:,\d+)?"
HEADER = re.compile(r"(?m)^\s*(\d{3}C\d+)\s*\n\s*([A-Z]{2}[A-Z0-9]{9}\d)-FS(\d+(?:-(?:DER|EX|PA|DIV)\d+)*)\s*\n\s*("+DATE+r")\s*$")
DENOM = re.compile(r"Sur la base d['’]un capital (?:composé )?de ("+NUM+r") actions représentant (autant de|"+NUM+r")(?:(?<=\d) de)? droits de vote", re.I)
# The exact same-letter declaration grammar is a new observation, not a
# second filing. Narrative intentions remain outside this declaration matcher.
DATED_DENOM = re.compile(r"Sur la base d['’]un capital composé, à cette date, de ("+NUM+r") actions représentant (autant de|"+NUM+r")(?:(?<=\d) de)? droits de vote",re.I)
START = re.compile(r"Par (?:courrier reçu|courriers reçus|un second courrier reçu) le ("+DATE+r")|Par le même courrier(?=, la société [^()]{2,180}\([^)]{3,220}\) a déclaré avoir franchi)|Par le même courrier(?=, la société [^()]{2,180} a déclaré avoir franchi)|Par les mêmes courriers(?=, la société [^()]{2,180} a déclaré avoir franchi)|Par le même courrier(?=, la société par actions simplifiée [^()]{2,180} a déclaré, à titre de régularisation, avoir franchi)", re.I)
# A numeric company-name ending may be merged with a superscript footnote
# by the layout extraction. Recover it only from independently checked PDF
# typography, not the generic optional numeric suffix matcher.
NUMERIC_SAS = re.compile(r"^, la société par actions simplifiée ([^()]{2,180}?\s+\d{2,})\s*\(", re.I)
NUMERIC_SAS_TEXT = re.compile(r"la société par actions simplifiée [^()]{2,180}?\s+\d{2,}\s*\(", re.I)
LEGAL = re.compile(r"^, la société (.{2,180}?)\s*(?:\d{1,2}\s*)?\(", re.I)
# A source may make an individually crossed threshold declaration without
# an address. Only the explicit Swiss-law subject + AG suffix + declaration
# grammar is accepted. Subsequent parent totals remain outside the threshold.
SWISS_INDIVIDUAL = re.compile(r"^, la société de droit suisse ([A-Z][A-Za-z0-9,.&'’ -]{0,150} AG) a déclaré avoir franchi individuellement en (?:hausse|baisse),", re.I)
# A bare corporate declarant is allowed only with explicit Corporation
# suffix and the full singular declaration formula, never a concert or
# narrative name. A manager's LP form must be explicitly corroborated below.
BARE_CORPORATION = re.compile(r"^, (?!(?:le|la|les|un|une)\s)(?![^()]{0,160}\b(?:concert|et)\b)((?-i:[A-Z])[A-Za-z0-9,.&'’ -]{1,150} Corporation)\s*\([^)]{3,220}\) a déclaré avoir franchi en (?:hausse|baisse),", re.I)
# Bare suffixless corporate declarant: identity is corroborated only by the
# explicit controlled-company table and literal individual threshold.
# The exact public statutory institution, not a generic "la Caisse" holder.
# Legal status corroborated by Code monétaire et financier L518-2:
# https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000019300481
# Require the named controlled-entity formula AND an independently
# corroborating layout table before admitting a single nonadditive total.
CDC_DECLARANT = re.compile(r"^, la (Caisse des dépôts et consignations) \(CDC\) \([^)]{3,220}\) a déclaré avoir franchi en (?:hausse|baisse),", re.I)
CDC_CONTROL = re.compile(r"indirectement par l['’]intermédiaire des sociétés CDC Croissance1 et CDC Tech Premium2 qu['’]elle contrôle,", re.I)
# Explicitly reviewed bare-name indirect group formula. The singular legal
# declarant, controlled-company wording, and separately corroborated source
# amount are necessary; the related individual crossing stays unstaged.
BARE_INDIRECT_INC = re.compile(r"^, (The Goldman Sachs Group, Inc\.)\s*\([^)]{3,220}\) a déclaré avoir franchi en (?:hausse|baisse), le "+DATE+r", indirectement par l['’]intermédiaire des sociétés qu['’]elle contrôle,", re.I)
BARE_INDIVIDUAL_COMPANY = re.compile(r"^, ((?-i:[A-Z])[A-Za-z0-9,.&'’ -]{1,150} International)\s*\([^)]{3,220}\) a déclaré avoir franchi individuellement en (?:hausse|baisse),", re.I)
INDIVIDUAL_CROSS = re.compile(r"franchi individuellement en (hausse|baisse),\s*le ("+DATE+r"),", re.I)
CROSS = re.compile(r"franchi (?:directement |indirectement )?en (hausse|baisse),\s*(?:indirectement par l['’]intermédiaire des sociétés qu['’](?:elle|il) contrôle,\s*)?le ("+DATE+r"),", re.I)


def french_date(s: str) -> str:
    d, m, y = s.lower().split()
    return date(int(y), MONTHS[m], 1 if d == "1er" else int(d)).isoformat()


def source_url(row: dict) -> str:
    """Accept only official DILA attachment paths matching portal record IDs."""
    uid = row.get("uin_idt_uin", "")
    if not isinstance(uid, str) or not re.fullmatch(r"\d+_\d{8}", uid):
        raise StageError("invalid information unit ID")
    path = row.get("fichierdecontenu_inf_fic_nom", "")
    u = row.get("url_de_recuperation", "")
    if not isinstance(path, str) or not re.fullmatch(r"[A-Za-z0-9]+/\d{4}/\d{2}/FC[A-Za-z0-9]+_\d{8}\.pdf", path):
        raise StageError("unrecognized content path")
    if not path.endswith(uid+".pdf") or u != "https://fr.ftp.opendatasoft.com/datadila/INFOFI/"+path:
        raise StageError("attachment path/ID does not match DILA record")
    if urlparse(u).netloc != "fr.ftp.opendatasoft.com":
        raise StageError("unexpected source host")
    if row.get("informationdeposee_inf_stp_pri") != "023000":
        raise StageError("not the threshold category")
    return u


def qty(s): return int(s.replace(" ", ""))


def numeric_sas_footnotes(bbox: str, text: str):
    """Map exact fused numeric names to a geometric superscript proof.
    Name must follow the explicit SAS phrase on one PDF line, the marker must
    be a separate raised small digit word adjacent to a full-sized numeric
    token, the address must immediately follow, and a matching control note
    must exist once. Do not extract the note's personal names.
    """
    proofs = {}
    duplicates = set()
    for line in ET.fromstring(bbox).iter():
        if line.tag.rsplit("}",1)[-1] != "line":
            continue
        words = list(line)
        tokens = [(w.text or "") for w in words]
        for i in range(len(tokens)-5):
            if [x.lower() for x in tokens[i:i+5]] != ["la","société","par","actions","simplifiée"]:
                continue
            for j in range(i+6,len(tokens)-2):
                if not (re.fullmatch(r"\d{2,}",tokens[j]) and
                        re.fullmatch(r"\d{1,2}",tokens[j+1]) and tokens[j+2].startswith("(")):
                    continue
                if any("(" in t or ")" in t for t in tokens[i+5:j]):
                    continue
                x,m = words[j],words[j+1]
                get = lambda w,k: float(w.attrib[k])
                xh=get(x,"yMax")-get(x,"yMin"); mh=get(m,"yMax")-get(m,"yMin")
                if not (xh>0 and 0.4*xh<=mh<=0.8*xh and get(m,"yMin")<get(x,"yMin")
                        and get(m,"yMax")<get(x,"yMax") and -0.5<=get(m,"xMin")-get(x,"xMax")<=2):
                    continue
                marker=tokens[j+1]
                if len(re.findall(r"(?m)^\s*"+marker+r"\s+Société contrôlée\b",text))!=1:
                    continue
                name=" ".join(tokens[i+5:j+1])
                fused=name+marker
                if fused in proofs: duplicates.add(fused)
                proofs[fused]=name
    return {k:v for k,v in proofs.items() if k not in duplicates}


def parser(text: str, row: dict, source_id: str, numeric_name_evidence=None, raw_digest=None):
    head = HEADER.search(text)
    if not head:
        raise StageError("unrecognized AMF notice header")
    notice_id, pdf_isin, series, notice_date = head.groups()
    notice_date = french_date(notice_date)
    flat = " ".join(text.replace("\u00a0", " ").replace("\u202f", " ").split())
    issuer = row.get("identificationsociete_iso_nom_soc")
    if not isinstance(issuer, str) or not issuer.strip():
        raise StageError("missing issuer metadata")
    metadata_isin = row.get("identificationsociete_iso_cd_isi")
    status = row.get("informationdeposee_inf_upg_inf_inf_upg_sts")
    metadata_amf = iso_timestamp(row.get("uin_dat_amf"), field="AMF technical receipt") if row.get("uin_dat_amf") else None
    metadata_tx = iso_timestamp(row.get("informationdeposee_inf_dat_emt"), field="content transmission") if row.get("informationdeposee_inf_dat_emt") else None
    raw_market_date = row.get("uin_dat_mar")
    # OAM metadata formally uses year 8888/9999 sentinel dates. The API may
    # convert these to the previous year in UTC. Keep raw, never infer public date.
    market_date = None
    if raw_market_date and re.match(r"20\d{2}-", raw_market_date):
        market_date = iso_timestamp(raw_market_date, field="market dissemination timestamp")
    meta = {"amf_notice_number": notice_id, "amf_notice_series": "FS"+series,
            "amf_notice_document_date": notice_date, "reported_pdf_isin": pdf_isin,
            "reported_index_isin": metadata_isin, "reported_issuer_name": issuer,
            "metadata_status": status, "metadata_linked_information_unit_id": row.get("informationdeposee_inf_upg_inf_inf_upg_rel"),
            "amf_technical_send_at": metadata_amf, "content_transmitted_at": metadata_tx,
            "raw_market_dissemination_at": raw_market_date, "market_dissemination_at": market_date}
    quarantines = []
    def reject(reason, **extra):
        quarantines.append({"source_document_id":source_id,"reason":reason,
                            "reported_notice_number":notice_id,**extra})
    # No implied class succession; even a matching issuer name cannot resolve
    # an index versus source notice ISIN discrepancy.
    if not valid_isin(pdf_isin) or pdf_isin != metadata_isin:
        reject("index_pdf_isin_mismatch_or_invalid", pdf_isin=pdf_isin, index_isin=metadata_isin)
        return [], [], [], quarantines, meta
    printed_rectification=re.findall(r"(?m)^\s*Rectificatif à D&I (\d{3}C\d+) du ("+DATE+r")\s*$",text,re.I)
    if printed_rectification:
        # Literal printed prior notice reference is not a verified first public
        # filing, position-specific amendment or beneficial grouping. The
        # catalogue may say NEW with no linked unit despite the printed title.
        if len(printed_rectification)==1:
            ref_number,ref_date=printed_rectification[0]
            meta.update(reported_notice_correction_reference_number=ref_number,
                reported_notice_correction_reference_document_date=french_date(ref_date))
            reject("notice_amendment_lineage_requires_reconciliation",
                reported_notice_correction_reference_number=ref_number,
                reported_notice_correction_reference_document_date=french_date(ref_date),
                reported_correction_basis="explicit printed correction reference; source catalogue status not sufficient; no position-specific date inferred")
        else:
            reject("notice_amendment_lineage_requires_reconciliation")
        return [], [], [], quarantines, meta
    if status != "NEW" or meta["metadata_linked_information_unit_id"]:
        reject("notice_amendment_lineage_requires_reconciliation")
        return [], [], [], quarantines, meta
    if not metadata_amf or notice_date > metadata_amf[:10]:
        reject("invalid_notice_chronology")
        return [], [], [], quarantines, meta
    if "-" in series:
        reject("compound_threshold_exemption_or_concert_notice_requires_reconciliation")
        return [], [], [], quarantines, meta
    # A printed notice-number disagreement is distinct from an ISIN conflict.
    # Do not silently replace literal footer data. Only this independently
    # reviewed GENFIT header has an AMF catalogue identity witness (226C1673
    # catalogue belongs to another issuer); all other mismatches fail closed.
    # The catalogue is a metadata QA reference, not a second holdings source.
    footer_numbers=set(re.findall(r"(?m)^\s*(\d{3}C\d+)-[A-Z]{2}[A-Z0-9]{9}\d-FS\d+(?:-(?:DER|EX|PA|DIV)\d+)*\s*$",text))
    footer_notice_conflict=sorted(footer_numbers-{notice_id})
    if footer_notice_conflict:
        meta.update(reported_notice_footer_numbers=sorted(footer_numbers),reported_notice_header_number=notice_id)
        reject("notice_header_footer_number_conflict_requires_lineage_review",
            reported_notice_header_number=notice_id, reported_notice_footer_numbers=sorted(footer_numbers))
        if not (notice_id=="226C1573" and pdf_isin=="FR0004163111" and footer_numbers=={"226C1673"} and issuer=="GENFIT"):
            return [], [], [], quarantines, meta
        meta["notice_header_identity_metadata_evidence_url"]="https://bdif.amf-france.org/fr/details/226C1573"
        meta["notice_conflicting_footer_identity_metadata_evidence_url"]="https://bdif.amf-france.org/fr/details/226C1673"
    denom = {(qty(a),qty(a) if b.lower()=="autant de" else qty(b)) for a,b in DENOM.findall(flat)}
    # R44: a single shared, explicitly numbered denominator for the reviewed
    # FMR notice, never a ratio-selected denominator. The later non-crossing
    # reported aggregate remains a distinct held observation.
    reviewed_fmr_shared=(notice_id=="226C1299" and pdf_isin=="FR0013153541" and issuer=="MAISONS DU MONDE")
    if reviewed_fmr_shared:
        shared=list(re.finditer(r"(?m)^\s*2 Sur la base d['’]un capital composé, à cette date et à ce jour, de ("+NUM+r") actions représentant autant de droits de vote, en\s*application du 2ème alinéa de l’article 223-11 du règlement général\.",text))
        if len(shared)==1 and not denom and re.search(r"de cette société2,?\s*répartis comme suit",flat,re.I):
            shared_cap=qty(shared[0][1]);denom={(shared_cap,shared_cap)}
    dated_denoms=DATED_DENOM.findall(flat)
    linked_denoms={}
    if dated_denoms:
        # All denominators must be separately and uniquely numbered at the
        # printed footnote line starts, not assigned by a best-fitting ratio.
        candidates=list(re.finditer(r"(?m)^\s*(\d{1,2})\s+(Sur la base d['’]un capital[^\n]*)$",text,re.I))
        for m in candidates:
            match=DATED_DENOM.search(" ".join(m[2].split())) or DENOM.search(" ".join(m[2].split()))
            if not match or int(m[1]) in linked_denoms:
                reject("missing_or_ambiguous_denominator")
                return [], [], [], quarantines, meta
            a,b=match.groups()
            linked_denoms[int(m[1])]=(qty(a),qty(a) if b.lower()=="autant de" else qty(b),bool(DATED_DENOM.search(" ".join(m[2].split()))))
        if (len(linked_denoms)!=len(dated_denoms)+len(DENOM.findall(flat))
                or any(not a or not b for a,b,_ in linked_denoms.values())):
            reject("missing_or_ambiguous_denominator")
            return [], [], [], quarantines, meta
    else:
        if len(denom)!=1 or not all(next(iter(denom), (0,0))):
            reject("missing_or_ambiguous_denominator")
            return [], [], [], quarantines, meta
        capital,votes = next(iter(denom))
    # Narrow, independently reviewed source grammars. Preserve all previously
    # interpreted source notices: the exact printed notice + issuer + ISIN gates
    # together with literal clauses and arithmetic below control this recovery.
    reviewed_ms = (notice_id in ("226C1530","226C1503","226C1486","226C1433","226C1408","226C1396","226C1381","226C1370","226C1358","226C1324","226C1271","226C1232") and issuer=="TELEPERFORMANCE" and pdf_isin=="FR0000051807")
    reviewed_artisan = (notice_id=="226C1395" and issuer=="SODEXO" and pdf_isin=="FR0000121220")
    reviewed_ubs = notice_id in ("226C1502","226C1454","226C1357") and issuer=="SOITEC" and pdf_isin=="FR0013227113"
    # R52 exact archived bytes only; raw-digest gates keep new vintages fail-closed.
    r52_ubs_soitec=(notice_id,pdf_isin,issuer,raw_digest)==("226C1082","FR0013227113","SOITEC","9e9e2d35cd6d6d2607d7e92e5753f98f86b73abd8c7581b908713c97cbe3bc2a")
    reviewed_ubs=reviewed_ubs or r52_ubs_soitec
    r52_mixed_ubs=issuer=="UBISOFT ENTERTAINMENT" and pdf_isin=="FR0000054470" and (notice_id,raw_digest) in {
        ("226C1099","a3a2358f6ca407290c9af840d33ca61fcbe8d3160674bb841fbc1f43c74cb449"),
        ("226C1084","ca51b54e3b1bf737a9a2e2962686277679e18a84a30862adbfc090baae7d1dde"),
        ("226C1079","a5765e0b461045586d73a14502c77adeaa5ae8c3a5a49fdfd3eb4fe05a149e39")}
    r52_invesco=(notice_id,pdf_isin,issuer,raw_digest)==("226C1095","FR0012435121","ELIS","735d4f84133c37facb005324f93935774ff38762931e831fef846990f02cdc7f")
    r52_jpm=(notice_id,pdf_isin,issuer,raw_digest)==("226C1096","FR0000062671","EXAIL TECHNOLOGIES","5b30093e1dcbef5e7123def19a2fc7ff46f58c91d96c932bce28047091b78100")
    # R53 archived raw bytes, exact independent mandate and nonadditive group tables.
    r53_sg=(notice_id,pdf_isin,issuer,raw_digest)==("226C1065","FR0013326246","UNIBAIL-RODAMCO-WESTFIELD SE","92010e31d5e3048a58467c0a776a1793cb6ffd9e26530240e09a216028e043c9")
    r53_mfs=(notice_id,pdf_isin,issuer,raw_digest)==("226C1077","FR0010307819","LEGRAND","d160a693f741092ee6c97e213e739f17d2c9a48a7f8aa0439c0f2a6ca6923696")
    r53_blackrock=(notice_id,pdf_isin,issuer,raw_digest)==("226C1076","FR0000062671","EXAIL TECHNOLOGIES","2ab19366b09f2cc83e091a99d81c180e094a3dfb72b068bd4fbfd8d88deefc76")
    r53_invesco=(notice_id,pdf_isin,issuer,raw_digest)==("226C1075","FR0012435121","ELIS","ab56e77ea21ea9dc0d07fa07e3eeace89c8c57b7b500aa5c997c2005f317f1f0")
    r53_jpm=(notice_id,pdf_isin,issuer,raw_digest)==("226C1064","FR0000054470","UBISOFT ENTERTAINMENT","818d80d30a14ee3f6d506ad9b50df66f656ccd3b7cbd72949ac987c3d884a83c")
    r52_invesco=r52_invesco or r53_invesco
    r52_jpm=r52_jpm or r53_jpm
    r52_cppib=(notice_id,pdf_isin,issuer,raw_digest)==("226C1111","FR0012435121","ELIS","bda915748a04fba5fe622c1f71ae8ac0c976e30d8120c64afd27829eb987bead")
    r52_gsi=(notice_id,pdf_isin,issuer,raw_digest)==("226C1098","FR0000054470","UBISOFT ENTERTAINMENT","d96ccbf589aeaab123fa71ca4956927bf4399ac21965ff88a5b9880b468327db")
    reviewed_parvus = notice_id=="226C1485" and issuer=="AYVENS" and pdf_isin=="FR0013258662"
    reviewed_trowe = notice_id=="226C1474" and issuer=="NEXITY" and pdf_isin=="FR0010112524"
    reviewed_fdj = notice_id=="226C1501" and issuer=="FDJ UNITED" and pdf_isin=="FR0013451333"
    # Four exact single-declaration GSI notices; the cited parent did not
    # cross, so only the individual crossing can be emitted.
    reviewed_gsi_single = ((notice_id in ("226C1278","226C1270","226C1258") and issuer=="TELEPERFORMANCE" and pdf_isin=="FR0000051807")
        or (notice_id in ("226C1277","226C1269","226C1255","226C1230") and issuer=="FDJ UNITED" and pdf_isin=="FR0013451333"))
    reviewed_crcam=(notice_id=="226C1257" and issuer=="PATRIMOINE ET COMMERCE" and pdf_isin=="FR0011027135")
    reviewed_castor=(notice_id=="226C1260" and issuer=="VINCI" and pdf_isin=="FR0000125486")
    reviewed_valeo = (notice_id in ("226C1207","226C1194","226C1176") and issuer=="VALEO" and pdf_isin=="FR0013176526")
    reviewed_eiffage = (notice_id=="226C1229" and issuer=="EIFFAGE" and pdf_isin=="FR0000130452")
    reviewed_valeo_exclusion=(notice_id in ("226C1206","226C1193","226C1175") and issuer=="VALEO" and pdf_isin=="FR0013176526")
    reviewed_ra_fund=(notice_id=="226C1204" and issuer=="DBV TECHNOLOGIES" and pdf_isin=="FR0010417345")
    r51_pernod=(notice_id,raw_digest) in {
        ("226C1137","b60ece06320719dd230f98e8d79a0a0ba0cb3ecce54ecbfa53c8231705df1d59"),
        ("226C1125","ab6271de6d2e29a3d742ea50995c0c874a72251c96d85fbc8910de3d26746ced")}
    reviewed_pernod=((notice_id in ("226C1205","226C1192","226C1171") or r51_pernod) and issuer=="PERNOD RICARD" and pdf_isin=="FR0000120693")
    reviewed_wellington=(notice_id=="226C1113" and issuer=="VALEO" and pdf_isin=="FR0013176526" and raw_digest=="9c98aad98f4d1ff9152a8d828158eb73d44ad6afada11ecd4cd2e3d1263d3518")
    reviewed_ubs_ubisoft=(notice_id=="226C1126" and issuer=="UBISOFT ENTERTAINMENT" and pdf_isin=="FR0000054470" and raw_digest=="bbdb71f962d6987b782e4c8ca337aad4bb5d994f0b69bc0225fcf1aa983560b6")
    reviewed_invus=(notice_id=="226C1124" and issuer=="MAAT PHARMA" and pdf_isin=="FR0012634822" and raw_digest=="9cae616587534a1b56f3c1bc855013d97aeabddde98bbbf4629a3ff3a7534c26")
    reviewed_janus_exclusion=(notice_id=="226C1172" and issuer=="QUADIENT S.A." and pdf_isin=="FR0000120560")
    reviewed_edenred=(notice_id=="226C1170" and issuer=="EDENRED" and pdf_isin=="FR0010908533")
    reviewed_avantage=(notice_id=="226C1156" and issuer=="VOYAGEURS DU MONDE" and pdf_isin=="FR0004045847")
    reviewed_fdj_conflict = (notice_id=="226C1230" and issuer=="FDJ UNITED" and pdf_isin=="FR0013451333")
    start_pat = re.compile(START.pattern.replace("courrier reçu|courriers", "courrier reçu|un courrier reçu|courriers"), START.flags) if reviewed_ms or reviewed_fdj or reviewed_valeo or reviewed_fdj_conflict else START
    starts = list(start_pat.finditer(flat))
    if not starts:
        reject("no_recognized_notice_declaration")
        return [], [], [], quarantines, meta
    # Source total only: attached share counts may incorporate deemed holdings,
    # ADR equivalents, financial derivatives/collateral. Never label plain shares.
    # Exact PDF header corroboration plus the matched ISIN above permits the
    # specific literal " SA" suffix, not fuzzy issuer-name matching.
    issuer_pattern = re.escape(issuer)
    issuer_alias = None
    if re.search(r"(?m)^\s*"+re.escape(issuer)+r" SA\s*$", text):
        issuer_alias = issuer+" SA"
    elif issuer.endswith(" PUBLIC LIMITED COMPANY"):
        candidate = issuer.removesuffix(" PUBLIC LIMITED COMPANY")+" PLC"
        if re.search(r"(?m)^\s*"+re.escape(candidate)+r"\s*$", text):
            issuer_alias = candidate
    if issuer_alias:
        issuer_pattern = "(?:"+re.escape(issuer_alias)+"|"+issuer_pattern+")"
    amount = re.compile(r"("+NUM+r")\s*actions "+issuer_pattern+r"(?:\s*\d{1,2})? représentant (autant de|("+NUM+r")) droits de vote, soit ("+PCT+r")% du capital et (?:(?:("+PCT+r")% )?des droits de vote|des ("+PCT+r")% droits de vote)", re.I)
    if reviewed_gsi_single:
        # One source's layout shows the literal spacing "5,16 %".
        amount = re.compile(amount.pattern.replace("%", r"\s?%"),amount.flags)
    # An attached source exclusion footnote can follow the word "actions".
    # It is handled separately, only with explicit matching mandate and note.
    amount_noted = re.compile(amount.pattern.replace(r"\s*actions ", r"\s*actions\d{1,2} "), re.I)
    rows, entities = [], {}
    sec_id = stable_id("reported-security",SOURCE,pdf_isin)
    security = {"security_id":sec_id,"reported_isin":pdf_isin,"reported_issuer_name":issuer,
                "reported_issuer_lei":row.get("identificationsociete_iso_cd_lei"),
                "reported_share_class":None,"canonical_security_id":None,
                "resolution_status":"matching_index_pdf_isin_unreconciled_share_class",
                "source_document_id":source_id}
    # An otherwise matching first-page header/index does not establish the
    # instrument of an entirely separate declaration on a conflicting later
    # page footer. Align explicit declaration starts to layout pages; never
    # silently carry the first-page ISIN into an inconsistent source page.
    page_starts = []
    footer_pat = re.compile(r"(?m)^\s*\d{3}C\d+-([A-Z]{2}[A-Z0-9]{9}\d)-FS\d+(?:-(?:DER|EX|PA|DIV)\d+)*\s*$")
    for page_no, page in enumerate(text.split("\f"), 1):
        page_flat = " ".join(page.replace("\u00a0"," ").replace("\u202f"," ").split())
        footers = sorted(set(footer_pat.findall(page)))
        page_starts.extend([(page_no, footers)] * len(list(start_pat.finditer(page_flat))))
    # An unalignable page with conflicting instrument evidence is not safe.
    if len(page_starts)!=len(starts) and any(k!=pdf_isin for _,v in page_starts for k in v):
        reject("declaration_page_isin_conflict_scope_unresolved")
        return [], [], [], quarantines, meta
    used_dated_denom_markers=set()
    previous_explicit = None
    prior_addressed_quantity_held = False
    prior_sas_addressed = None
    prior_supplement = (None,None)
    prior_named_fund = None
    prior_client_fund = None
    prior_german_fund = None
    prior_validated_separate = None
    for i,m in enumerate(starts,1):
        if len(page_starts)==len(starts):
            page_no, footers = page_starts[i-1]
            if any(k!=pdf_isin for k in footers):
                reject("declaration_page_footer_isin_conflicts_with_notice_header",
                       declaration_ordinal=i, source_pdf_page=page_no,
                       reported_header_isin=pdf_isin, reported_page_footer_isins=footers)
                previous_explicit = None
                prior_addressed_quantity_held = False
                prior_sas_addressed = None
                prior_supplement = (None,None)
                prior_named_fund = None
                prior_client_fund = None
                prior_german_fund = None
                continue
        if m[1] is not None:
            previous_explicit = None
            prior_addressed_quantity_held = False
            prior_sas_addressed = None
            prior_supplement = (None,None)
        fragment=flat[m.end(): starts[i].start() if i<len(starts) else len(flat)]
        # Exact reviewed source omits punctuation, not a second scope.
        if reviewed_eiffage and fragment.startswith(" la société BlackRock, Inc. (50 Hudson Yards, New York, 10001, Etats-Unis), agissant"):
            fragment=","+fragment
        # The source may expressly identify a declaration supplemented by a
        # second received letter. Preserve both receipt dates, never an inferred
        # public amendment. Accept shortened date only in the explicit same
        # month and year context; other unclear forms remain held.
        supplement_received, supplement_raw = None, None
        if fragment.startswith(", complété"):
            suppl=re.match(r"^, complété(?: notamment)? par un courrier reçu le ((?:1er|\d{1,2}) (?:janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre)(?: \d{4})?), la société ",fragment,re.I)
            if m[1] is None or suppl is None:
                reject("joint_concert_or_unrecognized_holder",declaration_ordinal=i)
                continue
            supplement_raw=suppl[1]
            parts=supplement_raw.lower().split()
            if len(parts)==2 and parts[1]!=m[1].lower().split()[1]:
                reject("ambiguous_supplement_receipt_date",declaration_ordinal=i)
                continue
            try:
                supplement_received=french_date(supplement_raw if len(parts)==3 else supplement_raw+" "+m[1].split()[2])
            except ValueError:
                reject("invalid_supplement_receipt_date",declaration_ordinal=i)
                continue
            fragment=fragment[suppl.end()-len(", la société "):]
        # Same plural letters may explicitly repeat the preceding declarant
        # without an address. Accept only exact matching named legal entity
        # and only when the preceding declaration also cited plural letters.
        same_plural = m[1] is None and m[0].lower() == "par les mêmes courriers"
        plural_holder = re.match(r"^, la société ([^()]{2,180}?) a déclaré avoir franchi",fragment,re.I) if same_plural else None
        # An addressless same-letter crossing is distinct from an intervening
        # numbered declaration of intention. Require the printed numbered
        # crossing, exact preceding addressed declarant and explicit receipt.
        same_singular = m[1] is None and m[0].lower() == "par le même courrier"
        single_holder = re.match(r"^, la société ([^()]{2,180}?) a déclaré avoir franchi", fragment, re.I) if same_singular else None
        same_sas=re.match(r"^, la société par actions simplifiée ([A-Za-z][A-Za-z0-9,.&'’ -]{1,150}?)\s*(\d{1,2}) a déclaré, à titre de régularisation, avoir franchi",fragment,re.I) if same_singular and linked_denoms else None
        printed_ordinal = None
        if same_sas:
            ordinals=re.findall(r"(?m)^\s*(\d{1,2})\.\s+Par le même courrier,\s+la société par actions simplifiée "
                +re.escape(same_sas[1])+r"\s*"+re.escape(same_sas[2])+r" a déclaré, à titre de régularisation, avoir franchi",text,re.I)
            if (len(ordinals)!=1 or int(ordinals[0])!=i or previous_explicit is None or prior_sas_addressed!=(same_sas[1],same_sas[2])
                    or previous_explicit[0]!=same_sas[1] or previous_explicit[2] or not previous_explicit[3]):
                reject("same_letter_addressless_sas_regularisation_not_linked",declaration_ordinal=i)
                continue
            printed_ordinal=int(ordinals[0])
            supplement_received,supplement_raw=prior_supplement
        if prior_addressed_quantity_held and not single_holder:
            reject("same_letter_prior_held_quantity_requires_exact_numbered_addressless_crossing",declaration_ordinal=i)
            continue
        if single_holder:
            ordinals = re.findall(r"(?m)^\s*(\d{1,2})\.\s+Par le même courrier,\s+la société "
                                  +re.escape(single_holder[1])+r"\s+a déclaré avoir franchi",text,re.I)
            if (len(ordinals)!=1 or previous_explicit is None or previous_explicit[0]!=single_holder[1]
                    or previous_explicit[2] or not previous_explicit[3]):
                reject("same_letter_addressless_declaration_requires_numbered_crossing_and_exact_previous_addressed_declarant", declaration_ordinal=i)
                continue
            printed_ordinal=int(ordinals[0])
            if printed_ordinal<i or (prior_addressed_quantity_held and (printed_ordinal!=3 or i!=2 or len(re.findall(r"(?m)^\s*2\.\s+Par le même courrier, la déclaration d['’]intention suivante a été effectuée",text,re.I))!=1)):
                reject("same_letter_printed_ordinal_conflicts_with_crossing_order",declaration_ordinal=i)
                continue
        # The Morgan Stanley address contains nested parentheses; only the
        # exact source-confirmed company, address and controlled aggregate
        # declaration syntax are permitted. The UBS label explicitly denotes
        # an investment-bank/wealth scope, not an independently verified entity.
        ms = re.match(r"^, la société (Morgan Stanley) \(c/o The Corporation Trust Company \(DE\), Corporation Trust Centre, 1209 Orange Street, Wilmington, Delaware DE 19801, Etats-Unis\) a déclaré avoir franchi en (?:hausse|baisse),",fragment) if reviewed_ms else None
        ubs = re.match(r"^, la société de droit suisse (UBS Group AG - Investment Bank & Global Wealth Management) \(Bahnhofstrasse 45, CH-8001 Zurich, Suisse\) a déclaré avoir franchi en (?:hausse|baisse),",fragment) if reviewed_ubs else None
        fdj = re.match(r"^, la société (Goldman Sachs International) \(Plumtree Court, 25 Shoe Lane, London, EC4A 4AU, Royaume-Uni\) a déclaré avoir franchi individuellement en (?:hausse|baisse),",fragment) if reviewed_fdj else None
        parvus = re.match(r"^, la société (Parvus European Opportunities Master Fund) \(P\.O\. Box 309 Ugland House, South Church Street, George Town, Grand Cayman KY1-1104, Iles Caïmans\) a déclaré avoir franchi individuellement en (?:hausse|baisse),",fragment) if reviewed_parvus else None
        if (reviewed_parvus and not parvus) or (reviewed_ms and not ms) or (reviewed_ubs and not ubs) or (reviewed_fdj and not fdj):
            reject("reviewed_explicit_scope_or_identity_not_corroborated",declaration_ordinal=i)
            continue
        # Only named legal entity holder explicitly in the declaration.
        holder=LEGAL.match(fragment)
        swiss=SWISS_INDIVIDUAL.match(fragment)
        bare=BARE_CORPORATION.match(fragment)
        bare_indirect=BARE_INDIRECT_INC.match(fragment)
        if reviewed_pernod:
            bare_indirect=re.match(r"^, (The Goldman Sachs Group, Inc\.) \(Corporation Trust Center, 1209 Orange Street, Wilmington, Delaware 19801, Etats-Unis\) a déclaré avoir franchi en (?:hausse|baisse), le "+DATE+r", indirectement par l['’]intermédiaire des sociétés qu['’]il contrôle,",fragment)
            if not bare_indirect:
                reject("reviewed_pernod_parent_scope_not_corroborated",declaration_ordinal=i)
                continue
        bare_individual=BARE_INDIVIDUAL_COMPANY.match(fragment)
        cdc=CDC_DECLARANT.match(fragment) if m[1] is not None and len(starts)==1 else None
        # A subsequent separately received declaration may omit the address
        # while repeating the exact earlier addressed manager AND named fund.
        # Require the repeated mandate and holding clauses before accepting it.
        fund_repeat = re.match(
            r"^, la société ([A-Za-z][A-Za-z0-9,.&'’ -]{1,150} Limited), agissant pour le compte du fonds (.{1,180}?) dont elle assure la gestion, a déclaré,? (?:à titre de régularisation, )?avoir franchi en (?:hausse|baisse),",
            fragment,re.I)
        if fund_repeat and (prior_named_fund!=(i-1,fund_repeat[1],fund_repeat[2]) or
                m[1] is None or not re.search(r"détenir, (?:à cette date, )?pour le compte dudit fonds,",fragment.split("Ce franchissement de seuil",1)[0],re.I)):
            fund_repeat=None
        # Separate dated declarations may repeat the exact preceding addressed
        # client-and-fund manager without address. Require both mandate and
        # holding wording in this new crossing and the prior validated row;
        # do not infer separately allocated clients or funds.
        client_fund_repeat = re.match(
            r"^, la société ([A-Za-z][A-Za-z0-9,.&'’ -]{1,150} Inc\.), agissant pour le compte de clients et de fonds dont elle assure la gestion\s*\d{0,2}, a déclaré avoir franchi en (?:hausse|baisse),",
            fragment,re.I)
        if client_fund_repeat and (prior_client_fund!=(i-1,client_fund_repeat[1]) or m[1] is None or
                not re.search(r"détenir, (?:à cette date, )?pour le compte desdits clients et fonds,",fragment.split("Ce franchissement de seuil",1)[0],re.I)):
            client_fund_repeat=None
        # Separate addressless declaration of the exact prior German GmbH,
        # repeated numbered source footnote and managed-funds mandate. Never
        # infer a second holder from a narrative mention or merely match dates.
        german_repeat=re.match(r"^, la société de droit allemand (DWS Investment GmbH)(\d{1,2}), agissant pour le compte de fonds dont elle assure la gestion, a déclaré avoir franchi en (?:hausse|baisse),",fragment,re.I)
        if german_repeat and (m[1] is None or prior_german_fund!=(i-1,german_repeat[1],german_repeat[2])
                or not re.search(r"détenir, (?:à cette date, )?pour le compte desdits fonds,",fragment.split("Ce franchissement de seuil",1)[0],re.I)):
            german_repeat=None
        if not (holder or swiss or bare or bare_indirect or bare_individual or plural_holder or single_holder or fund_repeat or client_fund_repeat or same_sas or cdc or german_repeat):
            reject("joint_concert_or_unrecognized_holder", declaration_ordinal=i)
            continue
        name=("par actions simplifiée "+same_sas[1] if same_sas else (ms or ubs or fdj or parvus or swiss or single_holder or client_fund_repeat or holder or bare or bare_indirect or bare_individual or plural_holder or fund_repeat or cdc or german_repeat)[1]).strip()
        numeric_sas = NUMERIC_SAS.match(fragment)
        if numeric_sas:
            proved=(numeric_name_evidence or {}).get(numeric_sas[1])
            if not proved:
                reject("numeric_declarant_name_footnote_unresolved", declaration_ordinal=i)
                continue
            name="par actions simplifiée "+proved
        legal_form = "AG" if swiss else None
        # The source may specify a legal form before the name ("la société
        # anonyme NAME") or include an explicit LLLP suffix. These are source
        # labels only, not proof of ultimate beneficial owner or identity.
        sas_form = re.fullmatch(r"par actions simplifiée\s+(.+)", name, re.I)
        prefixed_form = re.fullmatch(r"anonyme\s+(.+)", name, re.I)
        swiss_anonymous = re.fullmatch(r"anonyme de droit suisse\s+(.+)", name, re.I)
        eu_form = re.fullmatch(r"européenne\s+(.+)", name, re.I)
        swiss_addressed = re.fullmatch(r"de droit suisse (.+ AG)", name, re.I)
        american_company = re.fullmatch(r"de droit américain (.+ Company)", name, re.I)
        legal_basis = None
        artisan = re.match(r"^, la société de droit de l’Etat du Delaware (Artisan Partners Limited Partnership) 1 \(1209 Orange Street, Corporate Trust Center, c/o The Corporation Trust Company, Wilmington, Delaware 19801, Etats-Unis\), agissant pour le compte de fonds et de clients dont elle assure la gestion, a déclaré avoir franchi en baisse,",fragment) if reviewed_artisan else None
        if reviewed_artisan and not (artisan and m[1] and len(starts)==1 and re.search(r"(?m)^\s*1 Contrôlée par la société Artisan Investments GP LLC \(agissant en qualité de « general partner »\)",text) and re.search(r"détenir, pour le compte desdits fonds et clients,",fragment.split("Ce franchissement de seuil",1)[0])):
            reject("reviewed_legal_entity_mandate_not_corroborated",declaration_ordinal=i)
            continue
        dws_form=re.fullmatch(r"de droit allemand (DWS Investment GmbH)",name,re.I)
        german_addressed_marker=re.match(r"^, la société de droit allemand (DWS Investment GmbH)(\d{1,2}) \([^)]{3,220}\), agissant pour le compte de fonds dont elle assure la gestion, a déclaré avoir franchi en (?:hausse|baisse),",fragment,re.I)
        german_fund_name=dws_form[1] if dws_form else german_repeat[1] if german_repeat else None
        german_marker=german_addressed_marker[2] if german_addressed_marker else german_repeat[2] if german_repeat else None
        german_verified=bool(german_fund_name and german_marker and len(re.findall(r"(?m)^\s*"+german_marker+r"\s+DWS Investment GmbH agit en qualité d['’]« investment firm »",text,re.I))==1)
        vega=re.match(r"^, la société (Vega Investment Solutions)(\d{1,2}) \(43 avenue Pierre Mendès France, 75013 Paris\), agissant pour le compte du FCPE (.{1,120}?) dont elle assure la gestion, a déclaré avoir franchi en (?:hausse|baisse),",fragment,re.I)
        vega_verified=bool(vega and m[1] is not None and len(re.findall(r"(?m)^\s*"+vega[2]+r"\s+Contrôlée par Groupe BPCE\. La société Vega Investment Solutions déclare agir indépendamment", text,re.I))==1 and re.search(r"détenir, (?:à cette date, )?pour le compte dudit FCPE,",fragment.split("Ce franchissement de seuil",1)[0],re.I))
        if german_repeat and not german_verified:
            reject("repeated_german_manager_footnote_not_corroborated",declaration_ordinal=i)
            continue
        if r53_sg:
            if not re.match(r"^, la Société Générale \(29 boulevard Haussmann, 75009 Paris\) a déclaré avoir franchi en hausse,",fragment):
                reject("reviewed_sg_source_name_address_not_corroborated",declaration_ordinal=i);continue
            name="Société Générale"
            legal_form="société anonyme"
            legal_basis="literal name and address match corporate legal notice https://cib.societegenerale.com/en/legal-information/; source identity only; no canonical mapping"
        elif r52_cppib:
            if not (len(starts)==1 and re.match(r"^, la société de droit canadien Canada Pension Plan Investment Board \(CPPIB\)1 \([^)]{3,220}\) a déclaré avoir franchi en baisse,",fragment)
                and re.search(r"(?m)^\s*1 CPPIB est une Crown Corporation enregistrée au Canada en vertu du Canada Pension Plan Investment Board Act de 1997\.",text)
                and "514 actions ELIS représentant 1 028 droits de vote" in flat
                and "3 051 actions ELIS assimilées" in flat and "réglés exclusivement en espèces" in flat
                and "au titre d’un prêt de consommation d’actions conclu avec CPPIB" in flat):
                reject("reviewed_cppib_legal_or_component_scope_not_corroborated",declaration_ordinal=i)
                continue
            name="Canada Pension Plan Investment Board"
            legal_form="Crown Corporation"
            legal_basis="explicit statutory entity and numbered source note; no separate private holder or beneficial attribution"
        elif reviewed_invus:
            # Legal LP suffix and exact source-declared control footnote only;
            # never extract the individual from the numbered note.
            if (not holder or name!="Invus Public Equities, L.P." or len(starts)!=1 or
                    not re.match(r"^, la société Invus Public Equities, L\.P\. 1 \([^)]{3,220}\) a déclaré, à titre de régularisation, avoir franchi en baisse,",fragment)
                    or not re.search(r"(?m)^\s*1 Contrôlée par M\. [^\n]+\.$",text)
                    or supplement_received!="2026-07-23" or not re.search(r"détenir, à cette date et à ce jour,",fragment)):
                reject("reviewed_invus_legal_scope_or_supplement_not_corroborated",declaration_ordinal=i)
                continue
            legal_form="L.P."
            legal_basis="literal LP suffix and source numbered control note; no personal data or canonical parent staged"
        elif artisan:
            name=artisan[1]
            legal_form="Limited Partnership"
            legal_basis="explicit Delaware limited partnership, source numbered general-partner footnote and client/fund mandate; no canonical parent"
        elif german_verified:
            name=german_fund_name
            legal_form="GmbH"
            legal_basis="de droit allemand"
        elif eu_form:
            name = eu_form[1].strip()
            legal_form = "société européenne"
        elif swiss_addressed:
            name = swiss_addressed[1].strip()
            legal_form = "AG"
            legal_basis = "de droit suisse"
        elif american_company and re.search(r"La société "+re.escape(american_company[1])+r" déclare agir indépendamment",flat,re.I):
            # Source explicitly identifies the company by this unqualified
            # legal name in its explanatory note. No inferred parent or form.
            name = american_company[1].strip()
            legal_form = "Company"
            legal_basis = "de droit américain"
        elif sas_form:
            name = sas_form[1].strip()
            legal_form = "société par actions simplifiée"
            if numeric_sas:
                legal_basis = "literal numeric name resolved from adjacent raised footnote in PDF word geometry; not a parent identification"
        elif swiss_anonymous:
            name = swiss_anonymous[1].strip()
            legal_form = "société anonyme"
            legal_basis = "de droit suisse"
        elif prefixed_form:
            name = prefixed_form[1].strip()
            legal_form = "société anonyme"
        elif re.search(r"(?i)\bLLLP$", name):
            legal_form = "LLLP"
        elif re.search(r"(?i)\bLLP$", name):
            legal_form = "LLP"
        elif re.search(r"(?i)\bLP$", name) and re.search(re.escape(name)+r" est une « limited partnership »", flat, re.I):
            # Explicit source definition as a limited partnership required;
            # an uncorroborated suffix is not sufficient.
            legal_form = "LP"
        elif re.search(r"(?i)\bLP$", name):
            # An LP suffix can also be corroborated by the explicit numbered
            # general-partner footnote attached to this declarant. Never
            # extract the named individual, infer parent, or add other funds.
            gp_marker = re.match(r"^, la société "+re.escape(name)+r"\s*(\d{1,2})\s*\(",fragment,re.I)
            if gp_marker and len(re.findall(
                r"(?m)^\s*"+gp_marker[1]+r"\s+Contrôlée par son « general partner »(?:\s|$)",
                text,re.I))==1:
                legal_form = "LP"
                legal_basis = "literal LP suffix and linked general-partner footnote; not a canonical parent identification"
        elif re.search(r"(?i)\bCorporation$", name):
            legal_form = "Corporation"
        # A suffixless but explicitly addressed legal-company declaration can
        # report an individual crossing. Require both individual clauses, an
        # expressly non-crossing separate company and the exact same holder's
        # four corroborating amounts in the source table. No parent allocation.
        individual_addressed = bool((holder or bare_individual) and not re.search(r"\b(?:concert|et)\b",name,re.I) and re.fullmatch(r"[A-Za-z][A-Za-z0-9,.&'’ -]{1,150}",name)
            and re.match(r"^, "+(r"la société " if holder else "")+re.escape(name)+r"\s*\([^)]{3,220}\) a déclaré avoir franchi individuellement en (?:hausse|baisse),",fragment,re.I)
            and "Ce franchissement de seuil" in fragment
            and re.search(r"détenir, individuellement,",fragment.split("Ce franchissement de seuil",1)[0],re.I)
            and (re.search(r"[AÀ] cette occasion, la société (?!"+re.escape(name)+r"\b)[^()]{2,180}\([^)]{3,220}\) n['’]a franchi aucun seuil",fragment,re.I)
                or (bare_individual and re.search(r"[AÀ] cette occasion, (?!"+re.escape(name)+r"\b)[A-Za-z][A-Za-z0-9,.&'’ -]{1,150} Inc\.\s*\([^)]{3,220}\) n['’]a franchi aucun seuil",fragment,re.I))))
        reviewed_fidelity_sub=(notice_id=="226C1280" and pdf_isin=="FR0013506730" and issuer=="VALLOUREC"
            and name=="Fidelity Management & Research Company LLC")
        if reviewed_fidelity_sub:
            individual_addressed=bool(re.match(r"^, la société Fidelity Management & Research Company LLC1 \([^)]{3,220}\) a déclaré avoir franchi individuellement en baisse,",fragment)
                and re.search(r"détenir individuellement,",fragment.split("Ce franchissement de seuil",1)[0])
                and len(re.findall(r"(?m)^\s*1 Contrôlée par FMR LLC\.\s*$",text))==1
                and re.search(r"[AÀ] cette occasion, la société FMR LLC3 \([^)]{3,220}\) n['’]a franchi aucun seuil et détient, au "+DATE+r", indirectement par l['’]intermédiaire des sociétés qu['’]elle contrôle,",fragment))
        if bare_individual and not re.search(
            r"n['’]a franchi aucun seuil et détient, au "+DATE+r", indirectement par l['’]intermédiaire des sociétés qu['’]il contrôle,",
            fragment,re.I):
            individual_addressed=False
        # FDJ two explicitly numbered individually crossed source sections
        # each corroborate their own row independently. Parent non-crossing
        # amounts are different scopes, not a second position or parent link.
        if parvus:
            individual_addressed=bool(re.search(r"détenir, individuellement,",fragment.split("Ce franchissement de seuil",1)[0])
                and re.search(r"À cette occasion, la société Parvus Asset Management Jersey Limited2 n['’]a franchi aucun seuil et détient, au "+DATE+r", pour le compte de clients et fonds,",fragment))
        if fdj:
            individual_addressed=bool(re.search(r"détenir, (?:à cette date, )?individuellement,",fragment.split("Ce franchissement de seuil",1)[0])
                and re.search(r"A cette occasion, la société The Goldman Sachs Group, Inc\. \([^)]{3,220}\) a précisé n['’]avoir franchi aucun seuil et détient, au "+DATE+r", indirectement par l['’]intermédiaire des sociétés qu['’]elle contrôle,",fragment))
        if r52_gsi:
            individual_addressed=bool(len(starts)==1 and name=="Goldman Sachs International"
                and re.match(r"^, la société Goldman Sachs International1 \([^)]{3,220}\) a déclaré avoir franchi individuellement en hausse,",fragment)
                and re.search(r"(?m)^\s*1 Contrôlée par The Goldman Sachs Group, Inc\.\s*$",text)
                and re.search(r"À cette occasion, la société The Goldman Sachs Group, Inc\. \([^)]{3,220}\) n['’]a franchi aucun seuil et détient, au 14 juillet 2026,",fragment))
            if not individual_addressed:
                reject("reviewed_gsi_exact_individual_scope_not_corroborated",declaration_ordinal=i)
                continue
        if reviewed_gsi_single:
            individual_addressed=bool(len(starts)==1 and name=="Goldman Sachs International"
                and re.match(r"^, la société Goldman Sachs International \(Plumtree Court, 25 Shoe Lane, London, EC4A 4AU, Royaume-Uni\) a déclaré avoir franchi individuellement en (?:hausse|baisse),",fragment)
                and re.search(r"détenir, individuellement,",fragment.split("Ce franchissement de seuil",1)[0])
                and re.search(r"A cette occasion, la société The Goldman Sachs Group, Inc\. \([^)]{3,220}\) a précisé n['’]avoir franchi aucun seuil et détient, au "+DATE+r", indirectement par l['’]intermédiaire des sociétés qu['’]elle contrôle,",fragment))
            if not individual_addressed:
                reject("reviewed_single_individual_non_crossing_scope_not_corroborated",declaration_ordinal=i)
                continue
        # Two exact independently reviewed records with explicit source scopes.
        # The cooperative's single controlled company corroborates, but is
        # not added to, the cooperative's nonadditive threshold aggregate.
        crcam_verified=bool(reviewed_crcam and len(starts)==1 and m[1] and holder
            and re.match(r"^, la société coopérative Caisse Régionale de Crédit Agricole Mutuel de Centre France \(CRCAM\) \(1, avenue de la Libération, 63000 Clermont Ferrand\) a déclaré avoir franchi en hausse, le "+DATE+r", indirectement par l['’]intermédiaire de la société CACF Investissements Fonciers qu['’]elle contrôle,",fragment)
            and re.search(r"détenir indirectement,",fragment.split("Ce franchissement de seuil",1)[0]))
        castor_verified=bool(reviewed_castor and len(starts)==1 and m[1] and holder
            and re.match(r"^, la société Amundi Asset Management1 \(91-93 boulevard Pasteur, 75015 Paris\) agissant pour le compte du FCPE Castor VINCI dont elle assure la gestion, a déclaré avoir franchi en baisse, le "+DATE+r",",fragment)
            and re.search(r"et détenir,",fragment.split("Ce franchissement de seuil",1)[0])
            and len(re.findall(r"(?m)^\s*1 Amundi est une société anonyme détenue à 70% par le groupe Crédit Agricole\. Amundi Asset Management est contrôlée par",text))==1
            and re.search(r"Amundi et agit en toute indépendance vis-à-vis du groupe Crédit Agricole",text))
        if (reviewed_crcam and not crcam_verified) or (reviewed_castor and not castor_verified):
            reject("reviewed_cooperative_or_named_fund_scope_not_corroborated",declaration_ordinal=i)
            continue
        if crcam_verified:
            name="Caisse Régionale de Crédit Agricole Mutuel de Centre France"
            legal_form="société coopérative"
            legal_basis="source expressly identifies cooperative and controlled-company threshold scope; no canonical parent"
        if castor_verified:
            name="FCPE Castor VINCI"
            legal_form="FCPE"
            legal_basis="named employee investment fund scope, manager declares solely on its behalf; no manager beneficial position or canonical parent"
        ra_verified=bool(reviewed_ra_fund and len(starts)==1 and m[1] and holder
            and re.match(r"^, la société de droit américain RA Capital Management, L\.P\.1 \(200 Berkeley Street, 18th Floor, Boston, MA 02116 Etats-Unis\), agissant pour le compte du fonds RA Capital Healthcare Fund L\.P\. dont elle assure la gestion, a déclaré que le fonds RA Capital Healthcare Fund L\.P\. a franchi en hausse, le "+DATE+r",",fragment)
            and re.search(r"et détenir, pour le compte dudit fonds,",fragment.split("Ce franchissement de seuil",1)[0])
            and re.search(r"(?m)^\s*2\s+Dont 3 657 644 ADS représentant 18 288 220 actions DBV TECHNOLOGIES\.",text))
        if reviewed_ra_fund and not ra_verified:
            reject("reviewed_named_ra_fund_scope_not_corroborated",declaration_ordinal=i)
            continue
        if ra_verified:
            name="RA Capital Healthcare Fund L.P."
            legal_form="L.P."
            legal_basis="source expressly names the fund as crossing and the manager acting for that fund only; not manager or canonical parent holdings"
        if not legal_form and not ms and not ubs and not individual_addressed and not cdc and not vega_verified and not re.search(r"(?i)\b(?:inc\.?|llc|ltd\.?|limited|s\.?a\.?|plc|ag|gmbh|sas|co\.?|corp\.?)$",name):
            reject("holder_legal_entity_not_explicit", declaration_ordinal=i)
            continue
        if reviewed_avantage:
            individual_addressed=bool(name=="Avantage" and legal_form=="société anonyme" and len(starts)==1 and
                re.match(r"^, la société anonyme Avantage1 \(55 rue Sainte Anne, 75002 Paris\) a déclaré avoir franchi individuellement en hausse,",fragment)
                and re.search(r"et détenir individuellement",fragment.split("Ce franchissement de seuil",1)[0])
                and re.search(r"À cette occasion, le concert, composé de la société Avantage1,[\s\S]+?n['’]a franchi aucun seuil et détient, au 24 juillet 2026,",fragment))
            if not individual_addressed:
                reject("reviewed_individual_legal_company_scope_not_corroborated",declaration_ordinal=i)
                continue
        crossing=(INDIVIDUAL_CROSS if swiss or individual_addressed else CROSS).search(fragment)
        if reviewed_edenred:
            crossing=re.search(r"franchi en (hausse), (28 juillet 2026),",fragment) if name=="Rock Investment" and len(starts)==1 else None
        declaration_body=fragment.split("Ce franchissement de seuil",1)[0]
        if (swiss or individual_addressed or ms or ubs) and "Ce franchissement de seuil" not in fragment:
            reject("ambiguous_individual_and_related_holder_scope",declaration_ordinal=i)
            continue
        amounts=list(amount.finditer(declaration_body))
        exclusion_footnote = None
        if reviewed_wellington:
            ex=re.findall(r"(?m)^\s*1\s+Le déclarant a précisé détenir par ailleurs 2 998 729 actions VALEO pour le compte de clients \(non prises en compte dans la\s+détention visée au 1er alinéa\) pour lesquelles ceux-ci ont conservé l['’]exercice des droits de vote\.",text)
            if (len(ex)!=1 or name!="Wellington Management Group LLP" or len(amounts)!=1 or
                    "actions VALEO1 représentant" not in amounts[0][0] or
                    "agissant pour le compte de fonds et de clients," not in declaration_body or
                    "pour le compte desdits fonds et clients," not in declaration_body):
                reject("reviewed_wellington_exclusion_or_scope_not_corroborated",declaration_ordinal=i)
                continue
            exclusion_footnote=(1,"2998729")
        if reviewed_valeo_exclusion:
            ex=re.findall(r"(?m)^\s*2 Dont \(i\) 53 012 ADR VALEO \(représentant 26 506 actions VALEO\),[\s\S]*?déclarant a précisé détenir par ailleurs 310 304 actions VALEO pour le\s+compte de clients \(non prises en compte dans la\s+détention\s+visée au 1er alinéa\) pour lesquelles ceux-ci ont conservé l['’]exercice des\s+droits de vote\.",text) if notice_id=="226C1175" else re.findall(r"(?m)^\s*2 Dont \(i\) 53 012 ADR VALEO \(représentant 26 506 actions VALEO\),[\s\S]*?déclarant a précisé détenir par ailleurs 310 304 actions VALEO pour le compte de clients \(non prises en compte dans la détention\s+visée au 1er alinéa\) pour lesquelles ceux-ci ont conservé l['’]exercice des droits de vote\.",text)
            if (len(ex)!=1 or not holder or name!="BlackRock Inc." or len(amounts)!=1 or
                    "actions VALEO2 représentant" not in amounts[0][0] or
                    "agissant pour le compte de clients et de fonds dont elle assure la gestion1" not in declaration_body or
                    "détenir, pour le compte desdits clients et fonds," not in declaration_body):
                reject("reviewed_exclusion_footnote_or_mandate_not_corroborated",declaration_ordinal=i)
                continue
            exclusion_footnote=(2,"310304")
        if reviewed_janus_exclusion:
            ex=re.findall(r"(?m)^\s*2 Le déclarant a précisé détenir par ailleurs 83 217 actions QUADIENT S\.A\. pour le compte de clients \(non prises en compte dans la\s+détention visée au 1er alinéa\) pour lesquelles ceux-ci ont conservé l['’]exercice des droits de vote\.",text)
            if len(ex)!=1 or name!="Janus Henderson Investors UK Limited" or len(amounts)!=1 or "actions QUADIENT S.A.2 représentant" not in amounts[0][0] or "agissant pour le compte de fonds et de clients dont elle assure la gestion" not in declaration_body or "détenir pour le compte des desdits fonds et clients," not in declaration_body:
                reject("reviewed_janus_excluded_client_scope_not_corroborated",declaration_ordinal=i)
                continue
            exclusion_footnote=(2,"83217")
        if reviewed_eiffage:
            ex=re.findall(r"(?m)^\s*2 Dont \(i\) 1 275 ADR EIFFAGE \(représentant 255 actions EIFFAGE\),[\s\S]*?Le déclarant a précisé détenir par ailleurs 640 712 actions EIFFAGE pour le compte\s+de clients \(non prises en compte dans la détention visée au 1er alinéa\) pour lesquelles ceux-ci ont conservé l['’]exercice des droits de\s+vote\.",text)
            if (len(ex)!=1 or not holder or name!="BlackRock, Inc." or len(amounts)!=1 or
                    "actions EIFFAGE2 représentant" not in amounts[0][0] or
                    "agissant pour le compte de clients et de fonds dont elle assure la gestion" not in declaration_body or
                    "détenir, pour le compte desdits clients et fonds," not in declaration_body):
                reject("reviewed_exclusion_footnote_or_mandate_not_corroborated",declaration_ordinal=i)
                continue
            exclusion_footnote=(2,"640712")
        if r53_blackrock:
            if not (name=="BlackRock Inc." and len(amounts)==1 and "actions EXAIL TECHNOLOGIES2 représentant" in amounts[0][0]
                    and "agissant pour le compte de clients et de fonds dont elle assure la gestion1" in declaration_body
                    and "détenir, pour le compte desdits clients et fonds," in declaration_body
                    and re.search(r"Le déclarant a précisé détenir par ailleurs 3 021 actions EXAIL TECHNOLOGIES pour le compte de clients \(non prises en compte dans la détention visée au 1er alinéa\) pour lesquelles ceux-ci ont conservé l['’]exercice des droits de vote\.",flat)):
                reject("reviewed_r53_excluded_clients_not_corroborated",declaration_ordinal=i);continue
            exclusion_footnote=(2,"3021")
        noted_amounts = list(amount_noted.finditer(declaration_body))
        if noted_amounts:
            if len(noted_amounts)!=1 or amounts or not holder:
                reject("ambiguous_attached_amount_footnote",declaration_ordinal=i)
                continue
            noted=noted_amounts[0]
            mark=re.search(r"actions(\d{1,2}) ",noted[0])
            exclusions=re.findall(r"(?m)^\s*"+mark[1]+r"\s+Le déclarant a précisé détenir par ailleurs ("+NUM+r") actions "+issuer_pattern+r" pour le compte de clients \(non prises en compte dans la\s+détention visée au 1er alinéa\) pour lesquelles ceux-ci ont conservé l['’]exercice des droits de vote\.",text,re.I) if mark else []
            if (len(exclusions)!=1 or not re.search(r"agissant pour le compte de clients et de fonds dont elle assure la gestion",declaration_body,re.I)
                    or not re.search(r"détenir, pour le compte desdits clients et fonds,",declaration_body[:noted.start()],re.I)):
                reject("attached_amount_footnote_exclusion_not_corroborated",declaration_ordinal=i)
                continue
            exclusion_footnote=(int(mark[1]),str(qty(exclusions[0])))
            amounts=noted_amounts
        if not crossing or len(amounts)!=1:
            reject("ambiguous_position_or_crossing",declaration_ordinal=i)
            continue
        a=amounts[0]
        amount_issuer = issuer_alias if issuer_alias and re.search(r"actions "+re.escape(issuer_alias)+r"(?:\s*\d{1,2})? représentant",a[0], re.I) else None
        if m[1] is None:
            if previous_explicit is None or previous_explicit[0] != name or previous_explicit[2] != same_plural:
                reject("same_letter_declaration_without_matching_prior_declarant",declaration_ordinal=i)
                continue
            received=previous_explicit[1]
        else:
            received=french_date(m[1])
        asof=french_date(crossing[2])
        if not asof <= received <= notice_date or (supplement_received is not None and not received <= supplement_received <= notice_date):
            reject("invalid_declaration_chronology",declaration_ordinal=i)
            continue
        # A second independently received letter is an additional observation,
        # not an amendment or the subsequent declaration of intention. Accept
        # only the literal numbered crossing, same explicit addressed holder,
        # and separate dates corroborated by the prior validated declaration.
        second_letter=m[0].lower().startswith("par un second courrier reçu le ")
        if second_letter:
            second_ordinals=re.findall(r"(?m)^\s*(\d{1,2})\.\s+Par un second courrier reçu le "+re.escape(m[1])+r",\s+la société "+re.escape(name)+r"\s*\(",text,re.I)
            if (i!=2 or second_ordinals!=["2"] or not holder or prior_validated_separate is None
                    or prior_validated_separate[0]!=name or received<prior_validated_separate[1]
                    or asof<=prior_validated_separate[2]):
                reject("second_received_letter_identity_ordinal_or_dates_unresolved",declaration_ordinal=i)
                continue
        if fdj and (len(starts)!=2 or (i==2 and (prior_validated_separate is None
                or prior_validated_separate[0]!=name or received<=prior_validated_separate[1]
                or asof<=prior_validated_separate[2]))):
            reject("reviewed_individual_crossings_not_distinct_dates",declaration_ordinal=i)
            continue
        denom_marker=None
        if linked_denoms:
            marker = re.match(r"\s+de cette société\s*(\d{1,2})\.",declaration_body[a.end():],re.I)
            if not marker or int(marker[1]) in used_dated_denom_markers or not linked_denoms.get(int(marker[1]),(0,0,False))[2] or not re.search(r"détenir, à cette date,",declaration_body[:a.start()],re.I):
                reject("position_specific_dated_denominator_footnote_missing_or_ambiguous",declaration_ordinal=i)
                continue
            denom_marker=int(marker[1])
            capital,votes,_=linked_denoms[denom_marker]
            used_dated_denom_markers.add(denom_marker)
        shares=qty(a[1]); voting=shares if a[2].lower()=="autant de" else qty(a[3])
        if a[5] is None and a[6] is None and (a[2].lower()!="autant de" or capital!=votes) and not r52_cppib:
            reject("combined_percentage_without_explicit_equal_vote_and_capital_denominators",declaration_ordinal=i)
            continue
        cp=Decimal(a[4].replace(",",".")); vp=Decimal((a[5] or a[6] or a[4]).replace(",","."))
        # Both exact table lines must corroborate the printed cooperative
        # aggregate; the controlled-company name spans three layout lines.
        if crcam_verified:
            tables=re.findall(r"(?m)^\s*SAS CACF\s*\n\s*("+NUM+r")\s{2,}("+PCT+r")\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s*\n\s*Investissements Fonciers\s*$",text)
            total=re.findall(r"(?m)^\s*Total CRCAM\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s*$",text)
            if (len(tables)!=1 or len(total)!=1 or not re.search(r"(?m)^\s*Actions\s{2,}% capital\s{2,}Droits de vote\s{2,}% droits de vote\s*$",text)
                or any((qty(n),Decimal(p.replace(",",".")),qty(v),Decimal(w.replace(",",".")))!=(shares,cp,voting,vp) for n,p,v,w in tables+total)):
                reject("reviewed_cooperative_controlled_table_not_corroborated",declaration_ordinal=i)
                continue
        cdc_components = None
        if cdc:
            # Retain only exact literal source components as a witness to the
            # printed aggregate; do not create child observations or parent IDs.
            # The source's rounded percentages need not add, but numerators do.
            labels=("CDC (en direct)","CDC Croissance1","CDC Tech Premium2","Total CDC")
            component_matches=[re.findall(r"(?m)^\s*"+re.escape(label)+r"\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s*$",text) for label in labels]
            if (not CDC_CONTROL.search(declaration_body[:a.start()])
                    or not re.search(r"détenir, indirectement,",declaration_body[:a.start()],re.I)
                    or not re.search(r"(?m)^\s*Actions\s{2,}% capital\s{2,}Droits de vote\s{2,}% droits de vote\s*$",text)
                    or any(len(x)!=1 for x in component_matches)
                    or len(re.findall(r"(?m)^\s*1\s+Contrôlée à 100% par la CDC\.\s*$",text,re.I))!=1
                    or len(re.findall(r"(?m)^\s*2\s+SICAV gérée par la société de gestion CDC Croissance, elle-même détenue par la CDC\.\s*$",text,re.I))!=1):
                reject("public_institution_control_scope_table_or_notes_not_corroborated",declaration_ordinal=i)
                continue
            comp=[(qty(x[0][0]), Decimal(x[0][1].replace(",",".")), qty(x[0][2]), Decimal(x[0][3].replace(",","."))) for x in component_matches]
            if (comp[-1]!=(shares,cp,voting,vp) or comp[0]!=(0,0,0,0)
                    or sum(v[0] for v in comp[:-1])!=shares or sum(v[2] for v in comp[:-1])!=voting
                    or any(abs(Decimal(n)*100/capital-p)>Decimal("0.01") or abs(Decimal(v)*100/votes-w)>Decimal("0.01") for n,p,v,w in comp)):
                reject("public_institution_component_totals_not_corroborated",declaration_ordinal=i)
                continue
            cdc_components=[{"reported_scope_label":label,"reported_threshold_share_equivalent_count":str(n),"reported_capital_interest_pct":str(p),"reported_threshold_voting_rights_total":str(v),"reported_voting_rights_pct":str(w)} for label,(n,p,v,w) in zip(labels[:-1],comp[:-1])]
        ubs_components=None
        if ubs:
            labels=("UBS AG","UBS Europe SE","UBS Securities LLC","UBS Switzerland AG","Total UBS Group AG")
            component_matches=[re.findall(r"(?m)^\s*"+re.escape(label)+r"\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s*$",text) for label in labels]
            if any(len(x)!=1 for x in component_matches) or not re.search(r"(?m)^\s*Actions\s{2,}% capital\s{2,}Droits de vote\s{2,}% droits de vote\s*$",text):
                reject("reviewed_swiss_scope_table_not_corroborated",declaration_ordinal=i)
                continue
            comp=[(qty(x[0][0]), Decimal(x[0][1].replace(",",".")), qty(x[0][2]), Decimal(x[0][3].replace(",","."))) for x in component_matches]
            if (comp[-1]!=(shares,cp,voting,vp) or sum(v[0] for v in comp[:-1])!=shares or sum(v[2] for v in comp[:-1])!=voting
                    or any(abs(Decimal(n)*100/capital-p)>Decimal("0.01") or abs(Decimal(v)*100/votes-w)>Decimal("0.01") for n,p,v,w in comp)):
                reject("reviewed_swiss_scope_component_totals_not_corroborated",declaration_ordinal=i)
                continue
            ubs_components=[{"reported_scope_label":label,"reported_threshold_share_equivalent_count":str(n),"reported_capital_interest_pct":str(p),"reported_threshold_voting_rights_total":str(v),"reported_voting_rights_pct":str(w)} for label,(n,p,v,w) in zip(labels[:-1],comp[:-1])]
            legal_basis="literal Swiss AG business-scope designation; source table total independently corroborated; no canonical identity"
            if notice_id=="226C1454":
                # The separate assimilation subtotal does not match the
                # explicitly enumerated three derivative components. Keep
                # that entire subset held, even when threshold total and its
                # attributed-entity table independently reconcile.
                subtotal=re.findall(r"la société UBS Group AG a précisé détenir, indirectement par l['’]intermédiaire des sociétés qu['’]elle contrôle, ("+NUM+r") actions SOITEC \(prises en compte dans la détention par assimilation visée ci-dessus\) dont",fragment)
                labels=("right to recall of lent shares","right to substitute shares delivered as collateral","right of use over shares")
                components=[re.findall(r"("+NUM+r") actions SOITEC résultant d['’]un contrat de « "+re.escape(label)+r" »",fragment) for label in labels]
                if len(subtotal)!=1 or any(len(x)!=1 for x in components):
                    reject("independent_assimilation_subset_scope_not_corroborated",declaration_ordinal=i)
                    continue
                subtotal=qty(subtotal[0]);comp_sum=sum(qty(x[0]) for x in components)
                if comp_sum!=subtotal:
                    reject("reported_assimilation_subset_components_conflict",declaration_ordinal=i,
                           reported_assimilation_subset_equivalent_count=str(subtotal),
                           reported_assimilation_component_sum=str(comp_sum),
                           reported_assimilation_component_equivalents=[str(qty(x[0])) for x in components],
                           reported_scope_policy="separate assimilation subset held; independently reconciled attributed aggregate only")
        if ms:
            legal_basis="explicit addressed company and identical nested address; exact legal form unverified"
        if individual_addressed:
            table = re.findall(r"(?m)^\s*"+re.escape(name)+r"\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s*$",text)
            if reviewed_avantage:
                table=re.findall(r"(?m)^\s*Avantage1\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s*$",text)
                if len(table)!=1 or shares!=3880015 or voting!=6673827 or not re.search(r"de cette société2\.",declaration_body[a.end():]):
                    reject("reviewed_avantage_individual_row_not_corroborated",declaration_ordinal=i)
                    continue
                reject("noncrossing_private_concert_scope_held",declaration_ordinal=i,reported_scope_policy="separate concert did not cross; no private members or holdings staged")
            if fdj:
                # Match only that declaration's numbered section, not a
                # best-fitting row elsewhere in a multi-date source.
                boundaries=list(re.finditer(r"(?m)^\s*([12])\.\s+Par (?:un )?courrier reçu le "+DATE+r", la société Goldman Sachs International",text))
                if [m[1] for m in boundaries]!=["1","2"] or i>2:
                    reject("reviewed_individual_sections_not_corroborated",declaration_ordinal=i)
                    continue
                section=text[boundaries[i-1].start():boundaries[i].start() if i<2 else len(text)]
                table=re.findall(r"(?m)^\s*"+re.escape(name)+r"\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s*$",section)
                # A distinct non-crossing aggregate explicitly differs by
                # one equivalent in its narrative and table on September 4.
                # Retain the discrepancy as a held non-crossing scope, not
                # an alteration to the individually verified crossing.
                parent_table=re.findall(r"(?m)^\s*Total Goldman Sachs Group, Inc\.\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s*$",section)
                parent_amounts=list(amount.finditer(fragment.split("A cette occasion,",1)[1].split("Au titre de l’article",1)[0]))
                if len(parent_table)!=1 or len(parent_amounts)!=1:
                    reject("reviewed_distinct_non_crossing_scope_not_corroborated",declaration_ordinal=i)
                    continue
                par=parent_amounts[0]; par_num=qty(par[1]); par_vote=par_num if par[2].lower()=="autant de" else qty(par[3])
                if (qty(parent_table[0][0]),qty(parent_table[0][2]))!=(par_num,par_vote):
                    reject("non_crossing_scope_narrative_table_amount_conflict",declaration_ordinal=i,
                           reported_non_crossing_scope_name="The Goldman Sachs Group, Inc.",
                           reported_narrative_equivalent_count=str(par_num),reported_narrative_voting_rights_total=str(par_vote),
                           reported_table_equivalent_count=str(qty(parent_table[0][0])),reported_table_voting_rights_total=str(qty(parent_table[0][2])),
                           reported_scope_policy="non-crossing aggregate not staged, independent individual crossing separately tested")
            if reviewed_gsi_single:
                parent_match=re.search(r"A cette occasion, la société The Goldman Sachs Group, Inc\. \([^)]{3,220}\) a précisé n['’]avoir franchi aucun seuil et détient, au ("+DATE+r"), indirectement",fragment)
                parent_label="Total Goldman Sachs Group, Inc." if issuer=="FDJ UNITED" else "Total The Goldman Sachs Group, Inc."
                parent_table=re.findall(r"(?m)^\s*"+re.escape(parent_label)+r"\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s*$",text)
                parent_amounts=list(amount.finditer(fragment[parent_match.start():].split("Au titre de l’article",1)[0])) if parent_match else []
                if (not parent_match or french_date(parent_match[1])!=asof or len(parent_table)!=1
                        or len(parent_amounts)!=1 or not re.search(r"(?m)^\s*Actions\s{2,}% capital\s{2,}Droits de vote\s{2,}% droits de vote\s*$",text)):
                    reject("reviewed_single_non_crossing_parent_table_or_date_not_corroborated",declaration_ordinal=i)
                    continue
                par=parent_amounts[0]
                par_num=qty(par[1]);par_vote=par_num if par[2].lower()=="autant de" else qty(par[3])
                par_pct=(Decimal(par[4].replace(",",".")),Decimal((par[5] or par[6] or par[4]).replace(",",".")))
                parent_values=(qty(parent_table[0][0]),Decimal(parent_table[0][1].replace(",",".")),qty(parent_table[0][2]),Decimal(parent_table[0][3].replace(",",".")))
                if parent_values!=(par_num,par_pct[0],par_vote,par_pct[1]) or par_num<shares or par_vote<voting:
                    if not (reviewed_fdj_conflict and par_num==par_vote==13589052 and
                            par_pct==(Decimal("7.33"),Decimal("5.08")) and
                            parent_values==(3589052,Decimal("7.33"),3589052,Decimal("5.08"))):
                        reject("reviewed_single_non_crossing_parent_mismatched_source_literals",declaration_ordinal=i)
                        continue
                    reject("non_crossing_scope_narrative_table_amount_conflict",declaration_ordinal=i,
                        reported_non_crossing_scope_name="The Goldman Sachs Group, Inc.",
                        reported_narrative_equivalent_count=str(par_num),reported_narrative_voting_rights_total=str(par_vote),
                        reported_table_equivalent_count=str(parent_values[0]),reported_table_voting_rights_total=str(parent_values[2]),
                        reported_scope_policy="non-crossing aggregate not staged, independent individually crossed scope separately tested")
            four_match=(len(table)==1 and
                        (qty(table[0][0]), Decimal(table[0][1].replace(",",".")), qty(table[0][2]), Decimal(table[0][3].replace(",",".")))==(shares,cp,voting,vp))
            # Two-column combined table is separately supported only with the
            # exact header and identical shares/votes and capital/vote ratios.
            combined = re.findall(r"(?m)^\s*"+re.escape(name)+r"\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s*$",text)
            combined_match=(not table and shares==voting and cp==vp and
                capital==votes and len(combined)==1 and
                bool(re.search(r"(?m)^\s*Actions et droits de vote\s{2,}% capital et droits de vote\s*$",text)) and
                (qty(combined[0][0]),Decimal(combined[0][1].replace(",",".")))==(shares,cp))
            if not (four_match or combined_match):
                reject("individual_holder_table_not_corroborated",declaration_ordinal=i)
                continue
            legal_basis="explicit addressed company, individual crossing and holding, corroborated source table; exact legal form unknown"
            if parvus:legal_basis="source expressly names and addresses the self-declaring master fund; table corroborates individual threshold; exact legal form unknown"
        if reviewed_valeo:
            # Exact nonadditive parent disclosure, corroborated independently by table total.
            tab=re.findall(r"(?m)^\s*Total Goldman Sachs Group, Inc\.\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s*$",text)
            if notice_id=="226C1176":
                boundaries=list(re.finditer(r"(?m)^\s*([12])\.\s+Par un courrier reçu le 29 juillet 2026, la société The Goldman Sachs Group, Inc",text))
                if [m[1] for m in boundaries]!=["1","2"] or len(starts)!=2 or not re.search(r"de cette société1, répartis comme suit",declaration_body[a.end():]):
                    reject("reviewed_valeo_section_number_or_denominator_not_corroborated",declaration_ordinal=i)
                    continue
                section=text[boundaries[i-1].start():boundaries[i].start() if i==1 else len(text)]
                tab=re.findall(r"(?m)^\s*Total Goldman Sachs Group, Inc\.\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s*$",section)
                if i==1:
                    reject("reviewed_indirect_group_narrative_table_conflict",declaration_ordinal=i,reported_narrative_equivalents=str(shares),reported_table_equivalents=str(qty(tab[0][0])) if len(tab)==1 else None)
                    continue
            if (name!="The Goldman Sachs Group, Inc" or len(tab)!=1 or
                    not re.search(r"indirectement par l['’]intermédiaire des sociétés qu['’]elle contrôle",declaration_body) or
                    not re.search(r"détenir, indirectement,",declaration_body) or
                    (qty(tab[0][0]),Decimal(tab[0][1].replace(",",".")),qty(tab[0][2]),Decimal(tab[0][3].replace(",",".")))!=(shares,cp,voting,vp)):
                reject("reviewed_indirect_group_table_not_corroborated",declaration_ordinal=i)
                continue
        if reviewed_pernod:
            # Single parent crossing, or three independently numbered sections.
            # Explicit section-specific attached markers and identical printed
            # denominators, never a fit-selected denominator.
            section_markers=re.findall(r"(?m)^\s*([123]) Sur la base d['’]un capital composé de 252 269 195 actions représentant 303 015 860 droits de vote",text)
            expected_count=1 if notice_id in ("226C1205","226C1171") or r51_pernod else 3
            scoped=bool(m[1] and len(starts)==expected_count and section_markers==[str(j) for j in range(1,expected_count+1)]
                and re.search(r"de cette société"+str(i)+r"[.,]",declaration_body[a.end():])
                and re.search(r"indirectement par l['’]intermédiaire des sociétés qu['’]il contrôle",declaration_body)
                and re.search(r"et détenir, indirectement,",declaration_body))
            if expected_count==3:
                scoped=scoped and len(re.findall(r"(?m)^\s*"+str(i)+r"\.\s+Par courrier reçu le ",text))==1 and (i==3 or "à cette date," in declaration_body)
            if not scoped:
                reject("reviewed_pernod_parent_section_or_numbered_denominator_not_corroborated",declaration_ordinal=i)
                continue
            if expected_count==3 and i==3:
                tab=re.findall(r"(?m)^\s*Total The Goldman Sachs Group, Inc\.\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s*$",text)
                if len(tab)!=1 or (qty(tab[0][0]),Decimal(tab[0][1].replace(",",".")),qty(tab[0][2]),Decimal(tab[0][3].replace(",",".")))!=(shares,cp,voting,vp) or not re.search(r"À cette occasion, la société Goldman Sachs International a franchi individuellement en hausse le seuil de 5% du capital de la société PERNOD RICARD",fragment):
                    reject("reviewed_pernod_parent_table_or_individual_scope_not_corroborated",declaration_ordinal=i)
                    continue
                reject("overlapping_individual_crossing_no_separate_dated_scope",declaration_ordinal=i,
                    reported_scope_policy="group total is nonadditive; related GSI individual crossing held, no separate date inferred")
        if reviewed_edenred:
            components=re.findall(r"(?m)^\s*-\s+("+NUM+r") actions EDENRED résultant de la détention d['’]un contrat « call options » à dénouement physique,\s+exerçables par tranche jusqu['’]entre le 4 janvier 2027 et le 31 mai 20273",text)
            if (components!=["9 399 936","9 558 031"] or sum(qty(v) for v in components)!=shares or shares!=voting or
                    not re.search(r"3 Pour chacun de ces deux contrats de « call options », la méthode de dénouement est par défaut en espèces\. Rock Investment\s+peut toutefois opter pour un dénouement physique en actions, à sa seule initiative, avant la première date d'expiration\.",text) or
                    not re.search(r"le déclarant a précisé détenir 18 957 967 actions EDENRED \(prises en compte dans la détention par assimilation visée au 1er alinéa\)",fragment,re.I)):
                reject("reviewed_call_options_settlement_or_component_scope_not_corroborated",declaration_ordinal=i)
                continue
        if reviewed_fmr_shared:
            tab=re.findall(r"(?m)^\s*Total FMR LLC\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s*$",text)
            extra=re.search(r"Le déclarant a précisé détenir, au ("+DATE+r"),\s*",fragment)
            ex=amount.match(fragment,extra.end()) if extra else None
            if (name!="FMR LLC" or len(shared)!=1 or len(tab)!=2 or not ex or
                    not re.search(r"de cette société2,?\s*répartis comme suit",declaration_body[a.end():],re.I) or
                    not re.search(r"de cette société2,?\s*répartis comme suit",fragment[ex.end():],re.I) or
                    not re.search(r"(?m)^\s*1 FMR LLC est une société holding d’un groupe indépendant de sociétés, agissant pour le compte de fonds,",text) or
                    (qty(tab[0][0]),Decimal(tab[0][1].replace(",",".")))!=(shares,cp) or
                    (qty(tab[1][0]),Decimal(tab[1][1].replace(",",".")))!=(qty(ex[1]),Decimal(ex[4].replace(",","."))) or
                    not asof<french_date(extra[1])<=received):
                reject("reviewed_shared_denominator_or_scope_not_corroborated",declaration_ordinal=i)
                continue
            eq=qty(ex[1]); epc=Decimal(ex[4].replace(",",".")); epv=Decimal((ex[5] or ex[6] or ex[4]).replace(",","."))
            if ex[2].lower()!="autant de" or epc!=epv or abs(Decimal(eq)*100/capital-epc)>Decimal("0.01"):
                reject("reviewed_shared_additional_aggregate_arithmetic_conflict",declaration_ordinal=i)
                continue
            reject("additional_dated_non_crossing_holding_outside_threshold_adapter",declaration_ordinal=i,
                reported_additional_position_dates=[french_date(extra[1])],reported_additional_threshold_share_equivalent_count=str(eq),
                reported_additional_threshold_voting_rights_total=str(eq),reported_additional_capital_interest_pct=str(epc),
                reported_additional_voting_rights_pct=str(epv),reported_additional_capital_denominator=str(capital),
                reported_additional_voting_rights_denominator=str(votes),reported_denominator_footnote=2,
                reported_scope_policy="literal same denominator labelled at this date and at present, distinct later aggregate held")
        if reviewed_ubs_ubisoft:
            # Printed group total conflicts with threshold narrative, even
            # though constituent rows sum to the narrative. Never select a
            # total by arithmetic; retain both literals in quarantine.
            tab=re.findall(r"(?m)^\s*Total UBS Group AG\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s*$",text)
            scope=bool(re.search(r"indirectement, par l['’]intermédiaire des sociétés qu['’]elle contrôle",declaration_body)
                and re.search(r"détenir, directement et indirectement,",declaration_body))
            if not (scope and name=="UBS Group AG" and shares==voting==2368636 and len(tab)==1 and qty(tab[0][0])==qty(tab[0][2])==2263636):
                reject("reviewed_ubs_mixed_scope_not_corroborated",declaration_ordinal=i)
            else:
                reject("reviewed_ubs_mixed_scope_narrative_table_conflict",declaration_ordinal=i,
                    reported_holder_name=name,reported_narrative_equivalents=str(shares),reported_table_equivalents=str(qty(tab[0][0])),
                    reported_threshold_position_date=asof,declaration_received_date=received,
                    reported_scope_policy="indirect controlled-entity crossing; directly and indirectly held aggregate; printed group table conflict; no selected or additive holding")
            continue
        if r52_cppib and not (shares==3565 and voting==4079 and cp==vp==Decimal("0.002") and shares==514+3051 and voting==1028+3051 and
                abs(Decimal(shares)*100/capital-cp)<=Decimal("0.0005") and abs(Decimal(voting)*100/votes-vp)<=Decimal("0.0005") and
                re.search(r"de cette société3\.",declaration_body[a.end():])):
            reject("reviewed_cppib_combined_rounded_ratio_or_scope_conflict",declaration_ordinal=i)
            continue
        sg_components=None
        if r53_sg:
            labels=("Détention (effective)","Détention (par assimilation)","Total Société Générale")
            matches=[re.findall(r"(?m)^\s*"+re.escape(label)+r"\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s*$",text) for label in labels]
            if not (all(len(x)==1 for x in matches) and shares==voting==21679288 and cp==vp==Decimal("15.01") and capital==votes==144472611):
                reject("reviewed_sg_combined_table_not_corroborated",declaration_ordinal=i);continue
            vals=[(qty(x[0][0]),Decimal(x[0][1].replace(",","."))) for x in matches]
            if vals!=[(6788793,Decimal("4.70")),(14890495,Decimal("10.31")),(shares,cp)] or sum(n for n,_ in vals[:2])!=shares or any(abs(Decimal(n)*100/capital-c)>Decimal("0.01") for n,c in vals):
                reject("reviewed_sg_combined_table_conflict",declaration_ordinal=i);continue
            sg_components=[{"reported_scope_label":label,"reported_threshold_share_equivalent_count":str(n),"reported_threshold_voting_rights_total":str(n),"reported_capital_interest_pct":str(c),"reported_voting_rights_pct":str(c)} for label,(n,c) in zip(labels[:-1],vals[:-1])]
        r52_components=None
        if r52_mixed_ubs or r52_invesco or r52_jpm:
            if r52_mixed_ubs:
                labels=("UBS AG","UBS Switzerland AG","Total UBS Group AG")
                scope=(name=="UBS Group AG" and "indirectement, par l’intermédiaire des sociétés qu’elle contrôle" in declaration_body
                    and "détenir, directement et indirectement," in declaration_body)
            elif r52_invesco:
                labels=("Invesco Advisers, Inc.","Invesco Asset Management Limited","Invesco Capital Management LLC","Invesco Management SA","Total Invesco Ltd.")
                scope=(name=="Invesco Ltd." and "agissant pour le compte de fonds dont elle assure la gestion" in declaration_body)
            elif r53_jpm:
                labels=("JP Morgan Securities LLC","JP Morgan Securities plc","Total JP Morgan Chase & Co.")
                scope=(name=="JP Morgan Chase & Co." and "À cette occasion, la société JP Morgan Securities plc a franchi individuellement en hausse les mêmes seuils." in flat
                    and "indirectement par l’intermédiaire des sociétés qu’elle contrôle" in declaration_body and "détenir, indirectement," in declaration_body)
            else:
                labels=("J.P. Morgan Securities LLC","J.P. Morgan Securities plc","Total JPMorgan Chase & Co.")
                scope=(name=="JP Morgan Chase & Co." and "À cette occasion, la société J.P. Morgan Securities plc a franchi individuellement en hausse le même seuil." in flat
                    and "indirectement par l’intermédiaire des sociétés qu’elle contrôle" in declaration_body and "détenir, indirectement," in declaration_body)
            table=[re.findall(r"(?m)^\s*"+re.escape(label)+r"\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s*$",text) for label in labels]
            if not (scope and all(len(v)==1 for v in table)):
                reject("reviewed_r52_corporate_scope_table_not_corroborated",declaration_ordinal=i);continue
            vals=[(qty(v[0][0]),Decimal(v[0][1].replace(",",".")),qty(v[0][2]),Decimal(v[0][3].replace(",","."))) for v in table]
            if (vals[-1]!=(shares,cp,voting,vp) or sum(v[0] for v in vals[:-1])!=shares or sum(v[2] for v in vals[:-1])!=voting
                or any(abs(Decimal(n)*100/capital-c)>Decimal("0.01") or abs(Decimal(v)*100/votes-w)>Decimal("0.01") for n,c,v,w in vals)):
                reject("reviewed_r52_corporate_scope_table_component_conflict",declaration_ordinal=i);continue
            r52_components=[{"reported_scope_label":label,"reported_threshold_share_equivalent_count":str(n),"reported_capital_interest_pct":str(c),"reported_threshold_voting_rights_total":str(v),"reported_voting_rights_pct":str(w)} for label,(n,c,v,w) in zip(labels[:-1],vals[:-1])]
            if r53_invesco and "À cette occasion, la société Invesco Asset Management Limited a franchi en hausse le même seuil." not in flat:
                reject("reviewed_r53_invesco_overlap_not_corroborated",declaration_ordinal=i);continue
            if r52_jpm or r53_invesco:
                reject("overlapping_individual_crossing_held_nonadditive",declaration_ordinal=i,reported_holder_name=labels[1],
                    reported_threshold_share_equivalent_count=str(vals[1][0]),reported_threshold_voting_rights_total=str(vals[1][2]),
                    reported_capital_interest_pct=str(vals[1][1]),reported_voting_rights_pct=str(vals[1][3]),
                    reported_threshold_position_date=asof,declaration_received_date=received,
                    reported_scope_policy="literal individual threshold crossing overlaps source group table; not additive; held for #75")
        if r52_gsi:
            t=re.findall(r"(?m)^\s*Total The Goldman Sachs Group, Inc\.\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s{2,}("+NUM+r")\s{2,}("+PCT+r")\s*$",text)
            if (len(t)!=1 or qty(t[0][0])!=16926232 or qty(t[0][2])!=16926232 or "16 926 232 actions UBISOFT ENTERTAINMENT" not in flat
                or shares!=15666059 or voting!=15666059):
                reject("reviewed_gsi_non_crossing_parent_table_conflict",declaration_ordinal=i);continue
        if (abs(Decimal(shares)*100/capital-cp)>Decimal("0.01") or
            abs(Decimal(voting)*100/votes-vp)>Decimal("0.01")):
            reject("denominator_percentage_mismatch",declaration_ordinal=i)
            if (m[1] is not None and not linked_denoms and not supplement_received and holder and not individual_addressed
                    and re.fullmatch(r"[A-Za-z][A-Za-z0-9,.&'’ -]{1,150} Co\.",name)
                    and re.match(r"^, la société "+re.escape(name)+r"\s*\([^)]{3,220}\) a déclaré avoir franchi en (?:hausse|baisse),",fragment,re.I)
                    and len(re.findall(r"(?m)^\s*1\.\s+Par courrier reçu le "+re.escape(m[1])+r",\s+la société "+re.escape(name)+r"\s*\(",text,re.I))==1
                    and i==1 and len(starts)==2):
                # The explicitly named and addressed declarant and receipt
                # can support an independently valid same-letter crossing.
                # Keep the first quantitative row rejected, never repair it.
                previous_explicit=(name,received,False,True)
                prior_addressed_quantity_held=True
                quarantines[-1].update(reported_threshold_share_equivalent_count=str(shares),
                    reported_threshold_voting_rights_total=str(voting),reported_capital_interest_pct=str(cp),
                    reported_voting_rights_pct=str(vp),reported_capital_denominator=str(capital),
                    reported_voting_rights_denominator=str(votes),
                    reported_threshold_position_date=asof,declaration_received_date=received,
                    reported_amount_policy="printed source values fail percentage arithmetic; never correct or admit")
            continue
        fund_scope = None
        if sas_form:
            fund_match = re.search(r"agissant pour le compte du fonds (.{1,180}?) dont elle assure la gestion",fragment,re.I)
            if fund_match:
                fund_scope = fund_match[1].strip()
        elif re.search(r"\bLimited$",name,re.I) and (holder or fund_repeat):
            # Exact named-fund mandate AND the actual holding on behalf of
            # that fund: retain source scope, not a manager-level holding.
            fund_match=re.search(r"agissant pour le compte du fonds (.{1,180}?) dont elle assure la gestion",declaration_body,re.I)
            if fund_match and re.search(r"détenir, (?:à cette date, )?pour le compte dudit fonds,",declaration_body,re.I):
                fund_scope=fund_match[1].strip()
                if holder:
                    prior_named_fund=(i,name,fund_scope)
                elif fund_repeat:
                    # Explicit additional dated holding is not the crossing.
                    # Keep raw evidence and a distinct review marker; do not
                    # silently merge it with either threshold event.
                    extra=[]
                    for x in re.finditer(r"Le déclarant,? a précisé détenir, au ("+DATE+r"),\s*",fragment,re.I):
                        y=amount.match(fragment,x.end())
                        # Included derivative components do not carry the
                        # aggregate's vote and percentage grammar.
                        if y:
                            extra.append(french_date(x[1]))
                    if extra:
                        reject("additional_dated_non_crossing_holding_outside_threshold_adapter",
                               declaration_ordinal=i, reported_additional_position_dates=extra)
        client_mandate_scope = (
            legal_form == "LP" and bool(re.search(
                r"agissant pour le compte de clients dans le cadre d['’]un mandat de gestion", declaration_body, re.I))
            and bool(re.search(r"pour le compte desdits clients", declaration_body, re.I))
        )
        # A manager that explicitly acts for both unidentified clients and
        # managed funds reports their combined threshold total, not its own
        # beneficial holding. Require both clauses in the declaration itself,
        # rather than interpreting an intention or footnote as holder evidence.
        client_fund_scope = (
            (bool(re.search(r"agissant pour le compte de clients et de fonds (?:dont elle assure la gestion|sous gestion)", declaration_body, re.I))
             and bool(re.search(r"pour le compte desdits clients et fonds", declaration_body, re.I)))
            # Source explicitly reverses funds/clients and may repeat the
            # article 'des' before 'desdits'; accept only this paired wording.
            or (bool(re.search(r"agissant pour le compte de fonds et de clients dont elle assure la gestion",declaration_body,re.I))
                and bool(re.search(r"pour le compte (?:des )?desdits fonds et clients",declaration_body,re.I)))
        )
        if r53_mfs:
            if not (name=="Massachusetts Financial Services Company" and "agissant pour le compte de clients et de fonds dont elle assure la gestion" in declaration_body
                    and "Contrôlée par la société Sun Life Financial coté à la bourse de Toronto. La société Massachusetts Financial Services Company déclare agir indépendamment de la personne qui la contrôle" in flat):
                reject("reviewed_r53_independent_managed_mandate_not_corroborated",declaration_ordinal=i);continue
            client_fund_scope=True
        if reviewed_wellington and exclusion_footnote:
            client_fund_scope=True
        if client_fund_scope and holder and m[1] is not None and not client_fund_repeat:
            prior_client_fund=(i,name)
        # Source may explicitly report the combined holdings of managed funds,
        # distinct from a single named fund or client-and-fund aggregate.
        # Both mandate and holding clauses are needed: never infer allocation.
        managed_fund_scope = (
            bool(re.search(r"agissant pour le compte de fonds dont elle assure la gestion", declaration_body, re.I))
            and bool(re.search(r"pour le compte desdits fonds", declaration_body, re.I))
        )
        # A narrower fund mandate does not prove that this entity manages
        # those funds. Both literal clauses are required; no named fund or
        # ownership allocation is inferred.
        unnamed_fund_mandate_scope=(
            bool(re.search(r"agissant pour le compte de fonds, a déclaré", declaration_body,re.I)) and
            bool(re.search(r"détenir, pour le compte desdits fonds,", declaration_body,re.I))
        )
        # Exact numbered source footnote tied to the declarant: an adviser
        # acting for funds and explicitly aggregating positions is not the
        # beneficial holder or a source of separately additive fund holdings.
        adviser_marker=re.match(r", la société "+re.escape(name)+r"\s*(\d{1,2})\s*\(",fragment,re.I)
        fund_adviser_scope=bool(adviser_marker and re.search(
            r"(?m)^\s*"+adviser_marker[1]+r"\s+Agissant en qualité d['’]« investment adviser » pour le compte de fonds\.\s*"
            +re.escape(name)+r" agrège notamment les\s+positions détenues par\b",text,re.I))
        # Require the explicit controlled-entity crossing and holding clauses;
        # this is a reported scope, not an inferred ultimate parent or split.
        indirect_scope=(
            bool(re.search(r"indirectement,? par l['’]intermédiaire des sociétés qu['’](?:elle|il) contrôle",declaration_body[:a.start()],re.I))
            and bool(re.search(r"détenir,? (?:à cette date,? )?indirectement,?",declaration_body[:a.start()],re.I)))
        if (bare_indirect or ms or ubs) and not indirect_scope:
            reject("bare_indirect_corporate_holding_scope_not_corroborated",declaration_ordinal=i)
            continue
        # Only a literal, source-identified, cash-settled equity swap count that
        # exactly equals the aggregate and explicitly belongs to the first
        # paragraph is retained as a qualifier. Never subtract, infer direct
        # shares or add the exposure as another position.
        cash_swap = list(re.finditer(
            r"a précisé détenir ("+NUM+r") actions "+issuer_pattern+
            r" \(prises en compte dans la détention visée au 1er alinéa\) au titre de contrats « equity swap » à dénouement en espèces",
            fragment, re.I))
        cash_swap_total = bool(len(cash_swap)==1 and qty(cash_swap[0][1])==shares)
        if linked_denoms:
            for extra in re.finditer(r"Le déclarant,? a précisé détenir, au ("+DATE+r"),\s*",fragment,re.I):
                x=amount.match(fragment,extra.end())
                if x:
                    mark=re.match(r"\s+de cette société\s*(\d{1,2})\.",fragment[x.end():],re.I)
                    ep=french_date(extra[1])
                    if mark and int(mark[1]) in linked_denoms:
                        ec,ev,dated=linked_denoms[int(mark[1])]
                        eq=qty(x[1]); er=eq if x[2].lower()=="autant de" else qty(x[3])
                        epc=Decimal(x[4].replace(",","."))
                        epv=Decimal((x[5] or x[6] or x[4]).replace(",","."))
                        if (not dated and ep<=received and ep>=asof and (x[5] or x[6] or (eq==er and ec==ev))
                                and abs(Decimal(eq)*100/ec-epc)<=Decimal("0.01") and abs(Decimal(er)*100/ev-epv)<=Decimal("0.01")):
                            reject("additional_dated_non_crossing_holding_outside_threshold_adapter",declaration_ordinal=i,
                                reported_additional_position_dates=[ep],reported_additional_threshold_share_equivalent_count=str(eq),
                                reported_additional_threshold_voting_rights_total=str(er),reported_additional_capital_interest_pct=str(epc),
                                reported_additional_voting_rights_pct=str(epv),reported_additional_capital_denominator=str(ec),
                                reported_additional_voting_rights_denominator=str(ev),reported_denominator_footnote=int(mark[1]))
                            continue
                    reject("additional_dated_non_crossing_holding_outside_threshold_adapter",declaration_ordinal=i,
                        reported_additional_position_dates=[ep])
        if r52_invesco and r52_components:
            managed_fund_scope=True
        if german_verified and german_addressed_marker and managed_fund_scope and m[1] is not None:
            prior_german_fund=(i,name,german_marker)
        if german_repeat and (not managed_fund_scope or received<=prior_german_received or asof<=prior_german_asof):
            reject("repeated_german_fund_declaration_not_distinct_date_and_scope",declaration_ordinal=i)
            continue
        if german_verified and german_addressed_marker:
            prior_german_received,prior_german_asof=received,asof
        if m[1] is not None:
            prior_validated_separate=(name,received,asof)
            previous_explicit=(name,received,m[0].lower().startswith("par courriers reçus"),bool(holder or bare or bare_indirect or bare_individual))
            if linked_denoms and sas_form and holder:
                sas_marker=re.match(r"^, la société par actions simplifiée "+re.escape(name)+r"\s*(\d{1,2})\s*\(",fragment,re.I)
                if sas_marker and len(re.findall(r"(?m)^\s*"+re.escape(sas_marker[1])+r"\s+[^\n]+$",text))==1:
                    prior_sas_addressed=(name,sas_marker[1])
                    prior_supplement=(supplement_received,supplement_raw)
        trowe_scope=bool(reviewed_trowe and name=="T. Rowe Price Associates, Inc."
            and re.search(r"^, la société T\. Rowe Price Associates, Inc\.1 \(1307 Point Street, Baltimore, MD 21231, Etats-Unis\) agissant pour le compte de fonds et de clients dans le cadre de mandats de gestion, a déclaré",declaration_body)
            and len(re.findall(r"(?m)^\s*1 Contrôlée par la société T\. Rowe Price Group, Inc qui ne détient pas de participation ou n['’]intervient pas pour son compte\.\s*$",text))==1)
        if vega_verified:
            fund_scope=vega[3].strip()
        if castor_verified:
            fund_scope="FCPE Castor VINCI"
        if ra_verified:
            fund_scope="RA Capital Healthcare Fund L.P."
        notice=stable_id("reported-notification",SOURCE,notice_id,i)
        holder_id=stable_id("reported-holder",source_id,notice,name)
        entities[holder_id]={"entity_id":holder_id,"reported_name":name,
            **({"reported_legal_form": legal_form} if legal_form else {}),
            **({"reported_legal_qualifier": legal_basis} if legal_basis else {}),
            "entity_type":"reported_fund_declarant_unresolved" if parvus or castor_verified or ra_verified else "reported_legal_entity_declarant","canonical_entity_id":None,
            "resolution_status":"unresolved_not_beneficial_owner","source_document_id":source_id}
        rows.append({"position_id":stable_id("position-observation",source_id,notice),
            "notification_group_id":notice,"source_document_id":source_id,
            "source_record_id":notice_id+":"+str(i),"source_declaration_ordinal":i,
            **({"reported_notice_printed_declaration_ordinal":printed_ordinal,
                "reported_same_letter_declarant_basis":"literal numbered crossing; exact preceding addressed declarant; narrative intention not a holding"} if printed_ordinal is not None and not same_sas else {}),
            **({"reported_notice_printed_declaration_ordinal":printed_ordinal,
                "reported_same_letter_declarant_basis":"literal numbered regularisation crossing; exact earlier addressed SAS name and holder footnote; common correspondence"} if same_sas else {}),
            **({"reported_distinct_second_received_letter_basis":"literal numbered second received letter with same addressed legal declarant and later crossing; not a public filing/amendment or trade date"} if second_letter else {}),
            **({"reported_previous_addressed_quantity_held_basis":"preceding expressly addressed same legal declarant and receipt used for identity only; prior printed quantity fails denominator check and remains held"} if prior_addressed_quantity_held else {}),
            **({"reported_position_specific_denominator_footnote":denom_marker,
                "reported_position_specific_denominator_basis":"explicit numbered date-specific capital/vote denominator footnote; not selected by arithmetic fit"} if denom_marker is not None else {}),
            **({"reported_repeated_client_fund_declarant_basis":"separate explicit receipt and exact previous addressed declarant with same client/fund mandate; no inferred beneficial identity"} if client_fund_repeat else {}),
            "holder_observation_id":holder_id,"reported_holder_name":name,
            **({"reported_holder_legal_form": legal_form} if legal_form else {}),
            **({"reported_holder_legal_qualifier": legal_basis} if legal_basis else {}),
            "security_id":sec_id,"reported_isin":pdf_isin,"reported_issuer_name":issuer,
            **({"reported_threshold_amount_issuer_name": amount_issuer} if amount_issuer else {}),
            "reported_share_class":None,"ultimate_parent_id":None,"parent_rollup_status":"unknown_not_inferred",
            **({"reported_self_declaring_fund_scope_basis":"literal individually crossed named master fund and matching table; other asset manager explicitly no threshold crossed; no linked manager/parent or allocated sibling positions"} if parvus else {}),
            **({"reported_declarant_client_fund_mandate_basis":"explicit independent declarant acting on behalf of funds and clients under investment mandates, source footnote states controlling company does not hold a position or does not act for its own account (disjunctive); no attributed allocations, beneficial identity or canonical parent inferred"} if trowe_scope else {}),
            **({"reported_reviewed_swiss_business_scope_basis":"literal Swiss company and named business scope; four nonadditive source rows corroborate aggregate; no canonical entity or affiliate positions",
                "reported_reviewed_swiss_scope_components_nonadditive":ubs_components} if ubs_components else {}),
            **({"reported_declarant_managed_fund_scope_basis":"explicit FMR LLC holding company for independent group, acting for funds in numbered note; not beneficial holdings; no allocations inferred",
                "reported_position_specific_denominator_footnote":2,"reported_position_specific_denominator_basis":"source numbered footnote explicitly shared at this date and at present; initial threshold and supplemental scope not additive"} if reviewed_fmr_shared else {}),
            **({"reported_individual_threshold_scope_basis":"literal individual crossing and holding corroborated by the same company's source table row; separate non-crossing aggregate not staged"} if individual_addressed else {}),
            **({"reported_fund_declaration_manager_name":"RA Capital Management, L.P.","reported_fund_declaration_manager_basis":"source explicitly identifies fund threshold and manager acting on its behalf only; no manager or additive firm position"} if ra_verified else {}),
            **({"reported_position_specific_denominator_footnote":i,"reported_position_specific_denominator_basis":"printed attached numbered denominator, identical across notice sections when repeated; no arithmetic-selected denominator"} if reviewed_pernod else {}),
            **({"reported_fund_type_as_printed":"FCPE","reported_fund_declaration_manager_name":"Amundi Asset Management","reported_fund_declaration_manager_basis":"source expressly names manager acting for FCPE Castor VINCI only; manager is not holder observation or additive firm position"} if castor_verified else {}),
            **({"reported_cooperative_controlled_scope_label":"SAS CACF Investissements Fonciers","reported_cooperative_controlled_scope_basis":"single controlled-company table equals cooperative total; no separate holding, no inferred parent"} if crcam_verified else {}),
            **({"reported_notice_fund_scope_name":fund_scope,"reported_notice_fund_scope_basis":"explicit declarant acting for named fund; not canonical fund or manager holdings"} if fund_scope else {}),
            **({"reported_fund_type_as_printed":"FCPE","reported_manager_legal_identity_evidence_url":"https://annuaire-entreprises.data.gouv.fr/entreprise/353690514",
                "reported_manager_control_basis":"numbered source note reports BPCE control and expressly independent action; no canonical parent or additive firm holding inferred"} if vega_verified else {}),
            **({"reported_repeated_managed_fund_declarant_basis":"separate explicit dated crossing; repeated same addressed German GmbH, exact numbered footnote and managed funds scope"} if german_repeat else {}),
            **({"reported_holder_label_as_printed":"de droit allemand "+name+german_marker} if german_verified else {}),
            **({"reported_notice_header_number":notice_id,"reported_notice_footer_numbers":sorted(footer_numbers),
                "reported_notice_number_conflict_basis":"printed footer differs; official catalogue header metadata corroborates notice identity, both source literals retained and lineage remains held"} if footer_notice_conflict else {}),
            **({"reported_notice_client_scope_basis":"explicit client investment management mandate; not named beneficial holdings"} if client_mandate_scope else {}),
            **({"reported_notice_managed_fund_scope_basis":"explicit combined managed funds threshold disclosure; not manager beneficial ownership or separately allocated fund positions"} if managed_fund_scope else {}),
            **({"reported_notice_unnamed_fund_mandate_scope_basis":"explicit threshold holding on behalf of unnamed funds; management, beneficial ownership and fund allocations not established"} if unnamed_fund_mandate_scope else {}),
            **({"reported_independent_manager_scope_basis":"source note states control by Sun Life Financial and Massachusetts Financial Services Company acting independently; not a parent rollup"} if r53_mfs else {}),
            **({"reported_notice_client_fund_scope_basis":"explicit combined managed client and fund threshold disclosure; not manager beneficial ownership or fund-level allocations"} if client_fund_scope else {}),
            **({"reported_fund_adviser_scope_basis":"explicit numbered footnote: declarant is investment adviser for funds and aggregates other managed positions; not beneficial owner or additive fund positions"} if fund_adviser_scope else {}),
            **({"reported_excluded_client_amount_footnote":exclusion_footnote[0],
                "reported_excluded_client_share_equivalent_count":exclusion_footnote[1],
                "reported_excluded_client_amount_basis":"literal attached source footnote reports separate client amount excluded from threshold aggregate; clients retained voting rights; not staged or added"} if exclusion_footnote else {}),
            **({"reported_sg_effective_and_assimilated_components_nonadditive":sg_components} if sg_components else {}),
            **({"reported_r52_control_scope_components_nonadditive":r52_components,
                "reported_r52_scope_basis":"exact table corroborates only first-paragraph aggregate; subsidiary or manager rows not separately staged"} if r52_components else {}),
            **({"reported_mixed_direct_indirect_scope_basis":"source says threshold crossing indirectly via controlled entities, aggregate held directly and indirectly; same table corroborates; no beneficial or additive holdings"} if r52_mixed_ubs and r52_components else {}),
            **({"reported_cppib_mixed_loan_cfd_scope_basis":"source footnote includes loan-linked and exclusively cash-settled derivatives; no private holder data retained; nonadditive threshold only",
                "reported_cppib_loan_components_nonadditive":{"reported_threshold_share_equivalent_count":"514","reported_threshold_voting_rights_total":"1028"},
                "reported_cppib_cash_cfd_components_nonadditive":{"reported_threshold_share_equivalent_count":"3051","reported_threshold_voting_rights_total":"3051"},
                "reported_combined_rounded_pct_basis":"literal 0.002% both ratios, checked independently against different denominators at stated precision"} if r52_cppib else {}),
            **({"reported_indirect_control_scope_basis":"explicit crossing and threshold holding through controlled entities; source aggregate, no ultimate parent or separate additive subsidiary positions inferred"} if indirect_scope or cdc_components or crcam_verified else {}),
            **({"reported_control_scope_components_nonadditive":cdc_components,
                "reported_public_institution_identity_evidence_url":"https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000019300481",
                "reported_control_scope_components_basis":"exact source direct/two controlled rows corroborate printed total; separate source footnotes identify control and SICAV manager; not separate holdings, beneficial identity or canonical parent links"} if cdc_components else {}),
            **({"reported_cash_settled_swap_share_equivalent_count":str(shares),
                "reported_cash_settled_swap_scope_basis":"explicit cash-settled equity swap amount included in first-paragraph threshold total and equals that total; nonadditive source qualifier, not shares"} if cash_swap_total else {}),
            **({"reported_call_options_share_equivalent_components_nonadditive":["9399936","9558031"],"reported_optional_physical_settlement_basis":"two calls; source footnote says default cash settlement, holder may opt physical before first expiration; aggregate potential equivalents only"} if reviewed_edenred else {}),
            **({"reported_regularisation_scope_basis":"source explicitly states regularisation and the same aggregate at crossing and notice present; one threshold row only; supplemental receipt not public amendment"} if reviewed_invus else {}),
            "portfolio_as_of_date":None,"reported_threshold_position_date":asof,
            "reported_threshold_position_date_basis":"explicit crossing date and reported holding",
            "declaration_received_date":received,"amf_notice_document_date":notice_date,
            **({"declaration_supplement_received_date":supplement_received,
                "declaration_supplement_received_date_raw":supplement_raw,
                "declaration_supplement_received_date_basis":"explicit supplementary letter receipt; abbreviated date resolved only within stated same-month/year context; not established position-specific amendment or first public filing"} if supplement_received else {}),
            **({"declaration_received_date_basis":"explicit same-letters declaration with matching preceding plural-letter declarant" if same_plural else "explicit same-letter declaration with matching preceding declarant"} if m[1] is None else {}),
            "original_public_filing_date":None,"latest_position_specific_amendment_date":None,
            "trade_date":None,"reported_crossing_direction":crossing[1].lower(),
            "shares":None,"reported_threshold_share_equivalent_count":str(shares),
            "reported_threshold_voting_rights_total":str(voting),"voting_rights":None,
            "reported_capital_interest_pct":str(cp),"reported_voting_rights_pct":str(vp),
            "reported_capital_denominator":str(capital),"voting_rights_denominator":str(votes),
            "market_value":None,"native_currency":None,"native_currency_basis":"not_reported_position_value",
            "coverage_type":"threshold_disclosure_not_full_portfolio",
            "aggregation_eligibility":"withheld_nonadditive_reported_total_includes_potential_instruments",
            "confidence":"reported_unreconciled_threshold_total",
            "component_policy":"source aggregate only; underlying manager, instrument, ADR, client-excluded and concert rows not separately staged"})
    return rows,list(entities.values()),[security] if rows else [],quarantines,meta


def stage(pdf: Path, output: Path, row: dict, retrieved_at: str, index_sha: str):
    url=source_url(row)
    raw=pdf.read_bytes()
    if not raw.startswith(b"%PDF-") or len(raw)>16*1024*1024:
        raise StageError("invalid/budget-exceeding PDF")
    retrieved=iso_timestamp(retrieved_at,field="retrieved_at")
    if not re.fullmatch(r"[a-f0-9]{64}",index_sha):
        raise StageError("missing immutable metadata index digest")
    digest=sha256_bytes(raw)
    source_id=stable_id("source",SOURCE,url,digest)
    txt=subprocess.run(["pdftotext","-layout",str(pdf),"-"],capture_output=True,
        check=True,timeout=30).stdout.decode("utf-8")
    numeric_name_evidence={}
    if NUMERIC_SAS_TEXT.search(" ".join(txt.split())):
        try:
            bbox=subprocess.run(["pdftotext","-bbox-layout",str(pdf),"-"],capture_output=True,check=True,timeout=30).stdout.decode("utf-8")
            numeric_name_evidence=numeric_sas_footnotes(bbox,txt)
        except (subprocess.SubprocessError, UnicodeError, ET.ParseError, ValueError, KeyError):
            # No typography proof: normalize neither the truncated nor fused name.
            pass
    rows,entities,securities,quarantines,meta=parser(txt,row,source_id,numeric_name_evidence,digest)
    doc={"source_document_id":source_id,"source":SOURCE,"jurisdiction":"FR",
        "source_url":url,"source_sha256":digest,"source_record_id":row["uin_idt_uin"],
        "source_index_sha256":index_sha,"source_dataset_url":DATASET,
        "license_status":"DILA INFO-FINANCIERE dataset Open Licence; release review for third-party/privacy and correction duties",
        "license_url":TERMS,"attribution":"Direction de l’information légale et administrative (DILA), AMF notice via INFO-FINANCIERE",
        "retrieved_at":retrieved,"portfolio_as_of_date":None,"original_public_filing_date":None,
        "latest_position_specific_amendment_date":None,"frequency":"event-driven notice feed, publication lag",
        "coverage_type":"threshold_disclosure_not_full_portfolio",
        "limitations":["AMF notice document date and technical transmission dates are not proved first public filing dates.",
            "Aggregate amounts can include deemed holdings, ADR equivalents and derivatives; no plain share quantity or parent inferred.",
            "Do not publish personal holder data; honour DILA dataset correction requests and avoid AMF website commercial-use restriction."],**meta}
    return finalized_bundle(output,SOURCE,raw,".pdf",doc,rows,entities,securities,quarantines,retrieved)




