from pathlib import Path
from openeda.spef import SPEFParasitics

ROOT=Path(__file__).resolve().parents[1]

def test_coupling_noise_screening():
    s=SPEFParasitics.from_file(ROOT/'examples/coupled.spef')
    r=s.noise_summary(supply_voltage=1.0,receiver_threshold_fraction=0.2)
    assert r['schema'] == 'openeda-si-noise-v1'
    assert r['worst_victim'] is not None
    assert r['worst_victim']['worst_case_noise_v'] >= 0
    assert 'signoff' in r['model']

def test_noise_input_validation():
    s=SPEFParasitics.from_file(ROOT/'examples/coupled.spef')
    try: s.noise_summary(supply_voltage=0)
    except ValueError: pass
    else: raise AssertionError('expected ValueError')
