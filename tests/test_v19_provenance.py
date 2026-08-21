import json
from pathlib import Path
from openeda.provenance import build_run_manifest, write_run_manifest, finalize_run_manifest, file_sha256


def test_manifest_v2_hashes_inputs_and_artifacts(tmp_path):
    src=tmp_path/'dut.sv'; src.write_text('module dut; endmodule\n')
    cfg=tmp_path/'project.json'; cfg.write_text(json.dumps({'sources':['dut.sv']}))
    m=build_run_manifest(cfg)
    assert m['schema']=='openeda-run-manifest-v1'
    assert m['schema_revision']==2
    assert m['input_sha256'][str(src.resolve())] == file_sha256(src)
    art=tmp_path/'report.json'; art.write_text('{"ok":true}\n')
    mp=write_run_manifest(cfg,tmp_path/'manifest.json')
    finalize_run_manifest(mp,{'report_path':str(art)})
    final=json.loads(mp.read_text())
    assert final['artifact_sha256'][str(art.resolve())] == file_sha256(art)
    assert 'completed_utc' in final
