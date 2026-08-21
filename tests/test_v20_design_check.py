from openeda.design_check import analyze_design_consistency
from openeda.def_parser import parse_def
from openeda.lef import parse_lef
from openeda.netlist import Netlist
from openeda.sta import TimingLibrary


def _nl():
    return Netlist.from_dict({"name":"chip","ports":{},"cell_types":{"BUF":{"inputs":["A"],"outputs":["Y"]}},"cells":[{"name":"u1","type":"BUF","connections":{"A":"n0","Y":"n1"}}]})


def test_design_check_detects_missing_liberty_and_lef_models(tmp_path):
    lib=TimingLibrary.from_dict({"cells":{}})
    lef=tmp_path/'x.lef'; lef.write_text('LAYER M1\n TYPE ROUTING ;\nEND M1\n')
    r=analyze_design_consistency(_nl(),library=lib,lef=parse_lef(lef)).to_dict()
    codes={x['code'] for x in r['findings']}
    assert 'LIBERTY_CELL_MISSING' in codes
    assert 'LEF_MACRO_MISSING' in codes
    assert not r['ready']


def test_design_check_catches_def_type_mismatch(tmp_path):
    deffile=tmp_path/'x.def'; deffile.write_text('''UNITS DISTANCE MICRONS 1000 ;\nCOMPONENTS 1 ;\n- u1 INV + PLACED ( 0 0 ) N ;\nEND COMPONENTS\nPINS 0 ;\nEND PINS\nNETS 0 ;\nEND NETS\nEND DESIGN\n''')
    r=analyze_design_consistency(_nl(),deffile=parse_def(deffile)).to_dict()
    assert any(x['code']=='DEF_MACRO_MISMATCH' for x in r['findings'])
    assert not r['ready']
