from pathlib import Path
import json
from openeda.cli import main

SPEF='''*SPEF "IEEE 1481-1998"\n*C_UNIT 1 PF\n*R_UNIT 1 OHM\n*D_NET victim 0.05\n*CAP\n1 victim 0.01\n2 victim:1 0.02\n3 victim:2 0.02\n4 victim:1 aggressor:1 0.01\n*RES\n1 victim victim:1 100\n2 victim:1 victim:2 200\n*END\n'''

def test_distributed_si_cli(tmp_path, monkeypatch):
    p=tmp_path/'x.spef'; p.write_text(SPEF)
    out=tmp_path/'r.json'
    monkeypatch.setattr('sys.argv',['openeda','distributed-si',str(p),'--net','victim','--driver-node','victim','--receiver-node','victim:2','--duration','0.1','--timestep','0.01','-o',str(out)])
    assert main()==0
    assert json.loads(out.read_text())['signoff'] is False

def test_timing_path_svg_cli(tmp_path, monkeypatch):
    rpt=tmp_path/'t.json'; rpt.write_text(json.dumps({'top_paths':[{'kind':'setup','endpoint':'q','slack':0.2,'path':['a','b','q']}]}))
    out=tmp_path/'p.svg'
    monkeypatch.setattr('sys.argv',['openeda','timing-path-svg',str(rpt),'-o',str(out)])
    assert main()==0
    assert '<svg' in out.read_text()

def test_env_profile_cli(tmp_path, monkeypatch):
    a=tmp_path/'a.json'; b=tmp_path/'b.json'; d=tmp_path/'d.json'
    monkeypatch.setattr('sys.argv',['openeda','env-profile','capture','-o',str(a),'--no-tool-versions'])
    assert main()==0
    monkeypatch.setattr('sys.argv',['openeda','env-profile','capture','-o',str(b),'--no-tool-versions'])
    assert main()==0
    monkeypatch.setattr('sys.argv',['openeda','env-profile','compare',str(a),str(b),'-o',str(d)])
    assert main()==0
    assert json.loads(d.read_text())['identical'] is True
