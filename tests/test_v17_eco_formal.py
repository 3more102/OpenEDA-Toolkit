from openeda.eco import plan_eco, build_openroad_eco_script
from openeda.formal import FormalConfig, build_yosys_formal_script, run_formal


def test_eco_plan_setup_hold_and_openroad_script(tmp_path):
    report={"post_route_sta":{"worst_setup_slack":-0.21,"worst_hold_slack":-0.04}}
    plan=plan_eco(report,setup_target=0.05,hold_target=0.02,max_utilization=0.78)
    kinds=[a.kind for a in plan.actions]
    assert kinds == ["repair_setup","repair_hold"]
    tcl=build_openroad_eco_script(plan,write_prefix=tmp_path/"eco/final")
    assert "global_route -start_incremental" in tcl
    assert "repair_timing -setup" in tcl
    assert "repair_timing -hold" in tcl
    assert "global_route -end_incremental" in tcl
    assert "write_db" in tcl


def test_eco_power_recovery_only_after_timing_is_met():
    plan=plan_eco({"sta":{"worst_setup_slack":0.2,"worst_hold_slack":0.1}},recover_power=25)
    assert [a.kind for a in plan.actions] == ["recover_power"]
    assert "repair_timing -recover_power 25" in build_openroad_eco_script(plan)


def test_yosys_formal_bounded_and_inductive_scripts(tmp_path):
    bounded=build_yosys_formal_script(FormalConfig(["dut.sv"],"dut",sequence_depth=40,timeout_seconds=7))
    assert "read_verilog -sv -formal" in bounded
    assert "sat -verify -prove-asserts -set-assumes -seq 40 -timeout 7" in bounded
    induct=build_yosys_formal_script(FormalConfig(["dut.sv"],"dut",induction=True,induction_maxsteps=64))
    assert "-tempinduct -maxsteps 64" in induct
    dry=run_formal(FormalConfig(["dut.sv"],"dut",out_dir=str(tmp_path)),dry_run=True)
    assert dry["success"] and dry["dry_run"]
    assert (tmp_path/"formal.ys").exists()

from openeda.backends.eco import OpenROADECOConfig, build_openroad_eco_session, run_openroad_eco


def test_openroad_eco_backend_dry_run(tmp_path):
    plan=plan_eco({"sta":{"worst_setup_slack":-0.1,"worst_hold_slack":0.02}})
    cfg=OpenROADECOConfig(database="route.odb",liberties=["cells.lib"],sdc="top.sdc",out_dir=str(tmp_path))
    tcl=build_openroad_eco_session(cfg,plan)
    assert "read_liberty {cells.lib}" in tcl
    assert "read_db {route.odb}" in tcl
    assert "set_propagated_clock [all_clocks]" in tcl
    assert "repair_timing -setup" in tcl
    res=run_openroad_eco(cfg,plan,dry_run=True)
    assert res["success"] and res["dry_run"]
    assert (tmp_path/"eco_session.tcl").exists()
