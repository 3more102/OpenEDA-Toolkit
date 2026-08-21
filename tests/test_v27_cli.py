from pathlib import Path
import json
import os
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]

def _run(*args):
    env=dict(os.environ); env['PYTHONPATH']=str(ROOT/'src')
    return subprocess.run([sys.executable,'-m','openeda',*map(str,args)],cwd=ROOT,env=env,text=True,capture_output=True)


def test_timing_waveform_cli(tmp_path: Path):
    report=tmp_path/'t.json'; report.write_text(json.dumps({'top_paths':[{'kind':'setup','endpoint':'d','arrival':9.1,'slack':0.7,'path':['q','d']}],'required':{'d':9.8}}))
    svg=tmp_path/'w.svg'; js=tmp_path/'w.json'
    p=_run('timing-waveform',report,'-o',svg,'--json-output',js,'--clock-period','10','--setup','0.2','--hold','0.1')
    assert p.returncode==0, p.stderr
    assert svg.exists() and js.exists()
    assert json.loads(js.read_text())['schema']=='openeda-timing-waveform-v1'


def test_rdc_temporal_cli(tmp_path: Path):
    vcd=tmp_path/'r.vcd'; vcd.write_text('''$timescale 1ns $end
$scope module top $end
$var wire 1 ! clk $end
$var wire 1 " rst_n $end
$var wire 1 # rst_sync_n $end
$upscope $end
$enddefinitions $end
#0
0!
0"
0#
#5
1!
#10
0!
1"
#15
1!
#20
0!
#25
1!
1#
#30
0!
''')
    intent=tmp_path/'i.json'; intent.write_text(json.dumps({'resets':[{'id':'r','reset':'rst_n','clock':'clk','synchronized_reset':'rst_sync_n','min_sync_cycles':2}]}))
    report=tmp_path/'r.json'
    p=_run('rdc-temporal',vcd,'--intent',intent,'--fail-on-error','-o',report)
    assert p.returncode==0, p.stderr
    data=json.loads(report.read_text())
    assert data['ready'] and data['resets'][0]['deassertions'][0]['sync_cycles']==2


def test_repro_bundle_cli(tmp_path: Path):
    profile=tmp_path/'env.json'
    profile.write_text(json.dumps({'schema':'openeda-environment-profile-v1','openeda_version':'2.7.0','python':{'version':'3.11.2'},'platform':{},'tools':[],'selected_environment':{},'profile_sha256':'x'}))
    out=tmp_path/'bundle'
    p=_run('repro-bundle',profile,'-o',out)
    assert p.returncode==0, p.stderr
    assert (out/'Containerfile').exists()
    assert json.loads((out/'bundle-manifest.json').read_text())['built_container_image'] is False
