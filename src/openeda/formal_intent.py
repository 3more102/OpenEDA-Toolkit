from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re

from .cdc_protocol import CDCProtocolIntent
from .rdc_temporal import TemporalResetIntent


_WILDCARD_RE = re.compile(r"[*?]")


def _safe(name: str) -> str:
    text = re.sub(r"[^A-Za-z0-9_$]", "_", str(name))
    if not text or text[0].isdigit():
        text = "p_" + text
    return text


def _exact(values: tuple[str, ...]) -> bool:
    return bool(values) and all(not _WILDCARD_RE.search(x) for x in values)


def _vector(names: list[str]) -> str:
    if len(names) == 1:
        return names[0]
    return "{" + ", ".join(reversed(names)) + "}"


@dataclass(frozen=True)
class FormalPropertyRecord:
    id: str
    category: str
    module: str
    property_names: tuple[str, ...]
    port_map: dict[str, str]
    source_intent: str

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "category": self.category,
            "module": self.module,
            "property_names": list(self.property_names),
            "port_map": dict(sorted(self.port_map.items())),
            "source_intent": self.source_intent,
        }


def _cdc_checker(intent: CDCProtocolIntent, domain_clocks: dict[str, str]) -> tuple[str | None, FormalPropertyRecord | None, str | None]:
    clk_expr = domain_clocks.get(intent.source_domain)
    if not clk_expr:
        return None, None, f"CDC {intent.id}: no exact source-domain clock mapping for {intent.source_domain!r}"
    module = f"openeda_cdc_{_safe(intent.id)}_checker"

    if intent.kind == "gray_bus":
        if not _exact(intent.members):
            return None, None, f"CDC {intent.id}: Gray members contain wildcard patterns; formal pack requires exact signal expressions"
        ports = {f"sig_{i}": sig for i, sig in enumerate(intent.members)}
        vector = _vector(list(ports))
        body = [
            f"module {module}(input logic clk, " + ", ".join(f"input logic {p}" for p in ports) + ");",
            "  // One-bit-or-no-change Gray transition property in the declared source domain.",
            f"  p_gray_onebit: assert property (@(posedge clk) $onehot0({vector} ^ $past({vector})));",
            "endmodule",
        ]
        rec = FormalPropertyRecord(intent.id, "cdc_gray", module, ("p_gray_onebit",), {"clk": clk_expr, **ports}, intent.id)
        return "\n".join(body), rec, None

    if intent.kind == "handshake":
        if len(intent.request) != 1 or len(intent.acknowledge) != 1 or not _exact(intent.request + intent.acknowledge):
            return None, None, f"CDC {intent.id}: handshake formal pack requires one exact request and one exact acknowledge expression"
        body = [
            f"module {module}(input logic clk, input logic req, input logic ack);",
            "  // Persistence safety: while acknowledge is absent, request may not disappear on the next source clock.",
            "  p_request_persists: assert property (@(posedge clk) (req && !ack) |=> (req || ack));",
            "endmodule",
        ]
        rec = FormalPropertyRecord(intent.id, "cdc_handshake", module, ("p_request_persists",), {"clk": clk_expr, "req": intent.request[0], "ack": intent.acknowledge[0]}, intent.id)
        return "\n".join(body), rec, None

    if intent.kind == "bundled_data":
        if not _exact(intent.data) or len(intent.control) != 1 or not _exact(intent.control):
            return None, None, f"CDC {intent.id}: bundled-data formal pack requires exact data expressions and one exact control expression"
        data_ports = {f"data_{i}": sig for i, sig in enumerate(intent.data)}
        vector = _vector(list(data_ports))
        body = [
            f"module {module}(input logic clk, input logic control, " + ", ".join(f"input logic {p}" for p in data_ports) + ");",
            "  // Safety screen: payload must be stable whenever the transfer control is sampled asserted.",
            f"  p_payload_stable: assert property (@(posedge clk) control |-> $stable({vector}));",
            "endmodule",
        ]
        rec = FormalPropertyRecord(intent.id, "cdc_bundled_data", module, ("p_payload_stable",), {"clk": clk_expr, "control": intent.control[0], **data_ports}, intent.id)
        return "\n".join(body), rec, None

    # Coherent buses need a transfer qualifier/protocol contract before a useful
    # temporal assertion can be generated without inventing behavior.
    return None, None, f"CDC {intent.id}: coherent_bus has no temporal qualifier; no formal property was invented"


def _reset_checker(intent: TemporalResetIntent) -> tuple[str | None, FormalPropertyRecord | None, str | None]:
    if len(intent.reset) != 1 or len(intent.clock) != 1 or not _exact(intent.reset + intent.clock):
        return None, None, f"RDC {intent.id}: formal pack requires one exact reset and clock expression"
    if len(intent.synchronized_reset) != 1 or not _exact(intent.synchronized_reset):
        return None, None, f"RDC {intent.id}: formal pack requires one exact synchronized_reset expression"
    module = f"openeda_rdc_{_safe(intent.id)}_checker"
    active = "!raw_reset" if intent.active_level == 0 else "raw_reset"
    sync_active = "!sync_reset" if intent.active_level == 0 else "sync_reset"
    raw_deassert = "$rose(raw_reset)" if intent.active_level == 0 else "$fell(raw_reset)"
    sync_deassert = "$rose(sync_reset)" if intent.active_level == 0 else "$fell(sync_reset)"
    raw_inactive = "raw_reset" if intent.active_level == 0 else "!raw_reset"
    lines = [
        f"module {module}(input logic clk, input logic raw_reset, input logic sync_reset);",
        "  // Synchronized reset must remain asserted while the raw asynchronous reset is asserted.",
        f"  p_no_early_release: assert property (@(posedge clk) ({active}) |-> ({sync_active}));",
        "  // Synchronized deassertion is never legal while raw reset remains active.",
        f"  p_release_requires_raw_inactive: assert property (@(posedge clk) ({sync_deassert}) |-> ({raw_inactive}));",
    ]
    props = ["p_no_early_release", "p_release_requires_raw_inactive"]
    if intent.min_sync_cycles > 0:
        # This is a bounded safety requirement, not a liveness proof. The exact
        # checker remains backend-neutral SVA and may require a full SVA frontend.
        lines += [
            f"  // After raw deassertion, keep synchronized reset asserted for at least {intent.min_sync_cycles} destination clocks.",
            f"  p_min_sync_cycles: assert property (@(posedge clk) ({raw_deassert}) |=> ({sync_active})[*{intent.min_sync_cycles}]);",
        ]
        props.append("p_min_sync_cycles")
    lines.append("endmodule")
    rec = FormalPropertyRecord(intent.id, "rdc_reset", module, tuple(props), {"clk": intent.clock[0], "raw_reset": intent.reset[0], "sync_reset": intent.synchronized_reset[0]}, intent.id)
    return "\n".join(lines), rec, None


def _dependency_checker(current: TemporalResetIntent, dependency: TemporalResetIntent) -> tuple[str, FormalPropertyRecord]:
    module = f"openeda_rdc_dep_{_safe(current.id)}_after_{_safe(dependency.id)}_checker"
    current_inactive = "cur_sync" if current.active_level == 0 else "!cur_sync"
    dep_inactive = "dep_sync" if dependency.active_level == 0 else "!dep_sync"
    body = "\n".join([
        f"module {module}(input logic clk, input logic cur_sync, input logic dep_sync);",
        "  // Dependency ordering: the dependent reset may be inactive only after its prerequisite is inactive.",
        f"  p_reset_dependency: assert property (@(posedge clk) ({current_inactive}) |-> ({dep_inactive}));",
        "endmodule",
    ])
    rec = FormalPropertyRecord(
        f"{current.id}_depends_on_{dependency.id}",
        "rdc_dependency",
        module,
        ("p_reset_dependency",),
        {"clk": current.clock[0], "cur_sync": current.synchronized_reset[0], "dep_sync": dependency.synchronized_reset[0]},
        current.id,
    )
    return body, rec


def generate_formal_intent_pack(
    output_dir: str | Path,
    *,
    cdc_intents: list[CDCProtocolIntent] | None = None,
    reset_intents: list[TemporalResetIntent] | None = None,
    domain_clocks: dict[str, str] | None = None,
    bind_top: str | None = None,
) -> dict:
    """Generate backend-neutral SVA checker modules from CDC/RDC temporal intent.

    This function deliberately does *not* claim proof. It generates properties,
    binding templates and a manifest that can be handed to an external formal
    frontend later. Wildcard intent that cannot be mapped to exact HDL signals is
    reported as unresolved instead of guessed.
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    cdc_intents = list(cdc_intents or [])
    reset_intents = list(reset_intents or [])
    domain_clocks = {str(k): str(v) for k, v in (domain_clocks or {}).items()}

    modules: list[str] = []
    records: list[FormalPropertyRecord] = []
    unresolved: list[str] = []

    for intent in cdc_intents:
        text, record, reason = _cdc_checker(intent, domain_clocks)
        if text and record:
            modules.append(text)
            records.append(record)
        elif reason:
            unresolved.append(reason)

    reset_by_id = {x.id: x for x in reset_intents}
    for intent in reset_intents:
        text, record, reason = _reset_checker(intent)
        if text and record:
            modules.append(text)
            records.append(record)
        elif reason:
            unresolved.append(reason)
        if record is not None:
            for dep_id in intent.depends_on:
                dep = reset_by_id.get(dep_id)
                if dep is None or len(dep.synchronized_reset) != 1 or not _exact(dep.synchronized_reset):
                    unresolved.append(f"RDC {intent.id}: dependency {dep_id!r} lacks one exact synchronized_reset expression")
                    continue
                dep_text, dep_record = _dependency_checker(intent, dep)
                modules.append(dep_text)
                records.append(dep_record)

    properties_path = out / "openeda_intent_properties.sv"
    properties_path.write_text(
        "// Generated by OpenEDA Toolkit. Property generation is not proof execution.\n\n" + "\n\n".join(modules) + ("\n" if modules else ""),
        encoding="utf-8",
    )

    bindings_path = out / "openeda_intent_bindings.sv"
    binding_lines = ["// Integration template generated by OpenEDA Toolkit.", "// Review hierarchical signal expressions before formal execution."]
    if bind_top:
        for idx, rec in enumerate(records):
            conns = ", ".join(f".{port}({expr})" for port, expr in rec.port_map.items())
            binding_lines.append(f"bind {bind_top} {rec.module} openeda_{_safe(rec.id)}_{idx}({conns});")
    else:
        binding_lines.append("// No --bind-top supplied; instantiate/bind the checker modules in your formal harness.")
    bindings_path.write_text("\n".join(binding_lines) + "\n", encoding="utf-8")

    property_count = sum(len(x.property_names) for x in records)
    manifest = {
        "schema": "openeda-formal-intent-pack-v1",
        "model": "backend-neutral SVA property generation from explicit CDC/RDC temporal intent",
        "proof_executed": False,
        "proof_status": "NOT_RUN",
        "formal_signoff_claimed": False,
        "bind_top": bind_top,
        "summary": {
            "checker_modules": len(records),
            "properties": property_count,
            "unresolved": len(unresolved),
            "cdc_intents": len(cdc_intents),
            "reset_intents": len(reset_intents),
        },
        "records": [x.to_dict() for x in records],
        "unresolved": unresolved,
        "artifacts": {
            "properties": properties_path.name,
            "bindings": bindings_path.name,
        },
    }
    manifest_path = out / "formal-intent-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    readme = out / "README.md"
    readme.write_text(
        "# OpenEDA formal intent pack\n\n"
        "This directory contains generated SVA checker modules and an optional binding template. "
        "Generation does not mean the properties were proven. Review signal mappings, compile the harness "
        "with a qualified SystemVerilog Assertions frontend, and record the external proof result separately.\n",
        encoding="utf-8",
    )
    manifest["artifacts"]["manifest"] = manifest_path.name
    manifest["artifacts"]["readme"] = readme.name
    return manifest
