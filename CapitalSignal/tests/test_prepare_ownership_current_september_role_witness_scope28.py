import collections,gzip,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import prepare_ownership_current_september_role_witness_scope28 as m

class Scope28Tests(unittest.TestCase):
    def test_scope_is_disjoint_and_pin(self):
        self.assertEqual((len(m.SCOPE),m.REPORTED),(49,1316))
        prior=set().union(*(set(k.SCOPE)|set(getattr(k,"REJECTED_RAW",{})) for k in m.prev.MODS),set(m.prev.SCOPE),set(m.prev.REJECTS))
        self.assertFalse(set(m.SCOPE)&(prior|set(m.prior24.SCOPE)|set(m.prior25.SCOPE)|set(m.prior26.SCOPE)|set(m.prior27.SCOPE)))
        self.assertEqual(len({x[0] for x in m.SCOPE.values()}),49)
        root=Path(__file__).resolve().parents[1]/"in"
        if (root/"namespace_screen.jsonl.gz").exists():
            ledger=m.b.ledger(root/"last-readable-ledger.gz",m.s.LEDGER)
            selected,held=m.screen_scope(root/"namespace_screen.jsonl.gz",ledger)
            self.assertEqual((len(held),sum(x["reported_rows"] for x in held)),(2,729))
            self.assertTrue(all(not x["canonical_eligible"] and len(x["older_ledger_accessions"])>1 for x in held))
            self.assertEqual(set(selected),set(m.SCOPE))
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/"screen.gz";path.write_bytes((root/"namespace_screen.jsonl.gz").read_bytes()+b"x")
                with self.assertRaisesRegex(ValueError,"prior_screen_pin"):m.screen_scope(path,ledger)

    def test_rejected_whole_filing_keeps_denominator(self):
        a=next(iter(m.SCOPE));cik,n,np,sp,_=m.SCOPE[a]
        row=m.rejection(a,{"sha256":"source"},b"comp",np,sp,n,ValueError("bad"),"strict_ordinal")
        self.assertEqual(row["reported_table_rows_excluded"],n)
        self.assertFalse(row["canonical_eligible"])
        self.assertEqual(row["reason"],"bad")

    def test_actual_source_readback(self):
        root=Path(os.environ.get("CS_SCOPE28_DIR",str(Path(__file__).resolve().parents[1]/"out")))
        if not (root/"receipt.json").exists():self.skipTest("actual supplied output unavailable")
        j=json.loads((root/"receipt.json").read_bytes())
        def data(k):
            p=root/(k+".jsonl.gz")
            self.assertEqual(m.b.file_sha(p),j["output_pins"][k]["sha256"])
            return [json.loads(x) for x in gzip.decompress(p.read_bytes()).splitlines()]
        rr=data("source_rows");ev=data("source_role_evidence");reject=data("whole_filing_rejections");h=data("held_ordinals")
        self.assertGreater(len(rr),0,"positive actual replay proves preceding source flag contract")
        self.assertEqual(len(rr),len(ev));self.assertEqual(len(rr),len(h))
        self.assertEqual(len(rr)+sum(x["reported_table_rows_excluded"] for x in reject),m.REPORTED)
        passed={x["accession"] for x in rr};rejected={x["accession"] for x in reject}
        self.assertEqual(passed|rejected,set(m.SCOPE));self.assertFalse(passed&rejected)
        self.assertTrue(all(x["role_gate_status"]=="clear_role_only" and not x["raw_manager_literals"] and not x["canonical_eligible"] for x in ev))
        self.assertTrue(all(x["source_raw_tuple_validated"] is True and not x["canonical_eligible"] and m.HOLD in x["admission_holds"] and
            all(x[k] is None for k in ("first_public_disclosure","latest_position_specific_update","position_event","trade_date","effective_date")) for x in rr))
        self.assertEqual(collections.Counter(x["accession"] for x in rr),{a:m.SCOPE[a][1] for a in passed})
        # Actual reciprocal query directions over each unchanged source ordinal; not a host check.
        key=lambda x:(x["accession"],x["source_row"])
        left=data("issuer_pilot_diagnostic");right=data("reporter_pilot_diagnostic")
        self.assertEqual(sorted(left,key=key),sorted(right,key=key))
        self.assertEqual(len({key(x) for x in left}),len(left))
        self.assertTrue(all(m.HOLD in x["admission_holds"] and not x["canonical_eligible"] for x in left))
        cover=[x for x in reject if x["reason"]=="cover_count_value"]
        for c in cover:
            self.assertTrue(c["cover_count"]!=c["source_table_count"] or c["cover_minus_table_value_usd"]!=0)
        self.assertEqual(j["canonical_admitted"],0)

    def test_diagnostic_never_changes_literal_gate(self):
        def d(a,c,b,t,reason="source_security_class"):
            return m.discrepancy(dict(reason=reason,raw_cusip=a,normalized_cusip=c,raw_class=b,normalized_class=t))
        self.assertEqual(d("88579y101","88579Y101","COM","COM"),"ascii_cusip_case_only")
        self.assertEqual(d("88579Y101","88579Y101","COM   ","COM"),"trailing_ascii_class_padding_only")
        self.assertEqual(d("88579y101","88579Y101","COM   ","COM"),"case_and_padding_only")
        self.assertEqual(d("88579Y101","88579X101","COM","COM"),"other_security_class_literal_disagreement")
        self.assertEqual(d("88579Y101","88579Y101","COM\t","COM"),"other_security_class_literal_disagreement")
        self.assertEqual(d("88579Y101","88579Y101","COM","COM","source_tuple_reject"),"non_security_class_tuple_mismatch")
        root=Path(os.environ.get("CS_SCOPE28_DIR",str(Path(__file__).resolve().parents[1]/"out")))
        if not (root/"receipt.json").exists():self.skipTest("actual supplied output unavailable")
        r=json.loads((root/"receipt.json").read_bytes())
        with gzip.open(root/"whole_filing_rejections.jsonl.gz") as f:
            rejects=list(map(json.loads,f))
        counts=collections.Counter()
        for x in rejects:
            self.assertFalse(x["canonical_eligible"])
            for y in x.get("rejected_ordinals",[]):
                kind=m.discrepancy(y);self.assertEqual(y["diagnostic_literal_difference"],kind);counts[kind]+=1
        self.assertEqual(dict(counts),r["rejected_ordinal_diagnostic_counts"])
        self.assertEqual(sum(counts.values()),r["rejected_ordinals"])
        self.assertEqual((len(rejects),r["excluded_rows"],r["validated_tuples"]),(2,80,1236))
        self.assertEqual(dict(counts),{"ascii_cusip_case_only":10,"trailing_ascii_class_padding_only":1})
        self.assertEqual(r["pilot_by_ticker"],{"AAPL":18,"NVDA":15,"SPGI":1})
        self.assertEqual(r["pilot_class_source_clear"],32)
        held=list(map(json.loads,gzip.open(root/"older_lineage_excluded.jsonl.gz")))
        self.assertEqual(held,r["older_lineage_excluded"])
        self.assertEqual((len(held),sum(x["reported_rows"] for x in held)),(2,729))
        self.assertEqual({x["accession"]:len(x["older_ledger_accessions"]) for x in held},{"0001214659-26-013318":9,"0002013499-26-000005":2})
        self.assertTrue(all(not x["canonical_eligible"] and x["accession"] not in m.SCOPE for x in held))
