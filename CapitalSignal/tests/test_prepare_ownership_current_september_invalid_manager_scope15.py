import unittest
import prepare_ownership_current_september_invalid_manager_scope15 as m

class InvalidManagerSourceTest(unittest.TestCase):
    def test_zero_is_only_negative_witness(self):
        self.assertEqual(m.source_role_status(["0"],{},"invalid_zero_literal"),m.INVALID_REASON)
        with self.assertRaisesRegex(ValueError,"manager_reference_literal"):
            m.prev.tokens(["0"],{})
    def test_zero_scope_never_collapses_absence_or_new_tokens(self):
        for bad in ([],["1"],["00"],["0","0"],[" 0"],["0,1"]):
            with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,"invalid_zero_source_literal_changed"):
                m.source_role_status(bad,{},"invalid_zero_literal")
    def test_clean_comparator_is_separate(self):
        self.assertEqual(m.source_role_status([],{},"no_reference"),"no_manager_reference_reported")
        with self.assertRaisesRegex(ValueError,"clean_source_role_changed"):
            m.source_role_status(["0"],{},"no_reference")
    def test_declared_manager_scope_is_not_owned(self):
        with self.assertRaisesRegex(ValueError,"unexpected_included_manager_declaration"):
            m.source_role_status(["0"],{"1":{}},"invalid_zero_literal")
