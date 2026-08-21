from openeda.cdc import CDCReport, Crossing
from openeda.cdc_protocol import CDCProtocolIntent, analyze_cdc_protocols


def crossing(net, dst, src="clk_a", dst_domain="clk_b", classification="synchronized_2ff"):
    return Crossing(
        source_cell=f"src_{net}", source_pin="Q", source_domain=src, source_net=net,
        destination_cell=dst, destination_pin="D", destination_domain=dst_domain,
        classification=classification, severity="info" if classification == "synchronized_2ff" else "error",
    )


def report(rows):
    return CDCReport(clocks={}, sequential_cells={}, crossings=list(rows))


def test_coherent_bus_rejects_independent_bit_synchronizers():
    intent = CDCProtocolIntent.from_dict({
        "id": "cfg", "kind": "coherent_bus", "source_domain": "clk_a",
        "destination_domain": "clk_b", "members": ["cfg_*"],
    })
    result = analyze_cdc_protocols(report([
        crossing("cfg_0", "sync0_ff1"), crossing("cfg_1", "sync1_ff1"),
    ]), [intent])
    assert not result["ready"]
    assert result["findings"][0]["code"] == "independent_sync_breaks_coherency"


def test_gray_bus_requires_synchronizers_but_marks_temporal_proof_open():
    intent = CDCProtocolIntent.from_dict({
        "id": "ptr", "kind": "gray_bus", "source_domain": "clk_a",
        "destination_domain": "clk_b", "members": ["gray_*"],
    })
    result = analyze_cdc_protocols(report([
        crossing("gray_0", "g0_ff1"), crossing("gray_1", "g1_ff1"),
    ]), [intent])
    assert result["ready"]
    assert not result["proof_complete"]
    assert result["findings"][0]["code"] == "gray_temporal_property_unproven"


def test_handshake_requires_synchronized_request_and_acknowledge():
    intent = CDCProtocolIntent.from_dict({
        "id": "reqack", "kind": "handshake", "source_domain": "clk_a",
        "destination_domain": "clk_b", "request": ["req"], "acknowledge": ["ack"],
    })
    rows = [
        crossing("req", "req_sync"),
        crossing("ack", "ack_sync", src="clk_b", dst_domain="clk_a"),
    ]
    result = analyze_cdc_protocols(report(rows), [intent])
    assert result["ready"]
    assert result["summary"]["warnings"] == 1
    assert result["findings"][0]["code"] == "handshake_structure_valid"


def test_bundled_data_control_must_be_synchronized():
    intent = CDCProtocolIntent.from_dict({
        "id": "payload", "kind": "bundled_data", "source_domain": "clk_a",
        "destination_domain": "clk_b", "data": ["data_*"], "control": ["valid"],
    })
    rows = [
        crossing("data_0", "capture0", classification="unsafe"),
        crossing("data_1", "capture1", classification="unsafe"),
        crossing("valid", "valid_ff1", classification="unsafe"),
    ]
    result = analyze_cdc_protocols(report(rows), [intent])
    assert not result["ready"]
    assert result["findings"][0]["code"] == "unsafe_bundled_control"


def test_strict_coverage_rejects_uncovered_crossing():
    intent = CDCProtocolIntent.from_dict({
        "id": "ptr", "kind": "gray_bus", "source_domain": "clk_a",
        "destination_domain": "clk_b", "members": ["gray_*"],
    })
    result = analyze_cdc_protocols(report([
        crossing("gray_0", "g0_ff1"),
        crossing("unowned", "u_ff1"),
    ]), [intent], strict_coverage=True)
    assert not result["ready"]
    assert not result["coverage_ready"]
    assert result["summary"]["uncovered_crossings"] == 1


def test_strict_coverage_rejects_overlapping_protocol_ownership():
    gray = CDCProtocolIntent.from_dict({
        "id": "gray", "kind": "gray_bus", "source_domain": "clk_a",
        "destination_domain": "clk_b", "members": ["shared"],
    })
    coherent = CDCProtocolIntent.from_dict({
        "id": "coherent", "kind": "coherent_bus", "source_domain": "clk_a",
        "destination_domain": "clk_b", "members": ["shared"],
    })
    result = analyze_cdc_protocols(report([crossing("shared", "sync_ff1")]), [gray, coherent], strict_coverage=True)
    assert not result["ready"]
    assert result["summary"]["overlapping_crossings"] == 1
    assert result["coverage_conflicts"][0]["protocol_ids"] == ["coherent", "gray"]
