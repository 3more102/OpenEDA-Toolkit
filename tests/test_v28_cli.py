from pathlib import Path
import json
import os
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]

def _run(*args):
    env=dict(os.environ); env['PYTHONPATH']=str(ROOT/'src')
    return subprocess.run([sys.executable,'-m','openeda',*map(str,args)],cwd=ROOT,env=env,text=True,capture_output=True)


def test_case_propagate_cli(tmp_path: Path):
    nl=tmp_path/'n.json'; lib=tmp_path/'l.json'; out=tmp_path/'r.json'
    nl.write_text(json.dumps({
      'name':'n','ports':{'M':{'direction':'input','net':'m'},'Y':{'direction':'output','net':'y'}},
      'cell_types':{'INV':{'inputs':['A'],'outputs':['Y']}},
      'cells':[{'name':'u','type':'INV','connections':{'A':'m','Y':'y'}}]
    }))
    lib.write_text(json.dumps({'cells':{'INV':{'pin_functions':{'Y':'!A'},'arcs':[{'from':'A','to':'Y','delay':0.1}]}}}))
    p=_run('case-propagate','--netlist',nl,'--lib',lib,'--case','M=0','-o',out)
    assert p.returncode==0, p.stderr
    data=json.loads(out.read_text())
    assert data['resolved_net_values']['y']==1
    assert data['propagation']['derived_pins']['pin:u/Y']==1


def test_formal_intent_pack_cli(tmp_path: Path):
    cdc=tmp_path/'cdc.json'; rdc=tmp_path/'rdc.json'; clocks=tmp_path/'clocks.json'; out=tmp_path/'formal'
    cdc.write_text(json.dumps({'protocols':[{
      'id':'gray','kind':'gray_bus','source_domain':'src','destination_domain':'dst','members':['gray[0]','gray[1]']
    }]}))
    rdc.write_text(json.dumps({'resets':[{
      'id':'rst','reset':'rst_n','clock':'clk','synchronized_reset':'rst_sync_n','min_sync_cycles':2
    }]}))
    clocks.write_text(json.dumps({'src':'src_clk'}))
    p=_run('formal-intent-pack','--cdc-intent',cdc,'--rdc-intent',rdc,'--domain-clocks',clocks,'--bind-top','dut','-o',out,'--fail-on-unresolved')
    assert p.returncode==0, p.stderr
    data=json.loads((out/'formal-intent-manifest.json').read_text())
    assert data['proof_executed'] is False
    assert data['summary']['properties']==4
    assert data['summary']['unresolved']==0
    assert (out/'openeda_intent_properties.sv').exists()
    assert 'bind dut' in (out/'openeda_intent_bindings.sv').read_text()
