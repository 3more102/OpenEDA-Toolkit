import json
from pathlib import Path
import subprocess
import sys


def run(*args):
    return subprocess.run([sys.executable, '-m', 'openeda', *args], text=True, capture_output=True)


def _write(path: Path, data: dict):
    path.write_text(json.dumps(data), encoding='utf-8')
    return path


def test_readiness_cli_builds_bundle_and_verifies(tmp_path: Path):
    gate=_write(tmp_path/'gate.json', {'schema':'openeda-closure-policy-v1','passed':True})
    hist=_write(tmp_path/'history_gate.json', {'schema':'openeda-closure-history-policy-v1','passed':True})
    policy=_write(tmp_path/'policy.json', {'required_checks':['closure_gate','history_gate'],'min_artifacts':1})
    artifact=tmp_path/'release.zip'; artifact.write_bytes(b'release')
    bundle=tmp_path/'bundle'; out=tmp_path/'readiness.json'; md=tmp_path/'readiness.md'
    r=run('closure','readiness',str(gate),str(hist),'--policy',str(policy),'--artifact',str(artifact),'--bundle-dir',str(bundle),'--markdown',str(md),'-o',str(out),'--fail-on-not-ready')
    assert r.returncode == 0, r.stderr
    data=json.loads(out.read_text())
    assert data['ready'] is True
    assert bundle.joinpath('release-readiness.json').exists()
    assert md.exists()
    vr=run('closure','readiness-verify',str(bundle),'--fail-on-error')
    assert vr.returncode == 0, vr.stderr


def test_readiness_cli_fail_on_not_ready(tmp_path: Path):
    gate=_write(tmp_path/'gate.json', {'schema':'openeda-closure-policy-v1','passed':False})
    r=run('closure','readiness',str(gate),'--fail-on-not-ready')
    assert r.returncode == 1
    assert 'NOT_READY' in r.stdout


def test_readiness_verify_cli_detects_tamper(tmp_path: Path):
    gate=_write(tmp_path/'gate.json', {'schema':'openeda-closure-policy-v1','passed':True})
    artifact=tmp_path/'artifact.bin'; artifact.write_bytes(b'abc')
    bundle=tmp_path/'bundle'
    r=run('closure','readiness',str(gate),'--artifact',str(artifact),'--bundle-dir',str(bundle))
    assert r.returncode == 0
    manifest=json.loads((bundle/'release-readiness.json').read_text())
    copied=bundle/manifest['artifacts'][0]['bundle_path']
    copied.write_bytes(b'tampered')
    vr=run('closure','readiness-verify',str(bundle),'--fail-on-error')
    assert vr.returncode == 1
    assert 'mismatched' in vr.stdout
