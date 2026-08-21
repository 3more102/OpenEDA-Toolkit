from pathlib import Path
import json
from openeda.flow import run_flow

ROOT=Path(__file__).resolve().parents[1]

def test_v16_dft_flow_integration(tmp_path):
    # Copy the example bundle so relative build products stay isolated.
    for name in ['v16_project.json','seq_netlist.json','scan_cell.json','memories.json']:
        (tmp_path/name).write_text((ROOT/'examples'/name).read_text())
    r=run_flow(tmp_path/'v16_project.json')
    assert r['success']
    assert r['stages']['dft_scan']['replaced_cells'] == 2
    assert r['stages']['scan_compression']['scan_chains'] == 2
    assert Path(r['stages']['scan_compression']['verilog_output']).exists()
    assert r['stages']['atpg']['fault_model'] == 'single_stuck_at'
    assert r['stages']['fault_diagnosis']['fault_count'] >= 0
    assert r['stages']['jtag']['boundary_length'] >= 1
    assert Path(r['stages']['jtag']['verilog_output']).exists()
    assert r['stages']['mbist']['total_cycles'] == 3200
    assert all(Path(x).exists() for x in r['stages']['mbist']['verilog_outputs'])
    assert Path(r['qor_dashboard']).exists()
    assert Path(r['report_path']).exists()
