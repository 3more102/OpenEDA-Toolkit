from __future__ import annotations

from pathlib import Path
import shutil
from .tools import run_command


def run_iverilog(sources: list[str], *, top: str | None = None, testbench: str | None = None, out_dir: str = "build/sim", run: bool = True) -> dict:
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    exe = shutil.which("iverilog")
    if not exe:
        return {"backend": "iverilog", "success": False, "skipped": True, "reason": "iverilog executable not found"}
    files = list(sources) + ([testbench] if testbench else [])
    image = out / "sim.vvp"
    argv = [exe, "-g2012"] + (["-s", top] if top else []) + ["-o", str(image), *files]
    compile_result = run_command(argv)
    result = {"backend": "iverilog", "compile": compile_result, "success": compile_result["returncode"] == 0, "image": str(image)}
    if result["success"] and run:
        vvp = shutil.which("vvp")
        if vvp:
            sim_result = run_command([vvp, str(image)])
            result["run"] = sim_result
            result["success"] = sim_result["returncode"] == 0
    return result


def run_verilator_lint(sources: list[str], *, top: str | None = None) -> dict:
    exe = shutil.which("verilator")
    if not exe:
        return {"backend": "verilator", "success": False, "skipped": True, "reason": "verilator executable not found"}
    argv = [exe, "--lint-only", "-Wall", *sources] + (["--top-module", top] if top else [])
    cmd = run_command(argv)
    return {"backend": "verilator", "command": cmd, "success": cmd["returncode"] == 0}
