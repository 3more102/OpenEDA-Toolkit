import json

from openeda.scenarios import expand_scenarios, run_internal_scenarios


def _lib(setup):
    return {'cells':{'DFF':{
      'arcs':[{'from':'CLK','to':'Q','delay':0.05,'kind':'clock_to_q'}],
      'checks':[{'data_pin':'D','clock_pin':'CLK','kind':'setup','value':setup},{'data_pin':'D','clock_pin':'CLK','kind':'hold','value':0.02}],
    }}}


def test_scenario_expansion_is_deterministic(tmp_path):
    cfg={'modes':{'scan':{'sdc':'scan.sdc'},'functional':{'sdc':'func.sdc'}},'corners':{'ss':{'library':'ss.json'},'ff':{'library':'ff.json'}}}
    rows=expand_scenarios(cfg,base=tmp_path)
    assert [x.id for x in rows]==['functional__ff','functional__ss','scan__ff','scan__ss']


def test_run_internal_scenarios_finds_worst_setup(tmp_path):
    nl={
      'name':'chip','ports':{'clk':{'direction':'input','net':'clk'},'a':{'direction':'input','net':'a'},'y':{'direction':'output','net':'q'}},
      'cell_types':{'DFF':{'inputs':['CLK','D'],'outputs':['Q']}},
      'cells':[{'name':'ff','type':'DFF','connections':{'CLK':'clk','D':'a','Q':'q'}}],
    }
    (tmp_path/'nl.json').write_text(json.dumps(nl)); (tmp_path/'fast.json').write_text(json.dumps(_lib(0.1))); (tmp_path/'slow.json').write_text(json.dumps(_lib(0.5)))
    (tmp_path/'func.sdc').write_text('create_clock -name clk -period 2 [get_ports clk]\nset_input_delay 0.2 -clock clk [get_ports a]\nset_output_delay 0.2 -clock clk [get_ports y]\n')
    cfg={'netlist':'nl.json','modes':{'functional':{'sdc':'func.sdc'}},'corners':{'fast':{'library':'fast.json'},'slow':{'library':'slow.json'}}}
    (tmp_path/'scenarios.json').write_text(json.dumps(cfg))
    r=run_internal_scenarios(tmp_path/'scenarios.json')
    assert r['summary']['scenarios']==2
    assert r['summary']['worst_setup_scenario']=='functional__slow'
    assert r['summary']['worst_setup_slack'] < next(x['worst_setup_slack'] for x in r['results'] if x['scenario']['id']=='functional__fast')
