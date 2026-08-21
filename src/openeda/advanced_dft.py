from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import json
import math

from .netlist import Netlist


@dataclass(frozen=True)
class ScanCompressionPlan:
    scan_chains: int
    tester_channels_in: int
    tester_channels_out: int
    decompressor: dict[str, list[int]]
    compactor: dict[str, list[int]]
    nominal_compression_ratio: float
    notes: list[str]

    def to_dict(self) -> dict:
        return {"schema": "openeda-scan-compression-v1", **asdict(self)}


def plan_scan_compression(
    scan_chains: int,
    *,
    input_channels: int = 4,
    output_channels: int = 4,
    phase_seed: int = 1,
) -> ScanCompressionPlan:
    """Create a deterministic XOR-decompressor/compactor architecture plan.

    This is an architecture/planning model, not a replacement for production EDT
    compression.  The generated masks are deterministic and useful for RTL wrappers,
    capacity studies, and test-bandwidth estimates.
    """
    if scan_chains < 1 or input_channels < 1 or output_channels < 1:
        raise ValueError("scan chains and tester channel counts must be >= 1")
    phase_seed = int(phase_seed) & 0x7FFFFFFF
    decompressor: dict[str, list[int]] = {}
    for chain in range(scan_chains):
        # Each chain is driven by two deterministic tester channels when possible.
        a = (chain + phase_seed) % input_channels
        b = (chain * 3 + phase_seed + 1) % input_channels
        taps = sorted({a, b})
        decompressor[f"chain_{chain}"] = taps
    compactor: dict[str, list[int]] = {f"out_{i}": [] for i in range(output_channels)}
    for chain in range(scan_chains):
        compactor[f"out_{chain % output_channels}"].append(chain)
        if output_channels > 1 and scan_chains > output_channels:
            compactor[f"out_{(chain * 5 + 1) % output_channels}"].append(chain)
    compactor = {k: sorted(set(v)) for k, v in compactor.items()}
    ratio = scan_chains / max(input_channels, output_channels)
    return ScanCompressionPlan(
        scan_chains=scan_chains,
        tester_channels_in=input_channels,
        tester_channels_out=output_channels,
        decompressor=decompressor,
        compactor=compactor,
        nominal_compression_ratio=ratio,
        notes=[
            "Analytical XOR compression plan; not production EDT/embedded deterministic test.",
            "X-state masking and alias-probability analysis are not modeled in this plan.",
        ],
    )


@dataclass(frozen=True)
class DiagnosisCandidate:
    fault: str
    score: float
    matching_failures: int
    unexpected_detections: int
    detected_pattern_indices: list[int]


@dataclass(frozen=True)
class FaultDiagnosisResult:
    failing_pattern_indices: list[int]
    candidates: list[DiagnosisCandidate]
    fault_count: int

    def to_dict(self) -> dict:
        return {
            "schema": "openeda-fault-diagnosis-v1",
            "failing_pattern_indices": self.failing_pattern_indices,
            "fault_count": self.fault_count,
            "candidates": [asdict(x) for x in self.candidates],
            "model": "fault-dictionary pattern-signature ranking",
        }


def diagnose_from_atpg_report(report: dict, failing_pattern_indices: list[int], *, top_n: int = 20) -> FaultDiagnosisResult:
    """Rank candidate faults from the detection dictionary stored in an ATPG report."""
    if top_n < 1:
        raise ValueError("top_n must be >= 1")
    failing = sorted(set(int(x) for x in failing_pattern_indices))
    pattern_faults: dict[int, set[str]] = {}
    all_faults: set[str] = set()
    for idx, pattern in enumerate(report.get("patterns", [])):
        detected = set(str(x) for x in pattern.get("detects", []))
        pattern_faults[idx] = detected
        all_faults.update(detected)
    fail_set = set(failing)
    candidates: list[DiagnosisCandidate] = []
    for fault in sorted(all_faults):
        det = {idx for idx, faults in pattern_faults.items() if fault in faults}
        matches = len(det & fail_set)
        unexpected = len(det - fail_set)
        missed = len(fail_set - det)
        # Reward explaining observed failures, penalize detections on passing patterns and missed failures.
        denom = max(1, matches + unexpected + missed)
        score = matches / denom
        candidates.append(DiagnosisCandidate(fault, score, matches, unexpected, sorted(det)))
    candidates.sort(key=lambda x: (-x.score, x.unexpected_detections, x.fault))
    return FaultDiagnosisResult(failing, candidates[:top_n], len(all_faults))


TAP_STATES = (
    "Test-Logic-Reset", "Run-Test/Idle", "Select-DR-Scan", "Capture-DR", "Shift-DR", "Exit1-DR",
    "Pause-DR", "Exit2-DR", "Update-DR", "Select-IR-Scan", "Capture-IR", "Shift-IR", "Exit1-IR",
    "Pause-IR", "Exit2-IR", "Update-IR",
)

_TAP_NEXT = {
    "Test-Logic-Reset": ("Run-Test/Idle", "Test-Logic-Reset"),
    "Run-Test/Idle": ("Run-Test/Idle", "Select-DR-Scan"),
    "Select-DR-Scan": ("Capture-DR", "Select-IR-Scan"),
    "Capture-DR": ("Shift-DR", "Exit1-DR"),
    "Shift-DR": ("Shift-DR", "Exit1-DR"),
    "Exit1-DR": ("Pause-DR", "Update-DR"),
    "Pause-DR": ("Pause-DR", "Exit2-DR"),
    "Exit2-DR": ("Shift-DR", "Update-DR"),
    "Update-DR": ("Run-Test/Idle", "Select-DR-Scan"),
    "Select-IR-Scan": ("Capture-IR", "Test-Logic-Reset"),
    "Capture-IR": ("Shift-IR", "Exit1-IR"),
    "Shift-IR": ("Shift-IR", "Exit1-IR"),
    "Exit1-IR": ("Pause-IR", "Update-IR"),
    "Pause-IR": ("Pause-IR", "Exit2-IR"),
    "Exit2-IR": ("Shift-IR", "Update-IR"),
    "Update-IR": ("Run-Test/Idle", "Select-DR-Scan"),
}


def tap_next_state(state: str, tms: int) -> str:
    if state not in _TAP_NEXT:
        raise ValueError(f"unknown TAP state: {state}")
    return _TAP_NEXT[state][1 if int(bool(tms)) else 0]


@dataclass(frozen=True)
class BoundaryCell:
    index: int
    port: str
    direction: str
    mode: str


@dataclass(frozen=True)
class JTAGPlan:
    ir_length: int
    instructions: dict[str, str]
    boundary_cells: list[BoundaryCell]
    boundary_length: int
    tap_states: tuple[str, ...] = TAP_STATES

    def to_dict(self) -> dict:
        return {
            "schema": "openeda-jtag-plan-v1",
            "standard": "IEEE 1149.1 architecture planning model",
            "ir_length": self.ir_length,
            "instructions": self.instructions,
            "boundary_length": self.boundary_length,
            "boundary_cells": [asdict(x) for x in self.boundary_cells],
            "tap_states": list(self.tap_states),
        }


def build_jtag_plan(netlist: Netlist, *, ir_length: int = 4, exclude_ports: set[str] | None = None) -> JTAGPlan:
    if ir_length < 2:
        raise ValueError("JTAG instruction register length must be >= 2")
    exclude = {str(x).lower() for x in (exclude_ports or set())} | {"tck", "tms", "tdi", "tdo", "trst_n"}
    cells: list[BoundaryCell] = []
    for name, port in sorted(netlist.ports.items()):
        if name.lower() in exclude:
            continue
        if port.direction == "input": mode = "capture/control"
        elif port.direction == "output": mode = "capture/update"
        else: mode = "capture/update/control"
        cells.append(BoundaryCell(len(cells), name, port.direction, mode))
    max_code = (1 << ir_length) - 1
    instructions = {
        "EXTEST": format(0, f"0{ir_length}b"),
        "SAMPLE_PRELOAD": format(1, f"0{ir_length}b"),
        "BYPASS": format(max_code, f"0{ir_length}b"),
    }
    return JTAGPlan(ir_length, instructions, cells, len(cells))


@dataclass(frozen=True)
class MemorySpec:
    name: str
    words: int
    data_width: int
    ports: int = 1

    @classmethod
    def from_dict(cls, data: dict) -> "MemorySpec":
        return cls(str(data["name"]), int(data["words"]), int(data["data_width"]), int(data.get("ports", 1)))


@dataclass(frozen=True)
class MBISTOperation:
    direction: str
    operation: str
    expected: int | None = None


@dataclass(frozen=True)
class MBISTPlan:
    algorithm: str
    memories: list[MemorySpec]
    operations: list[MBISTOperation]
    cycles_by_memory: dict[str, int]
    total_cycles: int

    def to_dict(self) -> dict:
        return {
            "schema": "openeda-mbist-plan-v1",
            "algorithm": self.algorithm,
            "memories": [asdict(x) for x in self.memories],
            "operations": [asdict(x) for x in self.operations],
            "march_elements": [
                {"direction": "any", "operations": ["write0"]},
                {"direction": "up", "operations": ["read0", "write1"]},
                {"direction": "up", "operations": ["read1", "write0"]},
                {"direction": "down", "operations": ["read0", "write1"]},
                {"direction": "down", "operations": ["read1", "write0"]},
                {"direction": "any", "operations": ["read0"]},
            ],
            "cycles_by_memory": self.cycles_by_memory,
            "total_cycles": self.total_cycles,
            "notes": ["Controller-generation planning model; memory-specific latency, repair/BIRA/BISR and macro qualification are not modeled."],
        }


def march_c_minus_plan(memories: list[MemorySpec]) -> MBISTPlan:
    if not memories:
        raise ValueError("at least one memory is required")
    for mem in memories:
        if mem.words < 1 or mem.data_width < 1:
            raise ValueError(f"invalid memory geometry for {mem.name}")
    # March C- elements: {⇕(w0); ⇑(r0,w1); ⇑(r1,w0); ⇓(r0,w1); ⇓(r1,w0); ⇕(r0)}.
    # The flat list retains sub-operation order; paired operations execute on the same address.
    ops = [
        MBISTOperation("any", "write0"),
        MBISTOperation("up", "read0", 0), MBISTOperation("up", "write1"),
        MBISTOperation("up", "read1", 1), MBISTOperation("up", "write0"),
        MBISTOperation("down", "read0", 0), MBISTOperation("down", "write1"),
        MBISTOperation("down", "read1", 1), MBISTOperation("down", "write0"),
        MBISTOperation("any", "read0", 0),
    ]
    # Each operation visits every word once.  Width is parallel for a conventional word-wide BIST port.
    cycles = {mem.name: mem.words * len(ops) for mem in memories}
    return MBISTPlan("March C-", memories, ops, cycles, sum(cycles.values()))


def march_c_minus_reference(words: int) -> list[tuple[int, str, int | None]]:
    """Return the exact March C- address/sub-operation sequence for a small reference memory.

    This helper is primarily useful for validation/tests. It preserves read/write pairs on
    the same address rather than treating each sub-operation as a whole-array sweep.
    """
    if words < 1:
        raise ValueError("words must be >= 1")
    seq: list[tuple[int, str, int | None]] = []
    for addr in range(words): seq.append((addr, "write0", None))
    for addr in range(words): seq.extend([(addr, "read0", 0), (addr, "write1", None)])
    for addr in range(words): seq.extend([(addr, "read1", 1), (addr, "write0", None)])
    for addr in reversed(range(words)): seq.extend([(addr, "read0", 0), (addr, "write1", None)])
    for addr in reversed(range(words)): seq.extend([(addr, "read1", 1), (addr, "write0", None)])
    for addr in range(words): seq.append((addr, "read0", 0))
    return seq


def load_memory_specs(path: str | Path) -> list[MemorySpec]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    raw = data.get("memories", data)
    if not isinstance(raw, list):
        raise ValueError("memory spec JSON must contain a memories list")
    return [MemorySpec.from_dict(x) for x in raw]


def write_scan_compression_sv(plan: ScanCompressionPlan, path: str | Path, *, module_name: str = "openeda_scan_codec") -> Path:
    """Emit a combinational XOR scan decompressor/compactor codec."""
    if not module_name.replace("_", "a").isalnum():
        raise ValueError("module_name must be a simple SystemVerilog identifier")
    ni, no, nc = plan.tester_channels_in, plan.tester_channels_out, plan.scan_chains
    lines=[
        "// Generated by OpenEDA Toolkit. Analytical XOR scan-compression codec.",
        "// Not X-tolerant production EDT; qualify aliasing/X-masking before silicon use.",
        f"module {module_name}(",
        f"  input  logic [{ni-1}:0] tester_in,",
        f"  input  logic [{nc-1}:0] scan_out_from_chains,",
        f"  output logic [{nc-1}:0] scan_in_to_chains,",
        f"  output logic [{no-1}:0] tester_out",
        ");",
    ]
    for chain in range(nc):
        taps=plan.decompressor[f"chain_{chain}"]
        expr=" ^ ".join(f"tester_in[{x}]" for x in taps) or "1'b0"
        lines.append(f"  assign scan_in_to_chains[{chain}] = {expr};")
    for out_idx in range(no):
        chains=plan.compactor[f"out_{out_idx}"]
        expr=" ^ ".join(f"scan_out_from_chains[{x}]" for x in chains) or "1'b0"
        lines.append(f"  assign tester_out[{out_idx}] = {expr};")
    lines += ["endmodule", ""]
    out=Path(path); out.parent.mkdir(parents=True,exist_ok=True); out.write_text("\n".join(lines),encoding="utf-8"); return out


def write_jtag_tap_sv(plan: JTAGPlan, path: str | Path, *, module_name: str = "openeda_jtag_tap") -> Path:
    """Emit a synthesizable IEEE-1149.1-style TAP/boundary-register integration core.

    The core implements the standard TAP state machine plus an instruction and
    boundary shift register. Board/package-specific boundary-cell insertion and
    BSDL generation remain integration tasks.
    """
    if not module_name.replace("_", "a").isalnum():
        raise ValueError("module_name must be a simple SystemVerilog identifier")
    n=max(1,plan.boundary_length); ir=plan.ir_length
    states={name:i for i,name in enumerate(TAP_STATES)}
    enum_lines=",\n".join(f"    ST_{name.upper().replace('-','_').replace('/','_')} = 4'd{i}" for name,i in states.items())
    def st(name): return "ST_"+name.upper().replace('-','_').replace('/','_')
    case_lines=[]
    for state,(zero,one) in _TAP_NEXT.items():
        case_lines.append(f"      {st(state)}: next_state = tms ? {st(one)} : {st(zero)};")
    bypass_code=plan.instructions["BYPASS"]
    extest_code=plan.instructions["EXTEST"]
    sample_code=plan.instructions["SAMPLE_PRELOAD"]
    boundary_select=f"(ir_latched == {ir}'b{extest_code} || ir_latched == {ir}'b{sample_code})"
    ir_capture = "2'b01" if ir == 2 else f"{{{ir-2}'b0, 2'b01}}"
    dr_shift_expr = "tdi" if n == 1 else f"{{tdi, dr_shift[{n-1}:1]}}"
    lines=[
        "// Generated by OpenEDA Toolkit. IEEE 1149.1 TAP/boundary-register core.",
        f"module {module_name}(",
        "  input logic tck, tms, tdi, trst_n,",
        "  output logic tdo,",
        f"  input logic [{n-1}:0] boundary_capture,",
        f"  output logic [{n-1}:0] boundary_update",
        ");",
        "  typedef enum logic [3:0] {", enum_lines, "  } tap_state_t;",
        f"  tap_state_t state, next_state; logic [{ir-1}:0] ir_shift, ir_latched;",
        f"  logic [{n-1}:0] dr_shift; logic bypass_shift;",
        "  always_comb begin", "    unique case (state)", *case_lines,
        f"      default: next_state = {st('Test-Logic-Reset')};", "    endcase", "  end",
        "  always_ff @(posedge tck or negedge trst_n) begin",
        f"    if (!trst_n) begin state <= {st('Test-Logic-Reset')}; ir_latched <= {ir}'b{bypass_code}; ir_shift <= '0; dr_shift <= '0; boundary_update <= '0; bypass_shift <= 1'b0; end",
        "    else begin",
        "      state <= next_state;",
        f"      if (state == {st('Capture-IR')}) ir_shift <= {ir_capture};",
        f"      else if (state == {st('Shift-IR')}) ir_shift <= {{tdi, ir_shift[{ir-1}:1]}};",
        f"      if (state == {st('Update-IR')}) ir_latched <= ir_shift;",
        f"      if (state == {st('Capture-DR')}) begin",
        f"        if ({boundary_select}) dr_shift <= boundary_capture; else bypass_shift <= 1'b0;",
        "      end",
        f"      else if (state == {st('Shift-DR')}) begin",
        f"        if ({boundary_select}) dr_shift <= {dr_shift_expr}; else bypass_shift <= tdi;",
        "      end",
        f"      if (state == {st('Update-DR')} && {boundary_select}) boundary_update <= dr_shift;",
        "    end", "  end",
        "  always_comb begin",
        "    tdo = 1'b0;",
        f"    if (state == {st('Shift-IR')}) tdo = ir_shift[0];",
        f"    else if (state == {st('Shift-DR')}) tdo = {boundary_select} ? dr_shift[0] : bypass_shift;",
        "  end", "endmodule", "",
    ]
    out=Path(path); out.parent.mkdir(parents=True,exist_ok=True); out.write_text("\n".join(lines),encoding="utf-8"); return out


def write_mbist_controller_skeleton(mem: MemorySpec, path: str | Path, *, module_name: str | None = None) -> Path:
    """Emit a March-C- controller skeleton for a word-wide, one-cycle memory interface.

    The generated module is intentionally a starting point. Real SRAM macros need
    explicit read latency, enables, byte-write masks, clock polarity and BIRA/BISR
    policy before this controller can be used in silicon.
    """
    module_name=module_name or f"openeda_mbist_{mem.name}"
    if not module_name.replace("_", "a").isalnum(): raise ValueError("invalid module name")
    aw=max(1,math.ceil(math.log2(mem.words)))
    dw=mem.data_width
    lines=[
        "// Generated by OpenEDA Toolkit: March C- MBIST controller skeleton.",
        "// Assumes a word-wide single-cycle read interface. Adapt to the target SRAM macro.",
        "// Paired March operations execute on the same address before address advance.",
        f"module {module_name}(input logic clk, rst_n, start, output logic busy, done, fail,",
        f"  output logic mem_en, mem_we, output logic [{aw-1}:0] mem_addr, output logic [{dw-1}:0] mem_wdata,",
        f"  input logic [{dw-1}:0] mem_rdata);",
        f"  localparam int WORDS={mem.words}; localparam int OPS=10;",
        f"  logic [{aw-1}:0] addr; logic [3:0] op;",
        "  always_comb begin",
        "    mem_en=busy; mem_we=1'b0; mem_wdata='0;",
        "    unique case(op)",
        "      0,2,4,6,8: begin mem_we=1'b1; mem_wdata = (op==2 || op==6) ? '1 : '0; end",
        "      default: begin mem_we=1'b0; mem_wdata='0; end",
        "    endcase",
        "    mem_addr=addr;",
        "  end",
        "  always_ff @(posedge clk or negedge rst_n) begin",
        "    if(!rst_n) begin busy<=0; done<=0; fail<=0; addr<='0; op<=0; end",
        "    else begin done<=0;",
        "      if(start && !busy) begin busy<=1; fail<=0; addr<='0; op<=0; end",
        "      else if(busy) begin",
        "        if(!mem_we) begin",
        "          if((op==1 || op==5 || op==9) && mem_rdata !== '0) fail<=1;",
        "          if((op==3 || op==7) && mem_rdata !== '1) fail<=1;",
        "        end",
        "        unique case(op)",
        "          0: if(addr==WORDS-1) begin op<=1; addr<='0; end else addr<=addr+1'b1;",
        "          1,3,5,7: op<=op+1'b1; // paired write stays on the same address",
        "          2: if(addr==WORDS-1) begin op<=3; addr<='0; end else begin op<=1; addr<=addr+1'b1; end",
        "          4: if(addr==WORDS-1) begin op<=5; addr<=WORDS-1; end else begin op<=3; addr<=addr+1'b1; end",
        "          6: if(addr==0) begin op<=7; addr<=WORDS-1; end else begin op<=5; addr<=addr-1'b1; end",
        "          8: if(addr==0) begin op<=9; addr<='0; end else begin op<=7; addr<=addr-1'b1; end",
        "          9: if(addr==WORDS-1) begin busy<=0; done<=1; end else addr<=addr+1'b1;",
        "          default: begin busy<=0; fail<=1; end",
        "        endcase",
        "      end",
        "    end",
        "  end", "endmodule", "",
    ]
    out=Path(path); out.parent.mkdir(parents=True,exist_ok=True); out.write_text("\n".join(lines),encoding="utf-8"); return out


# Common primitive-polynomial tap sets used for deterministic LBIST planning.
# Tap positions are one-based polynomial exponents, including the register width.
_DEFAULT_LFSR_TAPS: dict[int, tuple[int, ...]] = {
    4: (4, 3),
    8: (8, 6, 5, 4),
    16: (16, 14, 13, 11),
    32: (32, 22, 2, 1),
}


def _lbist_taps(width: int, taps: list[int] | tuple[int, ...] | None) -> tuple[tuple[int, ...], bool]:
    if width < 2:
        raise ValueError("LBIST register width must be >= 2")
    if taps is None:
        if width in _DEFAULT_LFSR_TAPS:
            return _DEFAULT_LFSR_TAPS[width], True
        return (width, max(1, width - 1)), False
    result = tuple(sorted(set(int(x) for x in taps), reverse=True))
    if not result or result[0] != width:
        raise ValueError("LBIST taps must include the register width")
    if min(result) < 1 or max(result) > width:
        raise ValueError("LBIST tap positions must be in [1, width]")
    return result, False


@dataclass(frozen=True)
class LBISTPlan:
    scan_chains: int
    patterns: int
    scan_length: int
    capture_cycles: int
    prpg_width: int
    misr_width: int
    prpg_taps: tuple[int, ...]
    misr_taps: tuple[int, ...]
    prpg_seed: int
    misr_seed: int
    primitive_prpg_default: bool
    primitive_misr_default: bool
    alias_probability_upper_bound: float
    estimated_shift_cycles: int
    estimated_capture_cycles: int
    estimated_total_cycles: int

    def to_dict(self) -> dict:
        return {
            "schema": "openeda-lbist-plan-v1",
            "schema_revision": 2,
            "scan_chains": self.scan_chains,
            "patterns": self.patterns,
            "scan_length": self.scan_length,
            "capture_cycles": self.capture_cycles,
            "prpg": {
                "width": self.prpg_width,
                "taps": list(self.prpg_taps),
                "seed": self.prpg_seed,
                "known_primitive_default": self.primitive_prpg_default,
            },
            "misr": {
                "width": self.misr_width,
                "taps": list(self.misr_taps),
                "seed": self.misr_seed,
                "known_primitive_default": self.primitive_misr_default,
            },
            "alias_probability_upper_bound": self.alias_probability_upper_bound,
            "estimated_shift_cycles": self.estimated_shift_cycles,
            "estimated_capture_cycles": self.estimated_capture_cycles,
            "estimated_total_cycles": self.estimated_total_cycles,
            "schedule": {
                "per_pattern_shift_cycles": self.scan_length,
                "per_pattern_capture_cycles": self.capture_cycles,
                "per_pattern_total_cycles": self.scan_length + self.capture_cycles,
            },
            "notes": [
                "Deterministic PRPG/MISR LBIST architecture model; not production ATPG-equivalent LBIST qualification.",
                "Alias estimate assumes random independent error signatures and ideal MISR behavior.",
                "The cycle estimate models scan shifting plus explicit capture cycles per pattern.",
                "X-bounding/masking, at-speed launch/capture clock implementation, test points, power limits, and achieved fault coverage require design-specific analysis.",
            ],
        }


def plan_lbist(
    scan_chains: int,
    *,
    patterns: int = 1024,
    scan_length: int = 1,
    capture_cycles: int = 1,
    prpg_width: int = 16,
    misr_width: int = 16,
    prpg_taps: list[int] | tuple[int, ...] | None = None,
    misr_taps: list[int] | tuple[int, ...] | None = None,
    prpg_seed: int = 1,
    misr_seed: int = 0,
) -> LBISTPlan:
    """Build a deterministic logic-BIST PRPG/MISR architecture and cycle plan."""
    if scan_chains < 1:
        raise ValueError("scan_chains must be >= 1")
    if patterns < 1:
        raise ValueError("patterns must be >= 1")
    if scan_length < 1:
        raise ValueError("scan_length must be >= 1")
    if capture_cycles < 1:
        raise ValueError("capture_cycles must be >= 1")
    ptaps, pprimitive = _lbist_taps(prpg_width, prpg_taps)
    mtaps, mprimitive = _lbist_taps(misr_width, misr_taps)
    pmask = (1 << prpg_width) - 1
    mmask = (1 << misr_width) - 1
    prpg_seed = int(prpg_seed) & pmask
    misr_seed = int(misr_seed) & mmask
    if prpg_seed == 0:
        raise ValueError("PRPG seed must be non-zero for an XOR-feedback LFSR")
    alias = 2.0 ** (-misr_width)
    shift_cycles = int(patterns) * int(scan_length)
    capture_total = int(patterns) * int(capture_cycles)
    return LBISTPlan(
        scan_chains=int(scan_chains), patterns=int(patterns), scan_length=int(scan_length), capture_cycles=int(capture_cycles),
        prpg_width=int(prpg_width), misr_width=int(misr_width),
        prpg_taps=ptaps, misr_taps=mtaps, prpg_seed=prpg_seed, misr_seed=misr_seed,
        primitive_prpg_default=pprimitive, primitive_misr_default=mprimitive,
        alias_probability_upper_bound=alias, estimated_shift_cycles=shift_cycles,
        estimated_capture_cycles=capture_total, estimated_total_cycles=shift_cycles + capture_total,
    )


def _sv_xor_for_taps(signal: str, width: int, taps: tuple[int, ...]) -> str:
    # Polynomial exponent k maps to state bit k-1 in the one-based tap notation.
    return " ^ ".join(f"{signal}[{k-1}]" for k in taps) or "1'b0"


def write_lbist_wrapper_sv(plan: LBISTPlan, path: str | Path, *, module_name: str = "openeda_lbist") -> Path:
    """Emit a synthesizable PRPG/MISR LBIST scan/capture sequencer skeleton.

    The generated controller separates scan shifting from capture windows using
    ``scan_enable`` and ``capture_enable``.  Clock generation/gating, X-bounding,
    scan insertion and at-speed launch/capture remain integration responsibilities.
    """
    if not module_name.replace("_", "a").isalnum():
        raise ValueError("module_name must be a simple SystemVerilog identifier")
    nc, pw, mw = plan.scan_chains, plan.prpg_width, plan.misr_width
    pcw = max(1, math.ceil(math.log2(plan.patterns + 1)))
    scw = max(1, math.ceil(math.log2(plan.scan_length + 1)))
    ccw = max(1, math.ceil(math.log2(plan.capture_cycles + 1)))
    pfeedback = _sv_xor_for_taps("prpg", pw, plan.prpg_taps)
    mfeedback = _sv_xor_for_taps("misr", mw, plan.misr_taps)
    prpg_shift = f"{{prpg[{pw-2}:0], prpg_feedback}}"
    misr_shift = f"{{misr[{mw-2}:0], misr_feedback}}"
    lines = [
        "// Generated by OpenEDA Toolkit: deterministic PRPG/MISR LBIST wrapper.",
        "// Architecture skeleton only: qualify X-handling, capture clocks, power and coverage before silicon use.",
        f"module {module_name}(",
        "  input  logic clk, rst_n, start,",
        f"  input  logic [{nc-1}:0] scan_out_from_chains,",
        "  output logic busy, done, scan_enable, capture_enable,",
        f"  output logic [{nc-1}:0] scan_in_to_chains,",
        f"  output logic [{mw-1}:0] signature,",
        f"  output logic [{pw-1}:0] prpg_state",
        ");",
        f"  localparam int PATTERNS = {plan.patterns};",
        f"  localparam int SCAN_LENGTH = {plan.scan_length};",
        f"  localparam int CAPTURE_CYCLES = {plan.capture_cycles};",
        "  typedef enum logic [1:0] {IDLE, SHIFT, CAPTURE} state_t;",
        "  state_t state;",
        f"  logic [{pw-1}:0] prpg, prpg_next;",
        f"  logic [{mw-1}:0] misr, misr_next;",
        f"  logic [{pcw-1}:0] pattern_count;",
        f"  logic [{scw-1}:0] shift_count;",
        f"  logic [{ccw-1}:0] capture_count;",
        "  logic prpg_feedback, misr_feedback;",
        f"  assign prpg_feedback = {pfeedback};",
        f"  assign misr_feedback = {mfeedback};",
        "  always_comb begin",
        f"    prpg_next = {prpg_shift};",
        f"    misr_next = {misr_shift};",
    ]
    for chain in range(nc):
        lines.append(f"    misr_next[{chain % mw}] = misr_next[{chain % mw}] ^ scan_out_from_chains[{chain}];")
    lines += ["  end"]
    for chain in range(nc):
        a = chain % pw
        b = (chain * 5 + 1) % pw
        expr = f"prpg[{a}]" if a == b else f"prpg[{a}] ^ prpg[{b}]"
        lines.append(f"  assign scan_in_to_chains[{chain}] = {expr};")
    lines += [
        "  assign scan_enable = busy && (state == SHIFT);",
        "  assign capture_enable = busy && (state == CAPTURE);",
        "  assign signature = misr;",
        "  assign prpg_state = prpg;",
        "  always_ff @(posedge clk or negedge rst_n) begin",
        "    if (!rst_n) begin",
        f"      prpg <= {pw}'h{plan.prpg_seed:x};",
        f"      misr <= {mw}'h{plan.misr_seed:x};",
        "      pattern_count <= '0; shift_count <= '0; capture_count <= '0;",
        "      state <= IDLE; busy <= 1'b0; done <= 1'b0;",
        "    end else begin",
        "      done <= 1'b0;",
        "      case (state)",
        "        IDLE: begin",
        "          busy <= 1'b0;",
        "          if (start) begin",
        f"            prpg <= {pw}'h{plan.prpg_seed:x};",
        f"            misr <= {mw}'h{plan.misr_seed:x};",
        "            pattern_count <= '0; shift_count <= '0; capture_count <= '0;",
        "            busy <= 1'b1; state <= SHIFT;",
        "          end",
        "        end",
        "        SHIFT: begin",
        "          busy <= 1'b1; prpg <= prpg_next; misr <= misr_next;",
        "          if (shift_count == SCAN_LENGTH-1) begin",
        "            shift_count <= '0; capture_count <= '0; state <= CAPTURE;",
        "          end else shift_count <= shift_count + 1'b1;",
        "        end",
        "        CAPTURE: begin",
        "          busy <= 1'b1;",
        "          if (capture_count == CAPTURE_CYCLES-1) begin",
        "            capture_count <= '0;",
        "            if (pattern_count == PATTERNS-1) begin",
        "              busy <= 1'b0; done <= 1'b1; state <= IDLE;",
        "            end else begin",
        "              pattern_count <= pattern_count + 1'b1; state <= SHIFT;",
        "            end",
        "          end else capture_count <= capture_count + 1'b1;",
        "        end",
        "        default: state <= IDLE;",
        "      endcase",
        "    end",
        "  end",
        "endmodule",
        "",
    ]
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return out
