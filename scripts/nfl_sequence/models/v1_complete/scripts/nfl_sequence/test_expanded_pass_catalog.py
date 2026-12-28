"""Catalog/protocol integration; requires checked-out Gridiron engine path."""
import json
import os
import subprocess
import unittest
from pathlib import Path
import gridiron_bridge as bridge

class ExpandedCatalog(unittest.TestCase):
    def test_distinct_catalog_and_stable_legacy_domain(self):
        concepts, policy, domain = bridge.pass_catalog(True)
        self.assertEqual(len(concepts),9)
        self.assertEqual(len(set(concepts)),9)
        self.assertNotIn('flat_first',concepts)
        self.assertNotEqual((policy,domain), bridge.pass_catalog(False)[1:])
        self.assertEqual(bridge.pass_catalog(False)[0],('slant_flat','flat_first','curls','four_verticals'))

    @unittest.skipUnless(os.environ.get('GRIDIRON_TEST_ROOT'),'requires real engine checkout')
    def test_native_server_assignments(self):
        engine=Path(os.environ['GRIDIRON_TEST_ROOT'])
        class Session:
            def request(self,op,**args):
                request=dict(id='catalog',op=op,**args)
                p=subprocess.run(['node',str(engine/'engine/autonomous/slc-server.js')],input=json.dumps(request)+'\n',text=True,capture_output=True,check=True)
                result=json.loads(p.stdout.strip())
                if 'error' in result: raise AssertionError(result)
                return result
        seen=set()
        for concept in bridge.pass_catalog(True)[0]:
            for coverage in ('cover_1','cover_3'):
                for direction in ('left','right'):
                    call={'offense':{'call':{'family':'pass','concept':'assigned','direction':direction}},
                          'defense':{'call':{'coverage':coverage}}}
                    bridge.assign_research_pass(Session(),call,concept)
                    seen.add((concept,coverage,direction))
                    self.assertEqual(len(call['assignments']['offense']),11)
        self.assertEqual(len(seen),36)

if __name__=='__main__': unittest.main()
