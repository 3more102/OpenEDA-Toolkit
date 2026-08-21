from pathlib import Path

from openeda.cdc_protocol import CDCProtocolIntent
from openeda.rdc_temporal import TemporalResetIntent
from openeda.formal_intent import generate_formal_intent_pack


def test_generates_cdc_and_rdc_properties_without_claiming_proof(tmp_path: Path):
    cdc = [
        CDCProtocolIntent.from_dict({
            "id": "gray_ptr",
            "kind": "gray_bus",
            "source_domain": "wr",
            "destination_domain": "rd",
            "members": ["wr_gray[0]", "wr_gray[1]", "wr_gray[2]"],
        }),
        CDCProtocolIntent.from_dict({
            "id": "req_ack",
            "kind": "handshake",
            "source_domain": "src",
            "destination_domain": "dst",
            "request": "req_src",
            "acknowledge": "ack_src_sync",
        }),
    ]
    resets = [
        TemporalResetIntent.from_dict({
            "id": "por",
            "reset": "por_n",
            "clock": "clk_a",
            "active_level": 0,
            "synchronized_reset": "por_sync_n",
            "min_sync_cycles": 2,
        }),
        TemporalResetIntent.from_dict({
            "id": "core",
            "reset": "core_rst_n",
            "clock": "clk_b",
            "active_level": 0,
            "synchronized_reset": "core_sync_n",
            "min_sync_cycles": 2,
            "depends_on": ["por"],
        }),
    ]
    report = generate_formal_intent_pack(
        tmp_path,
        cdc_intents=cdc,
        reset_intents=resets,
        domain_clocks={"wr": "wr_clk", "src": "src_clk"},
        bind_top="dut",
    )
    assert report["proof_executed"] is False
    assert report["proof_status"] == "NOT_RUN"
    assert report["summary"]["properties"] == 9
    assert report["summary"]["unresolved"] == 0
    props = (tmp_path / "openeda_intent_properties.sv").read_text()
    assert "$onehot0" in props
    assert "p_request_persists" in props
    assert "p_min_sync_cycles" in props
    assert "p_reset_dependency" in props
    bindings = (tmp_path / "openeda_intent_bindings.sv").read_text()
    assert "bind dut" in bindings
    assert ".clk(wr_clk)" in bindings


def test_wildcards_and_missing_clock_are_reported_not_guessed(tmp_path: Path):
    cdc = [CDCProtocolIntent.from_dict({
        "id": "gray_wild",
        "kind": "gray_bus",
        "source_domain": "src",
        "destination_domain": "dst",
        "members": ["gray*"],
    })]
    report = generate_formal_intent_pack(tmp_path, cdc_intents=cdc)
    assert report["summary"]["properties"] == 0
    assert report["summary"]["unresolved"] == 1
    assert "clock mapping" in report["unresolved"][0]
    assert report["formal_signoff_claimed"] is False
