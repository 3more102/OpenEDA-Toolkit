from pathlib import Path
import openeda
from openeda.netlist import Netlist
from openeda.sta import TimingLibrary, resolve_case_analysis
from openeda.cdc_protocol import load_cdc_protocol_intents
from openeda.rdc_temporal import load_temporal_reset_intents
from openeda.formal_intent import generate_formal_intent_pack

ROOT=Path(__file__).resolve().parents[1]
EX=ROOT/'examples'/'v28'

def test_v28_case_example():
    r=resolve_case_analysis(Netlist.from_json(EX/'case_netlist.json'),TimingLibrary.from_json(EX/'case_lib.json'),{'MODE':0})
    assert r['resolved_net_values']['nsel']==1
    assert r['propagation']['derived_pins']['pin:u_inv/Y']==1


def test_v28_formal_pack_example(tmp_path: Path):
    cdc=load_cdc_protocol_intents(EX/'cdc_intent.json')
    rdc=load_temporal_reset_intents(EX/'rdc_formal_intent.json')
    r=generate_formal_intent_pack(tmp_path/'formal',cdc_intents=cdc,reset_intents=rdc,domain_clocks={'write':'wr_clk','control':'ctrl_clk'},bind_top='dut')
    assert r['summary']['properties']==9
    assert r['summary']['unresolved']==0
    assert r['proof_executed'] is False


def test_v28_public_api_and_version():
    assert openeda.__version__=='3.5.0'
    assert callable(openeda.resolve_case_analysis)
    assert callable(openeda.generate_formal_intent_pack)
