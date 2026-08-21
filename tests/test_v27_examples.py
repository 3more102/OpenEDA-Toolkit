from pathlib import Path
import json

from openeda.timing_waveform import build_timing_waveform
from openeda.rdc_temporal import load_temporal_reset_intents, analyze_rdc_temporal
from openeda.repro_bundle import generate_reproducibility_bundle

ROOT=Path(__file__).resolve().parents[1]

def test_v27_timing_example():
    report=json.loads((ROOT/'examples/v27/timing_report.json').read_text())
    w=build_timing_waveform(report,clock_period_ns=10,setup_ns=0.2,hold_ns=0.1,uncertainty_ns=0.05)
    assert w['arrival_ns']==9.1 and w['slack_ns']==0.7 and w['passed']


def test_v27_reset_example():
    intents=load_temporal_reset_intents(ROOT/'examples/v27/reset_temporal_intent.json')
    r=analyze_rdc_temporal(ROOT/'examples/v27/reset_trace.vcd',intents)
    assert r['ready']
    assert r['resets'][0]['deassertions'][0]['sync_cycles']==2
    assert r['sequencing'][0]['status']=='PASS'


def test_v27_repro_example(tmp_path: Path):
    r=generate_reproducibility_bundle(ROOT/'examples/v27/environment_profile.json',tmp_path/'bundle')
    assert r['openeda_version']=='2.7.0'
    assert (tmp_path/'bundle'/'Containerfile').exists()
