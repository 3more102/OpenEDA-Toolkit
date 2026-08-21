import json

from openeda import Project


def test_project_load_and_backend_api(tmp_path):
    (tmp_path / "project.json").write_text(json.dumps({"name": "api", "sources": []}))
    project = Project.load(tmp_path)
    assert project.config["name"] == "api"
    assert {x["name"] for x in project.backends()} == {"yosys", "opensta", "openroad"}
