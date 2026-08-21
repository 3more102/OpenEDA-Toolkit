from pathlib import Path
import hashlib
import json

from openeda.repro_bundle import generate_reproducibility_bundle

PROFILE={
 'schema':'openeda-environment-profile-v1',
 'openeda_version':'2.7.0',
 'python':{'version':'3.11.9','implementation':'CPython','executable':'/usr/bin/python'},
 'platform':{'system':'Linux','release':'x','machine':'x86_64','platform':'Linux-x'},
 'tools':[
   {'name':'Graphviz','executable':'dot','available':True,'path':'/usr/bin/dot','version':'dot 2.0'},
   {'name':'OpenSTA','executable':'sta','available':False,'path':None,'version':None},
 ],
 'selected_environment':{'LANG':'C.UTF-8','LC_ALL':None,'TZ':'UTC'},
 'profile_sha256':'abc123',
}

def test_repro_bundle_without_wheel(tmp_path: Path):
    r=generate_reproducibility_bundle(PROFILE,tmp_path/'bundle')
    out=tmp_path/'bundle'
    assert (out/'Containerfile').exists()
    assert 'python:3.11-slim' in (out/'Containerfile').read_text()
    assert 'UNAVAILABLE sta' in (out/'Containerfile').read_text()
    lock=json.loads((out/'toolchain.lock.json').read_text())
    assert lock['openeda_version']=='2.7.0'
    manifest=json.loads((out/'bundle-manifest.json').read_text())
    assert manifest['built_container_image'] is False
    assert manifest['wheel'] is None
    assert r['schema']=='openeda-repro-bundle-v1'


def test_repro_bundle_copies_and_hashes_wheel(tmp_path: Path):
    wheel=tmp_path/'openeda_toolkit-2.7.0-py3-none-any.whl'; wheel.write_bytes(b'fake-wheel')
    r=generate_reproducibility_bundle(PROFILE,tmp_path/'bundle',wheel=wheel,base_image='python:3.12-slim')
    copied=tmp_path/'bundle'/'wheels'/wheel.name
    assert copied.read_bytes()==b'fake-wheel'
    entry=next(x for x in r['artifacts'] if x['path'].startswith('wheels/'))
    assert entry['sha256']==hashlib.sha256(b'fake-wheel').hexdigest()
    assert r['base_image']=='python:3.12-slim'
