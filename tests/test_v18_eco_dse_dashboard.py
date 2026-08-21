import json
from pathlib import Path

from openeda.eco_iterative import optimize_eco_candidates
from openeda.dse import generate_floorplan_points, rank_dse_results
from openeda.timing_dashboard import write_timing_dashboard


def report(setup,hold,power=0.1,overflow=0,drc=0):
    return {"post_route_sta":{"worst_setup_slack":setup,"worst_hold_slack":hold},"stages":{"physical_design":{"metrics":{"total_power_w":power,"congestion":{"overflow":overflow},"route_drc":{"violations":drc}}}}}


def test_iterative_eco_accepts_improvement_and_rolls_back_regression():
    base=report(-0.2,-0.05)
    better=report(-0.05,0.01)
    worse=report(-0.3,-0.1)
    best=report(0.02,0.03)
    out=optimize_eco_candidates(base,[better,worse,best],setup_target=0,hold_target=0)
    assert [x["decision"] for x in out["iterations"]] == ["baseline","accept","rollback","accept"]
    assert out["targets_met"]
    assert out["accepted_iterations"] == 2


def test_dse_generate_and_rank_prefers_timing_feasible_then_ppa():
    pts=generate_floorplan_points(utilizations=[0.5,0.6],aspect_ratios=[1.0],densities=[0.6],clock_periods=[5.0])
    assert len(pts)==2
    rows=[
        {"id":"fast-bad-ppa","worst_setup_slack":0.1,"area":120,"power_w":0.9,"congestion":2},
        {"id":"best","worst_setup_slack":0.05,"area":100,"power_w":0.5,"congestion":0},
        {"id":"small-but-fails","worst_setup_slack":-0.01,"area":80,"power_w":0.4,"congestion":0},
    ]
    ranked=rank_dse_results(rows,timing_target=0.0)
    assert ranked["best"]["id"] == "best"
    assert ranked["results"][-1]["id"] == "small-but-fails"


def test_timing_dashboard_contains_searchable_paths(tmp_path):
    report={"sta":{"worst_slack":-0.1,"worst_setup_slack":-0.1,"worst_hold_slack":0.02,"critical_check":"setup","critical_path":["pin:u1/Q","pin:u2/D"],"top_paths":[{"check":"setup","slack":-0.1,"endpoint":"pin:u2/D","launch_clock":"clkA","capture_clock":"clkB","path":["pin:u1/Q","net:n1","pin:u2/D"]}]}}
    out=write_timing_dashboard(report,tmp_path/"timing.html")
    text=out.read_text()
    assert "OpenEDA Timing Explorer" in text
    assert "pin:u2/D" in text
    assert "Filter paths" in text
