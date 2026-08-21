from openeda.exception_analysis import analyze_timing_exceptions
from openeda.netlist import Netlist
from openeda.sdc import parse_sdc
from openeda.sta import TimingLibrary


def _nl():
    return Netlist.from_dict({
      'name':'x',
      'ports':{'ca':{'direction':'input','net':'ca'},'cb':{'direction':'input','net':'cb'},'a':{'direction':'input','net':'a'},'y':{'direction':'output','net':'q2'}},
      'cell_types':{'DFF':{'inputs':['CLK','D'],'outputs':['Q']}},
      'cells':[
        {'name':'f1','type':'DFF','connections':{'CLK':'ca','D':'a','Q':'q1'}},
        {'name':'f2','type':'DFF','connections':{'CLK':'cb','D':'q1','Q':'q2'}},
      ]
    })


def _lib():
    return TimingLibrary.from_dict({'cells':{'DFF':{
      'arcs':[{'from':'CLK','to':'Q','delay':0.05,'kind':'clock_to_q'}],
      'checks':[{'data_pin':'D','clock_pin':'CLK','kind':'setup','value':0.1},{'data_pin':'D','clock_pin':'CLK','kind':'hold','value':0.02}],
    }}})


def test_exception_analysis_detects_duplicate_and_dead(tmp_path):
    p=tmp_path/'x.sdc'
    p.write_text('''create_clock -name A -period 10 [get_ports ca]\ncreate_clock -name B -period 12 [get_ports cb]\nset_false_path -from [get_clocks A] -to [get_clocks B]\nset_false_path -from [get_clocks A] -to [get_clocks B]\nset_false_path -from [get_clocks MISSING] -to [get_clocks B]\n''')
    r=analyze_timing_exceptions(_nl(),_lib(),parse_sdc(p),broad_fraction=0.9).to_dict()
    codes=[x['code'] for x in r['findings']]
    assert 'DUPLICATE_EXCEPTION' in codes
    assert 'DEAD_EXCEPTION' in codes
    assert not r['ready']


def test_exception_analysis_broad_selector_warning(tmp_path):
    p=tmp_path/'x.sdc'
    p.write_text('''create_clock -name A -period 10 [get_ports ca]\ncreate_clock -name B -period 12 [get_ports cb]\nset_false_path\n''')
    r=analyze_timing_exceptions(_nl(),_lib(),parse_sdc(p),broad_fraction=0.25).to_dict()
    assert r['exceptions'][0]['broad']
    assert any(x['code']=='BROAD_EXCEPTION' for x in r['findings'])
    assert r['ready']
