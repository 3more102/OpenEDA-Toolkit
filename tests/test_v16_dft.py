from pathlib import Path
import json

from openeda.netlist import Netlist
from openeda.atpg import generate_path_delay_tests
from openeda.advanced_dft import (
    plan_scan_compression, diagnose_from_atpg_report, build_jtag_plan,
    tap_next_state, march_c_minus_plan, MemorySpec,
)

ROOT=Path(__file__).resolve().parents[1]


def test_path_delay_atpg_sensitizes_comb_path():
    nl=Netlist.from_json(ROOT/'examples/comb_netlist.json')
    r=generate_path_delay_tests(nl, [['a','n1','n2','y']], max_exhaustive_inputs=3, max_patterns=64)
    assert r.total_faults == 2
    assert r.detected_faults == 2
    assert r.coverage_percent == 100.0
    assert {f for p in r.patterns for f in p.detects} == {
        'a->n1->n2->y/PDR', 'a->n1->n2->y/PDF'
    }


def test_path_delay_rejects_unknown_net():
    nl=Netlist.from_json(ROOT/'examples/comb_netlist.json')
    try:
        generate_path_delay_tests(nl, [['a','missing']])
    except ValueError as e:
        assert 'unknown path net' in str(e)
    else:
        raise AssertionError('expected ValueError')


def test_scan_compression_plan_is_deterministic():
    a=plan_scan_compression(16,input_channels=4,output_channels=2,phase_seed=3)
    b=plan_scan_compression(16,input_channels=4,output_channels=2,phase_seed=3)
    assert a.to_dict() == b.to_dict()
    assert a.nominal_compression_ratio == 4.0
    assert len(a.decompressor) == 16
    assert sum(bool(v) for v in a.compactor.values()) == 2


def test_fault_diagnosis_ranks_consistent_fault():
    report={
        'patterns': [
            {'detects':['f0','f1']},
            {'detects':['f1']},
            {'detects':['f2']},
        ]
    }
    r=diagnose_from_atpg_report(report,[0,1],top_n=3)
    assert r.candidates[0].fault == 'f1'
    assert r.candidates[0].score == 1.0


def test_jtag_plan_boundary_register():
    nl=Netlist.from_json(ROOT/'examples/comb_netlist.json')
    plan=build_jtag_plan(nl,ir_length=4)
    assert plan.boundary_length == 4
    assert plan.instructions['BYPASS'] == '1111'
    assert [c.port for c in plan.boundary_cells] == ['a','b','c','y']


def test_tap_state_machine_reset_and_shift_dr():
    state='Test-Logic-Reset'
    for bit in [0,1,0,0]:
        state=tap_next_state(state,bit)
    assert state == 'Shift-DR'
    for _ in range(5):
        state=tap_next_state(state,1)
    assert state == 'Test-Logic-Reset'


def test_mbist_march_c_minus_cycle_count():
    r=march_c_minus_plan([MemorySpec('m0',32,8),MemorySpec('m1',16,16)])
    assert r.algorithm == 'March C-'
    assert len(r.operations) == 10
    assert r.cycles_by_memory['m0'] == 320
    assert r.total_cycles == 480

from openeda.advanced_dft import write_scan_compression_sv, write_jtag_tap_sv, write_mbist_controller_skeleton


def test_scan_compression_verilog_generation(tmp_path):
    plan=plan_scan_compression(4,input_channels=2,output_channels=2)
    out=write_scan_compression_sv(plan,tmp_path/'codec.sv')
    text=out.read_text()
    assert 'module openeda_scan_codec' in text
    assert 'scan_in_to_chains[3]' in text
    assert 'tester_out[1]' in text


def test_jtag_tap_verilog_generation_handles_single_cell(tmp_path):
    nl=Netlist.from_dict({'name':'one','ports':{'a':{'direction':'input','net':'a'}},'cell_types':{},'cells':[]})
    plan=build_jtag_plan(nl,ir_length=2)
    out=write_jtag_tap_sv(plan,tmp_path/'tap.sv')
    text=out.read_text()
    assert 'module openeda_jtag_tap' in text
    assert "ir_shift <= 2'b01" in text
    assert 'dr_shift <= tdi' in text
    assert '[0:1]' not in text


def test_mbist_controller_skeleton_generation(tmp_path):
    mem=MemorySpec('ram0',256,32)
    out=write_mbist_controller_skeleton(mem,tmp_path/'mbist.sv')
    text=out.read_text()
    assert 'module openeda_mbist_ram0' in text
    assert 'logic [7:0] mem_addr' in text
    assert 'localparam int WORDS=256' in text
    assert 'controller skeleton' in text

from openeda.advanced_dft import march_c_minus_reference


def test_march_c_minus_reference_preserves_paired_operations():
    seq=march_c_minus_reference(2)
    assert len(seq) == 20
    assert seq[:2] == [(0,'write0',None),(1,'write0',None)]
    assert seq[2:6] == [(0,'read0',0),(0,'write1',None),(1,'read0',0),(1,'write1',None)]
    assert (1,'read0',0) in seq and (1,'write1',None) in seq
    # Downward pair starts at the highest address.
    assert seq[10:14] == [(1,'read0',0),(1,'write1',None),(0,'read0',0),(0,'write1',None)]


def test_jtag_plan_uses_bypass_for_unimplemented_instruction_codes(tmp_path):
    nl=_comb_netlist() if '_comb_netlist' in globals() else None
    if nl is None:
        from openeda.netlist import Netlist
        nl=Netlist.from_json(Path(__file__).parents[1]/'examples/comb_netlist.json')
    plan=build_jtag_plan(nl,ir_length=4)
    assert 'IDCODE' not in plan.instructions
    out=write_jtag_tap_sv(plan,tmp_path/'tap.sv')
    text=out.read_text()
    assert "ir_latched == 4'b0000 || ir_latched == 4'b0001" in text
    assert "? dr_shift[0] : bypass_shift" in text
