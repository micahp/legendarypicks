import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import gridiron_bridge as b

class ThrowPowerAdmission(unittest.TestCase):
    def test_wire_is_opt_in_and_qb_only(self):
        def wire(family='pass',pid='q',ratings={'THP':85,'THA':75}):
            return b._scrimmage_ratings(ratings,family=family,player_id=pid,quarterback_id='q')
        with patch.dict(os.environ,{},clear=True):
            self.assertNotIn('THP',wire())
        with patch.dict(os.environ,{'GRIDIRON_THROW_POWER':'thp-v1'},clear=True):
            self.assertEqual(wire()['THP'],85)
            self.assertNotIn('THP',wire('run'))
            self.assertNotIn('THP',wire(pid='wr'))
            with self.assertRaisesRegex(ValueError,':THP'):
                wire(ratings={'THA':75})
    def test_pinned_candidate_only_in_explicit_research(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'.git').mkdir()
            with patch.dict(os.environ,{},clear=True),patch.object(b.subprocess,'check_output',return_value=b.THROW_POWER_RESEARCH_COMMIT+'\n'):
                with self.assertRaisesRegex(ValueError,'commit_mismatch'):
                    b._check_engine(root)
            for env in [{'GRIDIRON_THROW_POWER':'thp-v1'},{'GRIDIRON_THROW_POWER':'thp-v1','GRIDIRON_QB_ATTRIBUTES':'qb-attributes-v1'}]:
                with patch.dict(os.environ,env,clear=True),patch.object(b.subprocess,'check_output',side_effect=[b.THROW_POWER_RESEARCH_COMMIT+'\n','']):
                    self.assertEqual(b._check_engine(root),b.THROW_POWER_RESEARCH_COMMIT)
                    with self.assertRaisesRegex(ValueError,'ordinary_placement'):
                        b._check_engine(root,exact_legal_placement=True)

if __name__=='__main__': unittest.main()
