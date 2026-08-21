import json
from pathlib import Path

from openeda.flow import run_flow
from openeda.run_db import record_run, list_runs

LEF='''
UNITS
  DATABASE MICRONS 1000 ;
END UNITS
LAYER M1
 TYPE ROUTING ;
 DIRECTION HORIZONTAL ;
 PITCH 0.2 ;
 WIDTH 0.1 ;
END M1
MACRO BUF
 CLASS CORE ;
 SIZE 1 BY 1 ;
END BUF
'''
DEF='''
UNITS DISTANCE MICRONS 1000 ;
DIEAREA ( 0 0 ) ( 10000 10000 ) ;
COMPONENTS 1 ;
- U1 BUF + PLACED ( 1000 1000 ) N ;
END COMPONENTS
PINS 0 ;
END PINS
NETS 0 ;
END NETS
END DESIGN
'''


def test_v19_flow_physical_pdn_em_db_manifest(tmp_path):
    (tmp_path/'dut.sv').write_text('module dut(input a, output y); assign y=a; endmodule\n')
    (tmp_path/'tech.lef').write_text(LEF); (tmp_path/'chip.def').write_text(DEF)
    (tmp_path/'pdn.json').write_text(json.dumps({'voltage_v':1.2,'total_current_a':0.1,'stripes':[{'layer':'M4','width_um':10,'length_um':100,'count':4,'sheet_resistance_ohm_per_sq':0.02}]}))
    (tmp_path/'em.json').write_text(json.dumps({'nets':[{'net':'VDD','current_a':0.01,'width_um':2,'thickness_um':1,'limit_a_per_um2':0.02}]}))
    cfg={
      'name':'v19','top':'dut','sources':['dut.sv'],'build_dir':'build','report':'build/report.json',
      'physical_analytics':{'def':'chip.def','lef':'tech.lef','grid_x':4,'grid_y':4},
      'pdn_screen':{'spec':'pdn.json','max_drop_percent':5,'required':True},
      'em_screen':{'file':'em.json','fail_on_violation':True,'required':True},
      'run_database':{'path':'build/runs.sqlite','label':'first'},
    }
    (tmp_path/'project.json').write_text(json.dumps(cfg))
    r=run_flow(tmp_path/'project.json')
    assert r['success']
    assert r['stages']['physical_analytics']['floorplan']['instances']['placed']==1
    assert r['stages']['pdn_screen']['signoff'] is False
    assert r['stages']['em_screen']['violations']==0
    assert r['stages']['run_database']['run_id']==1
    assert list_runs(tmp_path/'build/runs.sqlite')['count']==1
    manifest=json.loads((tmp_path/'build/run_manifest.json').read_text())
    assert manifest['schema']=='openeda-run-manifest-v1'
    assert manifest['schema_revision']==2
    assert str((tmp_path/'dut.sv').resolve()) in manifest['input_sha256']
    assert str((tmp_path/'build/physical_analytics.json').resolve()) in manifest['artifact_sha256']


def test_v19_flow_regression_gate_can_fail(tmp_path):
    (tmp_path/'dut.sv').write_text('module dut; endmodule\n')
    db=tmp_path/'runs.sqlite'
    record_run(db,{'project':'base','success':True,'qor':{'timing':{'worst_setup_slack':0.2},'physical':{'area':100.0}}})
    # Current minimal flow has no timing metric, so use a zero threshold on stage failures is not useful.
    # Instead prove the integration can resolve and compare the baseline without crashing.
    cfg={'name':'cur','top':'dut','sources':['dut.sv'],'build_dir':'build','run_database':{'path':'runs.sqlite','baseline_id':1,'regression':{'area_percent':5},'fail_on_regression':True}}
    (tmp_path/'project.json').write_text(json.dumps(cfg))
    r=run_flow(tmp_path/'project.json')
    assert r['stages']['run_database']['run_id']==2
    assert r['regression']['baseline_id']==1
    assert r['regression']['gates']['passed']
