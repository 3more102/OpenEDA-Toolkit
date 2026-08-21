import json

from openeda.provenance import (
    diff_run_manifests,
    file_sha256,
    verify_run_manifest,
)


def _manifest(path, cfg, artifact):
    data = {
        "schema": "openeda-run-manifest-v1",
        "schema_revision": 2,
        "openeda_version": "2.1.0",
        "python": "3.11",
        "platform": "test",
        "config": str(cfg),
        "config_sha256": file_sha256(cfg),
        "git_commit": "abc",
        "tools": [{"name": "yosys", "available": False}],
        "input_sha256": {str(cfg): file_sha256(cfg)},
        "artifact_sha256": {str(artifact): file_sha256(artifact)},
    }
    path.write_text(json.dumps(data))


def test_manifest_verify_detects_tampered_artifact(tmp_path):
    cfg = tmp_path / "project.json"; cfg.write_text('{"name":"x"}\n')
    art = tmp_path / "report.json"; art.write_text('{"ok":true}\n')
    manifest = tmp_path / "manifest.json"; _manifest(manifest, cfg, art)
    assert verify_run_manifest(manifest)["status"] == "PASS"
    art.write_text('{"ok":false}\n')
    result = verify_run_manifest(manifest)
    assert result["status"] == "FAIL"
    assert result["artifacts"]["mismatched"][0]["path"] == str(art)


def test_manifest_diff_reports_input_and_metadata_changes(tmp_path):
    cfg = tmp_path / "project.json"; cfg.write_text('{"name":"x"}\n')
    a = tmp_path / "a.json"; a.write_text("one\n")
    b = tmp_path / "b.json"; b.write_text("two\n")
    m1 = tmp_path / "m1.json"; _manifest(m1, cfg, a)
    m2 = tmp_path / "m2.json"; _manifest(m2, cfg, b)
    raw = json.loads(m2.read_text()); raw["git_commit"] = "def"; m2.write_text(json.dumps(raw))
    result = diff_run_manifests(m1, m2)
    assert result["changed"]
    assert result["metadata_changes"]["git_commit"] == {"baseline": "abc", "current": "def"}
    assert str(a) in result["artifacts"]["removed"]
    assert str(b) in result["artifacts"]["added"]
