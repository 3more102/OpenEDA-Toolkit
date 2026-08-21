import json
from pathlib import Path

from openeda.flow import run_flow


def test_external_opensta_dry_run_in_flow(tmp_path):
    root=Path(__file__).resolve().parents[1]
    cfg={
        "name":"opensta-flow",
        "top":"demo",
        "build_dir":str(tmp_path/"build"),
        "external_sta":{
            "netlist":str(root/"examples/full/netlist.v"),
            "sdc":str(root/"examples/full/constraints.sdc"),
            "liberties":[str(root/"examples/liberty/mini.lib")],
            "spef":str(root/"examples/coupled.spef"),
            "statistical_timing":{"mode":"normal","quantile":2.5},
            "out_dir":str(tmp_path/"opensta"),
            "dry_run":True,
        }
    }
    p=tmp_path/"project.json"; p.write_text(json.dumps(cfg))
    report=run_flow(p)
    stage=report["stages"]["external_sta"]
    assert report["success"] is True
    assert stage["success"] is True
    assert stage["statistical_timing"]["mode"] == "normal"
    assert Path(stage["script"]).exists()
