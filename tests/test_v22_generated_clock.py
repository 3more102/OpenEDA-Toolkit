import pytest

from openeda.sdc import parse_sdc


def test_generated_clock_explicit_edges_and_shifts(tmp_path):
    sdc = tmp_path / "edges.sdc"
    sdc.write_text(
        "create_clock -name src -period 10 -waveform {1 4} [get_ports clk]\n"
        "create_generated_clock -name g -source [get_clocks src] -edges {2 3 4} -edge_shift {0.5 1.0 1.5} [get_pins u_div/CLK]\n",
        encoding="utf-8",
    )
    c = parse_sdc(sdc)
    g = c.clocks["g"]
    assert g.edges == (2, 3, 4)
    assert g.edge_shifts == (0.5, 1.0, 1.5)
    assert g.period == pytest.approx(11.0)
    assert g.phase_offset == pytest.approx(3.5)
    assert g.waveform == pytest.approx((0.0, 7.5))
    d = g.to_dict()
    assert d["edges"] == [2, 3, 4]
    assert d["edge_shifts"] == [0.5, 1.0, 1.5]


def test_generated_clock_invert_preserves_ratio_and_flips_duty(tmp_path):
    sdc = tmp_path / "invert.sdc"
    sdc.write_text(
        "create_clock -name src -period 10 -waveform {1 4} [get_ports clk]\n"
        "create_generated_clock -name g -source [get_clocks src] -divide_by 2 -invert [get_pins u_div/CLK]\n",
        encoding="utf-8",
    )
    c = parse_sdc(sdc)
    g = c.clocks["g"]
    assert g.period == pytest.approx(20.0)
    assert g.inverted is True
    assert g.phase_offset == pytest.approx(6.0)
    assert g.waveform == pytest.approx((0.0, 14.0))


def test_generated_clock_rejects_invalid_edge_combinations(tmp_path):
    bad = tmp_path / "bad.sdc"
    bad.write_text(
        "create_clock -name src -period 10 [get_ports clk]\n"
        "create_generated_clock -name g -source [get_clocks src] -divide_by 2 -edges {1 3 5} [get_pins u/CLK]\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="cannot be combined"):
        parse_sdc(bad)

    bad.write_text(
        "create_clock -name src -period 10 [get_ports clk]\n"
        "create_generated_clock -name g -source [get_clocks src] -edges {1 3 5} -edge_shift {0 1} [get_pins u/CLK]\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="one value per"):
        parse_sdc(bad)
