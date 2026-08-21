from pathlib import Path
import json

from openeda.dashboard import write_qor_dashboard
from openeda.reports import append_qor_history
from openeda.platforms import discover_asap7, discover_ihp_sg13g2


def test_qor_dashboard_renders_history(tmp_path):
    history=tmp_path/'qor.jsonl'
    append_qor_history(history, {'project':'p','qor':{'timing':{'wns_setup':0.1},'physical':{'area':100.0}}}, label='base')
    append_qor_history(history, {'project':'p','qor':{'timing':{'wns_setup':0.2},'physical':{'area':95.0}}}, label='new')
    out=write_qor_dashboard(history,tmp_path/'dash.html')
    text=out.read_text()
    assert 'OpenEDA QoR Dashboard' in text
    assert 'timing.wns_setup' in text
    assert '<svg' in text


def test_asap7_discovery_from_orfs_layout(tmp_path):
    p=tmp_path/'flow/platforms/asap7'
    (p/'lef').mkdir(parents=True); (p/'lib/NLDM').mkdir(parents=True); (p/'KLayout').mkdir(); (p/'drc').mkdir(); (p/'openRoad/pdn').mkdir(parents=True)
    (p/'lef/asap7_tech_1x_201209.lef').write_text('VERSION 5.8 ;')
    (p/'lef/asap7sc7p5t_28_R_1x_220121a.lef').write_text('VERSION 5.8 ;')
    (p/'lib/NLDM/ASAP7_tt.lib').write_text('library(x){}')
    (p/'KLayout/asap7.lyt').write_text('<technology/>')
    (p/'drc/asap7.lydrc').write_text('# drc')
    (p/'openRoad/pdn/grid_strategy-M1-M2-M5-M6.tcl').write_text('# pdn')
    r=discover_asap7(tmp_path)
    assert r.success
    assert r.manifest.site == 'asap7sc7p5t'
    assert r.manifest.layers['min_routing'] == 'M2'
    assert r.manifest.metadata['manufacturable'] is False


def test_ihp_discovery_from_orfs_layout(tmp_path):
    p=tmp_path/'flow/platforms/ihp-sg13g2'
    (p/'lef').mkdir(parents=True); (p/'lib').mkdir(); (p/'drc').mkdir()
    (p/'lef/sg13g2_tech.lef').write_text('VERSION 5.8 ;')
    (p/'lef/sg13g2_stdcell.lef').write_text('VERSION 5.8 ;')
    for name in ['sg13g2_stdcell_slow_1p08V_125C.lib','sg13g2_stdcell_typ_1p20V_25C.lib','sg13g2_stdcell_fast_1p32V_m40C.lib']:
        (p/'lib'/name).write_text('library(x){}')
    (p/'pdn.tcl').write_text('# pdn'); (p/'rcx_patterns.rules').write_text('# rcx'); (p/'fill.json').write_text('{}')
    (p/'sg13g2.lyt').write_text('<technology/>'); (p/'drc/sg13g2_minimal.lydrc').write_text('# drc')
    r=discover_ihp_sg13g2(tmp_path)
    assert r.success
    assert r.manifest.site == 'CoreSite'
    assert r.manifest.voltage == 1.2
    assert r.manifest.layers['horizontal_pin'] == 'Metal3'
    assert r.manifest.layers['vertical_pin'] == 'Metal2'
    assert r.manifest.layers['min_routing'] == 'Metal2'
    assert r.manifest.layers['max_routing'] == 'Metal5'

from openeda.platforms import write_orfs_workspace
from openeda.flow import run_flow


def _fake_asap7_tree(tmp_path):
    p=tmp_path/'flow/platforms/asap7'
    (p/'lef').mkdir(parents=True); (p/'lib/NLDM').mkdir(parents=True); (p/'KLayout').mkdir(); (p/'drc').mkdir(); (p/'openRoad/pdn').mkdir(parents=True); (p/'gds').mkdir()
    (p/'lef/asap7_tech_1x_201209.lef').write_text('VERSION 5.8 ;')
    (p/'lef/asap7sc7p5t_28_R_1x_220121a.lef').write_text('VERSION 5.8 ;')
    (p/'lib/NLDM/ASAP7_tt.lib').write_text('library(x){}')
    (p/'KLayout/asap7.lyt').write_text('<technology/>')
    (p/'drc/asap7.lydrc').write_text('# drc')
    (p/'openRoad/pdn/grid_strategy-M1-M2-M5-M6.tcl').write_text('# pdn')
    (p/'gds/asap7sc7p5t_28_R_220121a.gds').write_bytes(b'GDS')
    return p


def test_asap7_workspace_dry_run(tmp_path):
    _fake_asap7_tree(tmp_path)
    src=tmp_path/'top.v'; src.write_text('module top(input clk, output y); assign y=clk; endmodule')
    r=discover_asap7(tmp_path)
    ws=write_orfs_workspace(tmp_path/'ws',r,source=src,top='top',clock_port='clk',clock_period_ns=10,dry_run=True)
    flow=run_flow(ws['project'])
    assert flow['success']
    assert flow['stages']['pdk_validation']['ready']
    assert flow['stages']['synthesis']['dry_run']
    assert flow['stages']['physical_design']['dry_run']

def _fake_ihp_tree(tmp_path):
    p=tmp_path/'flow/platforms/ihp-sg13g2'
    (p/'lef').mkdir(parents=True); (p/'lib').mkdir(); (p/'drc').mkdir(); (p/'gds').mkdir()
    (p/'lef/sg13g2_tech.lef').write_text('VERSION 5.8 ;')
    (p/'lef/sg13g2_stdcell.lef').write_text('VERSION 5.8 ;')
    for name in ['sg13g2_stdcell_slow_1p08V_125C.lib','sg13g2_stdcell_typ_1p20V_25C.lib','sg13g2_stdcell_fast_1p32V_m40C.lib']:
        (p/'lib'/name).write_text('library(x){}')
    (p/'pdn.tcl').write_text('# pdn'); (p/'rcx_patterns.rules').write_text('# rcx'); (p/'fill.json').write_text('{}')
    (p/'sg13g2.lyt').write_text('<technology/>'); (p/'drc/sg13g2_minimal.lydrc').write_text('# drc')
    (p/'gds/sg13g2_stdcell.gds').write_bytes(b'GDS')
    return p


def test_ihp_workspace_dry_run(tmp_path):
    _fake_ihp_tree(tmp_path)
    src=tmp_path/'top.v'; src.write_text('module top(input clk, output y); assign y=clk; endmodule')
    r=discover_ihp_sg13g2(tmp_path)
    ws=write_orfs_workspace(tmp_path/'ws_ihp',r,source=src,top='top',clock_port='clk',clock_period_ns=10,dry_run=True)
    flow=run_flow(ws['project'])
    assert flow['success']
    assert flow['stages']['pdk_validation']['ready']
    assert flow['stages']['synthesis']['dry_run']
    assert flow['stages']['physical_design']['dry_run']
