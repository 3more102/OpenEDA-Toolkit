import json
from pathlib import Path
from openeda.flow import run_flow


def test_v18_optional_stages_flow(tmp_path):
    (tmp_path/"dut.sv").write_text("module dut(input a, output y); assign y=a; endmodule\n")
    # DSE result fixtures and measured ECO candidates are intentionally backend-independent.
    (tmp_path/"dse_results.json").write_text(json.dumps({"results":[
        {"id":"p1","worst_setup_slack":0.02,"area":110,"power_w":0.04,"congestion":0},
        {"id":"p2","worst_setup_slack":-0.02,"area":90,"power_w":0.03,"congestion":0},
    ]}))
    (tmp_path/"eco1.json").write_text(json.dumps({"post_route_sta":{"worst_setup_slack":-0.05,"worst_hold_slack":0.01}}))
    (tmp_path/"eco2.json").write_text(json.dumps({"post_route_sta":{"worst_setup_slack":0.02,"worst_hold_slack":0.03}}))
    cfg={
        "name":"v18", "top":"dut", "sources":["dut.sv"], "build_dir":"build",
        "dse":{"enabled":True,"utilizations":[0.5],"aspect_ratios":[1.0],"densities":[0.6],"clock_periods":[5.0],"results":"dse_results.json"},
        "eco_iterative":{"enabled":True,"candidate_reports":["eco1.json","eco2.json"]},
        "timing_dashboard":{"output":"build/timing.html"},
        "report":"build/report.json",
    }
    (tmp_path/"project.json").write_text(json.dumps(cfg))
    r=run_flow(tmp_path/"project.json")
    assert r["stages"]["dse"]["best"]["id"] == "p1"
    assert r["stages"]["eco_iterative"]["accepted_iterations"] >= 1
    assert Path(r["timing_dashboard"]).exists()
    assert Path(r["stages"]["dse"]["manifest"]).exists()
