from pathlib import Path
import json
import openeda
from openeda.release_readiness import build_release_readiness, load_readiness_policy, verify_release_readiness_bundle


def test_v33_version_and_example_readiness(tmp_path: Path):
    assert openeda.__version__ == '3.5.0'
    root=Path(__file__).resolve().parents[1]
    policy=load_readiness_policy(root/'examples/v33/readiness_policy.json')
    report=build_release_readiness(
        [
            root/'examples/v33/closure_gate.json',
            root/'examples/v33/history_gate.json',
            root/'examples/v33/manifest_verification.json',
            root/'examples/v33/environment_diff.json',
        ],
        artifact_paths=[root/'examples/v33/release_artifact.txt'],
        policy=policy,
        bundle_dir=tmp_path/'bundle',
        openeda_version=openeda.__version__,
    )
    assert report['ready'] is True
    assert report['summary']['recognized_checks'] == 4
    assert report['summary']['artifacts'] == 1
    verify=verify_release_readiness_bundle(tmp_path/'bundle')
    assert verify['success'] is True
    assert verify['checked'] == 5
