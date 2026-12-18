from pathlib import Path
import pytest
from openeda.spef import SPEFParasitics

ROOT=Path(__file__).resolve().parents[1]


def test_directional_coupling_ranking_and_activity():
    spef=SPEFParasitics.from_file(ROOT/'examples/coupled.spef')
    r=spef.coupling_risk_summary(activity={'n1':0.2,'n2':0.8})
    assert r['signoff'] is False
    assert r['directional_rows_total'] == 2
    assert r['ranking'][0]['aggressor'] == 'n2'
    assert r['ranking'][0]['aggressor_activity'] == pytest.approx(0.8)
    assert r['ranking'][0]['worst_case_incremental_delay_ns'] > 0


def test_coupling_ranking_top_and_validation():
    spef=SPEFParasitics.from_file(ROOT/'examples/coupled.spef')
    assert spef.coupling_risk_summary(top=1)['rows_returned'] == 1
    with pytest.raises(ValueError): spef.coupling_risk_summary(top=0)
    with pytest.raises(ValueError): spef.coupling_risk_summary(activity={'n1':1.2})


@pytest.mark.parametrize("delimiter", [":", "|"])
def test_mapped_internal_nodes_couple_the_resolved_nets(tmp_path, delimiter):
    path = tmp_path / "mapped.spef"
    a, b = f"*1{delimiter}2", f"*2{delimiter}2"
    path.write_text(f"""*SPEF "IEEE 1481-1998"
*DESIGN "mapped"
*DELIMITER {delimiter}
*C_UNIT 1 PF
*R_UNIT 1 OHM
*NAME_MAP
*1 core/net_a
*2 core/net_b
*D_NET *1 0.030
*CAP
1 *1{delimiter}1 0.010
2 {a} {b} 0.020
*RES
1 *1{delimiter}1 {a} 100
*END
*D_NET *2 0.025
*CAP
1 *2{delimiter}1 0.005
2 {b} {a} 0.020
*END
""")
    spef = SPEFParasitics.from_file(path)
    assert [c.key for c in spef.couplings] == [("core/net_a", "core/net_b")]
    assert spef.nets["core/net_a"].coupling_capacitance_f == pytest.approx(20e-15, abs=1e-20)
    assert spef.nets["core/net_b"].coupling_capacitance_f == pytest.approx(20e-15, abs=1e-20)
    assert spef.coupling_risk_summary()["directional_rows_total"] == 2
    assert spef.to_si_net_delays()["core/net_a"]["late"] == pytest.approx(0.005)
