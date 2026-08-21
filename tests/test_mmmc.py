import unittest
from pathlib import Path
from openeda.mmmc import TimingView, analyze_mmmc
from openeda.netlist import Netlist
from openeda.sta import TimingLibrary

ROOT=Path(__file__).resolve().parents[1]

class MMMCTests(unittest.TestCase):
    def test_selects_worst_setup_view(self):
        nl=Netlist.from_json(ROOT/'examples/comb_netlist.json')
        fast=TimingLibrary.from_json(ROOT/'examples/timing_lib.json')
        slow=TimingLibrary.from_dict(fast.to_dict())
        for cell in slow.cells.values():
            cell.arcs=[type(a)(a.src,a.dst,a.delay*1.5,a.early_delay*1.5,a.kind,a.delay_tables,a.transition_tables) for a in cell.arcs]
        r=analyze_mmmc(nl,[TimingView('fast',fast,'setup'),TimingView('slow',slow,'setup')],1.0,wire_delay=0.01)
        self.assertEqual(r.worst_setup_view,'slow')
        self.assertTrue(r.met_timing)
        self.assertLess(r.views['slow'].worst_setup_slack,r.views['fast'].worst_setup_slack)

if __name__=='__main__': unittest.main()
