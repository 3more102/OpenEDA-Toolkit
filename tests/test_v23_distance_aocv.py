from pathlib import Path

from openeda.def_parser import parse_def
from openeda.netlist import Netlist
from openeda.sta import AOCVProfile, TimingLibrary, analyze_timing, derive_def_edge_distances

ROOT = Path(__file__).resolve().parents[1]


def test_distance_profile_multiplies_stage_and_distance_factor():
    profile = AOCVProfile.from_dict({
        "cell_late": [1.10, 1.05],
        "distance_bins_um": [50, 200],
        "cell_late_distance": [1.0, 1.2],
        "net_late_distance": [1.0, 1.3],
    })
    assert profile.to_dict()["schema"] == "openeda-aocv-v2"
    assert profile.factor("cell", "late", 1, distance_um=20) == 1.10
    assert abs(profile.factor("cell", "late", 2, distance_um=100) - 1.26) < 1e-12
    assert abs(profile.factor("net", "late", 1, distance_um=500) - 1.3) < 1e-12


def test_def_hpwl_distance_map(tmp_path):
    deffile = tmp_path / "placed.def"
    deffile.write_text("""
VERSION 5.8 ;
UNITS DISTANCE MICRONS 1000 ;
DIEAREA ( 0 0 ) ( 500000 500000 ) ;
COMPONENTS 2 ;
- u1 INV + PLACED ( 10000 20000 ) N ;
- u2 INV + PLACED ( 110000 70000 ) N ;
END COMPONENTS
PINS 1 ;
- out + NET n1 + DIRECTION OUTPUT + PLACED ( 210000 70000 ) N ;
END PINS
NETS 1 ;
- n1 ( u1 Y ) ( u2 A ) ( PIN out ) ;
END NETS
END DESIGN
""", encoding="utf-8")
    distances = derive_def_edge_distances(parse_def(deffile))
    # HPWL = (210-10) + (70-20) = 250 um.
    assert distances == {"n1": 250.0}


def test_distance_aware_net_derate_changes_timing():
    nl = Netlist.from_json(ROOT / "examples/comb_netlist.json")
    lib = TimingLibrary.from_json(ROOT / "examples/timing_lib.json")
    profile = AOCVProfile.from_dict({
        "distance_bins_um": [10, 100],
        "net_late_distance": [1.0, 2.0],
        "net_early_distance": [1.0, 1.0],
        "cell_late_distance": [1.0, 1.0],
        "cell_early_distance": [1.0, 1.0],
    })
    base = analyze_timing(nl, lib, 2.0, wire_delay=0.1, aocv=profile)
    physical = analyze_timing(
        nl, lib, 2.0, wire_delay=0.1, aocv=profile,
        aocv_distances={"n1": 100.0, "n2": 100.0, "y": 100.0},
    )
    assert physical.worst_slack < base.worst_slack
    assert physical.aocv["distance_annotations"] == 3


def test_multiclock_accepts_distance_annotations():
    from openeda.sdc import parse_sdc
    from openeda.sta import analyze_multiclock_timing
    nl = Netlist.from_json(ROOT / "examples/multiclock_netlist.json")
    lib = TimingLibrary.from_liberty(ROOT / "examples/mini_cells.lib")
    constraints = parse_sdc(ROOT / "examples/multiclock_constraints.sdc")
    profile = AOCVProfile.from_dict({
        "distance_bins_um": [50, 200],
        "net_late_distance": [1.0, 1.1],
        "net_early_distance": [1.0, 0.98],
        "cell_late_distance": [1.0, 1.0],
        "cell_early_distance": [1.0, 1.0],
    })
    result = analyze_multiclock_timing(
        nl, lib, constraints, wire_delay=0.01, aocv=profile,
        aocv_distances={"n_a": 100.0, "n_b": 150.0},
    )
    assert result.aocv["schema"] == "openeda-aocv-v2"
    assert result.aocv["distance_annotations"] == 2


def test_mmmc_forwards_distance_annotations():
    from openeda.mmmc import TimingView, analyze_mmmc
    nl = Netlist.from_json(ROOT / "examples/comb_netlist.json")
    lib = TimingLibrary.from_json(ROOT / "examples/timing_lib.json")
    profile = AOCVProfile.from_dict({
        "distance_bins_um": [20, 200],
        "net_late_distance": [1.0, 1.2],
        "net_early_distance": [1.0, 1.0],
        "cell_late_distance": [1.0, 1.0],
        "cell_early_distance": [1.0, 1.0],
    })
    result = analyze_mmmc(
        nl, [TimingView("typ", lib)], 2.0, wire_delay=0.1,
        aocv=profile, aocv_distances={"n1": 100.0},
    )
    assert result.views["typ"].aocv["distance_annotations"] == 1


def test_distance_report_keeps_coverage_and_omitted_nets_visible(tmp_path):
    from openeda.def_parser import parse_def
    from openeda.sta import derive_def_edge_distance_report
    path = tmp_path / "coverage.def"
    path.write_text("""
VERSION 5.8 ;
UNITS DISTANCE MICRONS 1000 ;
COMPONENTS 2 ;
- u1 INV + PLACED ( 0 0 ) N ;
- u2 INV ;
END COMPONENTS
PINS 1 ;
- out + NET good + DIRECTION OUTPUT + PLACED ( 100000 0 ) N ;
END PINS
NETS 2 ;
- good ( u1 Y ) ( PIN out ) ;
- omitted ( u1 Y ) ( u2 A ) ;
END NETS
END DESIGN
""", encoding="utf-8")
    report = derive_def_edge_distance_report(parse_def(path))
    assert report["schema"] == "openeda-aocv-distance-map-v1"
    assert report["schema_revision"] == 2
    assert report["annotated_nets"] == 1
    assert report["omitted_nets_count"] == 1
    assert report["coverage"] == 0.5
    assert report["omitted_nets"][0]["net"] == "omitted"


def test_normalize_precomputed_v2_distance_report(tmp_path):
    import json
    from openeda.sta import normalize_distance_map
    path = tmp_path / "distances.json"
    path.write_text(json.dumps({"schema":"openeda-aocv-distance-map-v2","distances_um":{"n1":12.5}}), encoding="utf-8")
    assert normalize_distance_map(path) == {"n1": 12.5}
