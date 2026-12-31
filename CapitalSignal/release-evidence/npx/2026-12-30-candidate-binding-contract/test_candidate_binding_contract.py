"""Negative control-plane tests, synthetic inputs only."""
import copy
import json
import unittest
import private_stage_transition as z
import private_witness_upload as u
import private_witness_activation as a
import test_private_stage_transition as st
import test_private_witness_upload as ut
import test_private_witness_activation as at

KEY="candidate_binding_contract_sha256"

class Contract(unittest.TestCase):
    def test_exact_runtime_value_and_incumbent_unchanged(self):
        self.assertEqual(z.bindings(st.ver(st.A),False,st.PIN),
                         z.bindings(st.ver(st.B),True,st.PIN))
        for bad in ("false","TRUE",True,None):
            v=st.ver(st.B)
            next(x for x in v["bindings"] if x["name"]==z.NPX_OPT_IN)["text"]=bad
            with self.assertRaises(z.g.GateError):z.bindings(v,True,st.PIN)
        v=st.ver(st.B)
        next(x for x in v["bindings"] if x["name"]==z.NPX_OPT_IN)["type"]="secret_text"
        with self.assertRaises(z.g.GateError):z.bindings(v,True,st.PIN)
        v=st.ver(st.A);v["bindings"].append({"name":z.NPX_OPT_IN,"type":"plain_text","text":"true"})
        with self.assertRaises(z.g.GateError):z.bindings(v,False,st.PIN)

    def test_stage_and_restore_reject_legacy_or_wrong_authorization(self):
        for phase,cap in (("stage",st.CAP_PIN),("restore",None)):
            for value in (None,"0"*64):
                p=st.approval(phase)
                if value is None:p.pop(KEY)
                else:p[KEY]=value
                with self.assertRaises(z.g.GateError):z.approval(p,phase,st.TIME,st.MPIN,cap)

    def test_upload_rejects_old_or_wrong_approval_and_either_review(self):
        t=ut.Tests();t.setUp()
        try:
            original_d=copy.deepcopy(t.d);original_e=t.e.copy()
            for which in ("approval","watch","qa"):
                for value in (None,"0"*64):
                    t.d=copy.deepcopy(original_d);t.e=original_e.copy()
                    p=t.d if which=="approval" else json.loads(t.e[which])
                    if value is None:p.pop(KEY)
                    else:p[KEY]=value
                    if which!="approval":t.e[which]=ut.f.encode(p);t.repin()
                    fake=ut.Fake()
                    with self.assertRaises(z.g.GateError):t.run_fake(fake)
                    self.assertEqual(fake.posts,[])
        finally:t.tearDown()

    def test_flag_only_untagged_conflicting_candidate_blocks(self):
        class FlagOnly(ut.Fake):
            def list_page(self,token,page):
                d=super().list_page(token,page);v=ut.version(ut.B)
                v["annotations"]={};v["bindings"]=[{"name":z.NPX_OPT_IN,"type":"plain_text","text":"false"}]
                d["result"].append(v);d["result_info"].update(count=2,total_count=2)
                return d
        t=ut.Tests();t.setUp()
        try:
            fake=FlagOnly()
            with self.assertRaises(z.g.GateError):t.run_fake(fake)
            self.assertEqual(fake.posts,[])
        finally:t.tearDown()

    def test_activation_requires_current_contract_in_all_three_reviews(self):
        t=at.Tests();t.setUp()
        try:
            original_d=copy.deepcopy(t.d);original_e=t.e.copy()
            for which in ("approval","watch","qa"):
                for value in (None,"0"*64):
                    t.d=copy.deepcopy(original_d);t.e=original_e.copy()
                    p=t.d if which=="approval" else json.loads(t.e[which])
                    if value is None:p.pop(KEY)
                    else:p[KEY]=value
                    if which!="approval":t.e[which]=ut.f.encode(p);t.repin()
                    fake=at.Fake(t.q)
                    with self.assertRaises(z.g.GateError):t.attempt(fake)
                    self.assertEqual(fake.posts,[])
        finally:t.tearDown()

if __name__=="__main__":unittest.main()
