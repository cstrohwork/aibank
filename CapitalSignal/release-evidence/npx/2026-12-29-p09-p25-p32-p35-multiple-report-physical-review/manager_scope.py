"""Accession-local Form N-PX manager-reference evidence, never investor attribution.

No production parsing or admission decisions. XML source literals and paths are
retained—including repeated, empty, unsupported or contradictory references.
A unique valid sequence maps only to a declaration *inside that accession*.
"""
from collections import Counter
import re
import xml.etree.ElementTree as ET

COVER_NS = "http://www.sec.gov/edgar/npx"
BALLOT_NS = "http://www.sec.gov/edgar/document/npxproxy/informationtable"

def local(node):
    return node.tag.rsplit("}", 1)[-1]

def tag(ns, name):
    return f"{{{ns}}}{name}"

def raw_text(node):
    return node.text if node.text is not None else ""

def path_nodes(node, path=()):
    p=path+(node.tag,)
    yield p,node
    for child in node:
        yield from path_nodes(child,p)

def sequence(text):
    # No silent leading-zero normalization, signed, decimal or oversized serial.
    stripped=text.strip()
    return stripped if re.fullmatch(r"[1-9][0-9]{0,8}", stripped) else None

def xml(node):
    return ET.tostring(node, encoding="unicode")

def review_cover(cover):
    p=lambda *names:tuple(tag(COVER_NS,n) for n in names)
    summary=p("edgarSubmission","formData","summaryPage")
    count_path=summary+p("otherIncludedManagersCount")
    group_path=summary+p("otherManagers2")
    definition_path=group_path+p("investmentManagers")
    counts=[]; definitions=[]; problems=[]; groups=0
    for path,n in path_nodes(cover):
        name=local(n)
        if name=="otherIncludedManagersCount":
            counts.append(raw_text(n))
            if path!=count_path or len(n):
                problems.append("unexpected_count_path_or_content")
        elif name=="otherManagers2":
            groups+=1
            if path!=group_path or any(c.tag!=tag(COVER_NS,"investmentManagers") for c in n):
                problems.append("unexpected_declaration_container")
        elif name=="investmentManagers" and "otherManagers2" in [x.rsplit("}",1)[-1] for x in path]:
            serials=[c for c in n if c.tag==tag(COVER_NS,"serialNo")]
            names=[c for c in n if c.tag==tag(COVER_NS,"name")]
            serial=sequence(raw_text(serials[0])) if len(serials)==1 and not len(serials[0]) else None
            valid_name=len(names)==1 and not len(names[0]) and bool(raw_text(names[0]).strip())
            if path!=definition_path or serial is None or not valid_name:
                problems.append("invalid_declaration")
            definitions.append({"path":list(path),"ordinal":len(definitions)+1,
                                "serial":serial,"serial_literals":[raw_text(c) for c in serials],
                                "name_literals":[raw_text(c) for c in names],"xml":xml(n)})
    count = int(counts[0].strip()) if len(counts)==1 and re.fullmatch(r"0|[1-9][0-9]{0,8}",counts[0].strip()) else None
    if len(counts)>1 or (counts and count is None):
        problems.append("invalid_or_multiple_counts")
    if count is None and definitions:
        problems.append("missing_count_with_definitions")
    if count is not None and count!=len(definitions):
        problems.append("count_mismatch")
    if groups>1:
        problems.append("multiple_declaration_containers")
    serial_counts=Counter(d["serial"] for d in definitions if d["serial"] is not None)
    if any(v>1 for v in serial_counts.values()):
        problems.append("duplicate_sequence")
    return {"count_literals":counts,"count":count,"definitions":definitions,
            "problems":sorted(set(problems))}

def review_ballot(ballot, cover):
    p=lambda *names:tuple(tag(BALLOT_NS,n) for n in names)
    direct=p("proxyTable","voteManager")
    nested=direct+p("otherManagers","otherManager")
    references=[]; problems=[]; container_count=0
    def add(path,node,representation,valid):
        references.append({"path":list(path),"ordinal":len(references)+1,
            "literal":raw_text(node),"sequence":sequence(raw_text(node)),
            "representation":representation,"valid_path":valid,
            "source_xml":xml(node)})
    for path,node in path_nodes(ballot):
        if local(node)=="voteManager":
            container_count+=1
            if path!=direct:problems.append("unexpected_vote_manager_path")
            has_text=bool(raw_text(node).strip())
            if has_text or not len(node):
                add(path,node,"flat",path==direct and not len(node))
            if len(node):
                if has_text:problems.append("mixed_flat_nested_content")
                if any(c.tag!=tag(BALLOT_NS,"otherManagers") for c in node) or len(node)!=1:
                    problems.append("unexpected_vote_manager_children")
                for group in node:
                    if group.tag==tag(BALLOT_NS,"otherManagers") and (not len(group) or any(c.tag!=tag(BALLOT_NS,"otherManager") for c in group) or raw_text(group).strip()):
                        problems.append("invalid_other_managers_container")
        elif local(node)=="otherManager":
            add(path,node,"nested",path==nested and not len(node))
            if path!=nested or len(node):problems.append("unexpected_other_manager_path")
    if container_count>1:
        problems.append("multiple_vote_manager_containers")
    if any(not r["valid_path"] or r["sequence"] is None for r in references):
        problems.append("invalid_reference")
    counts=Counter(r["sequence"] for r in references if r["sequence"] is not None)
    if any(x>1 for x in counts.values()):
        problems.append("duplicate_reference")
    for ref in references:
        seq=ref["sequence"]
        matches=[d for d in cover["definitions"] if seq is not None and d["serial"]==seq]
        ref["matching_definition_ordinals"]=[d["ordinal"] for d in matches]
        if not ref["valid_path"] or seq is None: status="invalid_reference"
        elif len(matches)>1: status="ambiguous_sequence"
        elif not matches: status="missing_accession_declaration"
        elif cover["problems"]: status="cover_conflict"
        elif problems: status="ballot_conflict"
        else: status="unique_accession_declaration_only"
        ref["status"]=status
    return {"references":references,"problems":sorted(set(problems)),
            "container_count":container_count,"canonical_admissions":0,
            "annual_admissions":0}

def read_documents(raw):
    if len(raw)>25_000_000:raise ValueError("bounded source ceiling")
    docs=re.findall(rb"<XML>\s*(.*?)</XML>",raw,re.I|re.S)
    if any(re.search(rb"<!DOCTYPE|<!ENTITY",doc,re.I) for doc in docs):
        raise ValueError("unsafe XML declaration")
    roots=[ET.fromstring(doc) for doc in docs]
    covers=[r for r in roots if r.tag==tag(COVER_NS,"edgarSubmission")]
    tables=[r for r in roots if r.tag==tag(BALLOT_NS,"proxyVoteTable")]
    if len(covers)!=1 or len(tables)>1 or len(roots)!=len(covers)+len(tables):
        raise ValueError("unexpected document scope")
    if tables and any(c.tag!=tag(BALLOT_NS,"proxyTable") for c in tables[0]):
        raise ValueError("unexpected ballot table child")
    return covers[0], list(tables[0]) if tables else []
