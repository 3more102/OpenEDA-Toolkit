from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from threading import current_thread
from time import perf_counter
import json
import shutil

from .errors import FlowDependencyError, ToolUnavailableError

PathProvider = Callable[["FlowContext"], Iterable[str | Path]]
ConfigProvider = Callable[["FlowContext"], Any]
StageRunner = Callable[["FlowContext"], Mapping[str, Any] | None]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_file(path: Path) -> str:
    h = sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _json_digest(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return sha256(raw).hexdigest()


def _normalize_paths(ctx: "FlowContext", provider: PathProvider | None) -> list[Path]:
    if provider is None:
        return []
    result: list[Path] = []
    for value in provider(ctx):
        p = Path(value)
        if not p.is_absolute():
            p = (ctx.root / p).resolve()
        result.append(p)
    return result


def _hash_paths(paths: Iterable[Path]) -> dict[str, str | None]:
    result: dict[str, str | None] = {}
    for p in sorted(paths, key=lambda x: str(x)):
        result[str(p)] = _sha256_file(p) if p.is_file() else None
    return result


@dataclass
class FlowContext:
    config: dict[str, Any]
    config_path: Path
    root: Path
    build_dir: Path
    shared: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class StageSpec:
    name: str
    runner: StageRunner
    dependencies: tuple[str, ...] = ()
    inputs: PathProvider | None = None
    outputs: PathProvider | None = None
    config: ConfigProvider | None = None
    tool_requirements: tuple[str, ...] = ()
    required: bool = True
    cache_version: str = "1"
    resource_group: str | None = None


@dataclass
class StageExecution:
    name: str
    status: str
    cache_key: str | None = None
    cache_hit: bool = False
    result: dict[str, Any] = field(default_factory=dict)
    reason: str | None = None
    started_utc: str | None = None
    completed_utc: str | None = None
    duration_ms: float | None = None
    worker: str | None = None

    @property
    def success(self) -> bool:
        return self.status in {"passed", "cached", "skipped"}

    def to_dict(self) -> dict[str, Any]:
        data = {
            "name": self.name,
            "status": self.status,
            "success": self.success,
            "cache_hit": self.cache_hit,
            "cache_key": self.cache_key,
            "result": self.result,
        }
        if self.reason:
            data["reason"] = self.reason
        if self.started_utc is not None:
            data["started_utc"] = self.started_utc
        if self.completed_utc is not None:
            data["completed_utc"] = self.completed_utc
        if self.duration_ms is not None:
            data["duration_ms"] = self.duration_ms
        if self.worker is not None:
            data["worker"] = self.worker
        return data


class FlowEngine:
    """Deterministic dependency-aware stage executor with content-addressed resume.

    The engine is intentionally backend-agnostic.  A stage declares its file
    inputs/outputs, configuration slice and dependencies.  The cache key folds
    all of those together, including dependency cache keys, so a changed
    upstream input invalidates downstream stages deterministically.
    """

    STATE_SCHEMA = "openeda-flow-state-v1"

    def __init__(self, context: FlowContext, stages: Iterable[StageSpec], state_path: str | Path | None = None):
        self.context = context
        self._stages = {s.name: s for s in stages}
        if not self._stages:
            raise FlowDependencyError("flow has no stages")
        self.state_path = Path(state_path) if state_path else context.build_dir / "flow_state.json"
        if not self.state_path.is_absolute():
            self.state_path = (context.root / self.state_path).resolve()
        self._order = self._topological_order()
        self._state = self._load_state()

    @property
    def stage_names(self) -> list[str]:
        return list(self._order)

    def _topological_order(self) -> list[str]:
        for stage in self._stages.values():
            missing = [d for d in stage.dependencies if d not in self._stages]
            if missing:
                raise FlowDependencyError(f"stage '{stage.name}' depends on unknown stage(s): {', '.join(missing)}")
        temporary: set[str] = set()
        permanent: set[str] = set()
        order: list[str] = []

        def visit(name: str) -> None:
            if name in permanent:
                return
            if name in temporary:
                raise FlowDependencyError(f"cycle detected at stage '{name}'")
            temporary.add(name)
            for dep in self._stages[name].dependencies:
                visit(dep)
            temporary.remove(name)
            permanent.add(name)
            order.append(name)

        for name in self._stages:
            visit(name)
        return order

    def _load_state(self) -> dict[str, Any]:
        if not self.state_path.exists():
            return {"schema": self.STATE_SCHEMA, "stages": {}}
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"schema": self.STATE_SCHEMA, "stages": {}}
        if data.get("schema") != self.STATE_SCHEMA or not isinstance(data.get("stages"), dict):
            return {"schema": self.STATE_SCHEMA, "stages": {}}
        return data

    def _save_state(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self._state["schema"] = self.STATE_SCHEMA
        self._state["updated_utc"] = _utc_now()
        tmp = self.state_path.with_suffix(self.state_path.suffix + ".tmp")
        tmp.write_text(json.dumps(self._state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        tmp.replace(self.state_path)

    def _config_value(self, stage: StageSpec) -> Any:
        return stage.config(self.context) if stage.config else self.context.config.get(stage.name)

    def _config_digest(self, stage: StageSpec) -> str:
        return _json_digest(self._config_value(stage))

    def _cache_key(self, stage: StageSpec, dependency_keys_override: Mapping[str, str | None] | None = None) -> tuple[str, dict[str, str | None], dict[str, str | None]]:
        input_hashes = _hash_paths(_normalize_paths(self.context, stage.inputs))
        dependency_keys = dict(dependency_keys_override) if dependency_keys_override is not None else {
            dep: self._state.get("stages", {}).get(dep, {}).get("cache_key") for dep in stage.dependencies
        }
        payload = {
            "stage": stage.name,
            "cache_version": stage.cache_version,
            "config": self._config_value(stage),
            "inputs": input_hashes,
            "dependencies": dependency_keys,
            "tools": list(stage.tool_requirements),
        }
        return _json_digest(payload), input_hashes, dependency_keys

    def _outputs_match(self, stage: StageSpec, prior: Mapping[str, Any]) -> bool:
        expected = prior.get("output_sha256", {})
        current = _hash_paths(_normalize_paths(self.context, stage.outputs))
        if set(current) != set(expected):
            return False
        if any(v is None for v in current.values()):
            return False
        return current == expected

    def _prior_valid(self, stage: StageSpec, cache_key: str) -> bool:
        prior = self._state.get("stages", {}).get(stage.name)
        if not isinstance(prior, dict):
            return False
        if prior.get("status") != "passed" or prior.get("cache_key") != cache_key:
            return False
        return self._outputs_match(stage, prior)

    def _cache_reason(
        self,
        stage: StageSpec,
        cache_key: str,
        input_hashes: Mapping[str, str | None],
        dependency_keys: Mapping[str, str | None],
    ) -> tuple[str, dict[str, Any]]:
        prior = self._state.get("stages", {}).get(stage.name)
        details: dict[str, Any] = {}
        if not isinstance(prior, dict):
            return "no prior stage state", details
        if prior.get("status") != "passed":
            return f"prior stage status is {prior.get('status', 'unknown')}", details

        prior_inputs = prior.get("input_sha256") if isinstance(prior.get("input_sha256"), dict) else {}
        current_inputs = dict(input_hashes)
        if prior_inputs != current_inputs:
            before, after = set(prior_inputs), set(current_inputs)
            changed = sorted(k for k in before & after if prior_inputs.get(k) != current_inputs.get(k))
            details["input_changes"] = {
                "added": sorted(after - before),
                "removed": sorted(before - after),
                "changed": changed,
            }
            return "declared input content changed", details

        prior_dependencies = prior.get("dependency_cache_keys") if isinstance(prior.get("dependency_cache_keys"), dict) else {}
        if prior_dependencies != dict(dependency_keys):
            changed = sorted(
                name for name in set(prior_dependencies) | set(dependency_keys)
                if prior_dependencies.get(name) != dependency_keys.get(name)
            )
            details["dependency_changes"] = changed
            return "upstream dependency cache key changed", details

        config_digest = self._config_digest(stage)
        if prior.get("config_sha256") is not None and prior.get("config_sha256") != config_digest:
            return "stage configuration changed", details
        if prior.get("cache_version") is not None and prior.get("cache_version") != stage.cache_version:
            return "stage cache version changed", details
        prior_tools = prior.get("tool_requirements")
        if isinstance(prior_tools, list) and prior_tools != list(stage.tool_requirements):
            return "stage tool requirements changed", details
        if prior.get("cache_key") != cache_key:
            return "cache key changed (legacy state or unclassified stage metadata change)", details
        if not self._outputs_match(stage, prior):
            expected = prior.get("output_sha256", {}) if isinstance(prior.get("output_sha256"), dict) else {}
            current = _hash_paths(_normalize_paths(self.context, stage.outputs))
            details["expected_outputs"] = expected
            details["current_outputs"] = current
            return "declared output is missing or its content changed", details
        return "valid cache entry and declared outputs match", details

    def _selection(self, from_stage: str | None, to_stage: str | None) -> set[str]:
        if from_stage and from_stage not in self._stages:
            raise FlowDependencyError(f"unknown --from stage '{from_stage}'")
        if to_stage and to_stage not in self._stages:
            raise FlowDependencyError(f"unknown --to stage '{to_stage}'")
        start = self._order.index(from_stage) if from_stage else 0
        stop = self._order.index(to_stage) if to_stage else len(self._order) - 1
        if start > stop:
            raise FlowDependencyError("--from stage occurs after --to stage")
        return set(self._order[start : stop + 1])

    def plan(self, *, resume: bool = True, force: bool = False, from_stage: str | None = None, to_stage: str | None = None) -> list[dict[str, Any]]:
        selected = self._selection(from_stage, to_stage)
        plan: list[dict[str, Any]] = []
        planned_keys: dict[str, str] = {}
        for name in self._order:
            stage = self._stages[name]
            dependency_keys = {dep: planned_keys[dep] for dep in stage.dependencies}
            cache_key, input_hashes, _ = self._cache_key(stage, dependency_keys)
            planned_keys[name] = cache_key
            in_range = name in selected
            cache_reason, details = self._cache_reason(stage, cache_key, input_hashes, dependency_keys)
            cached = cache_reason == "valid cache entry and declared outputs match"
            action = "outside-range"
            reason = "outside selected stage range"
            if in_range:
                if force:
                    action, reason = "run", "forced by user"
                elif not resume:
                    action, reason = "run", "resume disabled"
                elif cached:
                    action, reason = "cached", cache_reason
                else:
                    action, reason = "run", cache_reason
            row = {
                "stage": name, "action": action, "reason": reason,
                "cache_key": cache_key, "dependencies": list(stage.dependencies),
                "resource_group": stage.resource_group,
            }
            if details:
                row["details"] = details
            plan.append(row)
        return plan

    def explain(self, *, resume: bool = True, force: bool = False, from_stage: str | None = None, to_stage: str | None = None) -> dict[str, Any]:
        plan = self.plan(resume=resume, force=force, from_stage=from_stage, to_stage=to_stage)
        return {
            "schema": "openeda-flow-explain-v1",
            "state_path": str(self.state_path),
            "stages": plan,
            "summary": {
                "run": sum(row["action"] == "run" for row in plan),
                "cached": sum(row["action"] == "cached" for row in plan),
                "outside_range": sum(row["action"] == "outside-range" for row in plan),
            },
        }

    def run_parallel(
        self, *, resume: bool = True, force: bool = False,
        from_stage: str | None = None, to_stage: str | None = None,
        max_workers: int = 2, resource_limits: Mapping[str, int] | None = None,
    ) -> dict[str, Any]:
        """Execute independent DAG stages concurrently without changing cache semantics.

        State-file writes are serialized in the scheduler thread.  Stage runners may
        execute concurrently only after all declared dependencies are valid.  Optional
        stage failures remain visible but do not fail the overall flow.
        """
        if int(max_workers) < 1:
            raise ValueError("max_workers must be >= 1")
        limits = {str(k): int(v) for k, v in dict(resource_limits or {}).items()}
        if any(v < 1 for v in limits.values()):
            raise ValueError("resource limits must be >= 1")
        if int(max_workers) == 1:
            report = self.run(resume=resume, force=force, from_stage=from_stage, to_stage=to_stage)
            report["scheduler"] = {
                "mode": "serial", "max_workers": 1, "resource_limits": limits,
                "max_parallel_observed": 1 if report.get("stages") else 0,
            }
            report["timeline"] = [
                {k: row[k] for k in ("name", "status", "started_utc", "completed_utc", "duration_ms", "worker") if k in row}
                for row in report.get("stages", [])
            ]
            return report

        selected = self._selection(from_stage, to_stage)
        executions: dict[str, StageExecution] = {}
        pending: set[str] = set(self._order)
        running: dict[Any, tuple[str, str | None]] = {}
        active_groups: dict[str, int] = {}
        max_parallel_observed = 0
        required_failure_seen = False

        # Outside-range stages behave exactly like serial execution: a valid prior
        # cache may satisfy a dependency; otherwise the stage is visibly skipped.
        for name in list(self._order):
            if name in selected:
                continue
            stage = self._stages[name]
            cache_key, _, _ = self._cache_key(stage)
            if self._prior_valid(stage, cache_key):
                executions[name] = StageExecution(
                    name, "cached", cache_key, True,
                    dict(self._state["stages"][name].get("result", {})),
                )
            else:
                executions[name] = StageExecution(
                    name, "skipped", cache_key, False, {},
                    "outside selected stage range",
                )
            pending.discard(name)

        def dependency_state(name: str) -> tuple[bool, str | None]:
            stage = self._stages[name]
            for dep in stage.dependencies:
                dep_exec = executions.get(dep)
                if dep_exec is not None:
                    dep_stage = self._stages[dep]
                    if dep_exec.status in {"passed", "cached"}:
                        continue
                    if not dep_stage.required and dep_exec.status in {"failed", "unavailable"}:
                        continue
                    if dep_exec.status == "skipped":
                        dep_stage = self._stages[dep]
                        dep_key, _, _ = self._cache_key(dep_stage)
                        if self._prior_valid(dep_stage, dep_key):
                            continue
                    return False, dep
                # Dependency may still be pending/running.
                if dep in pending or any(row[0] == dep for row in running.values()):
                    return False, None
                dep_stage = self._stages[dep]
                dep_key, _, _ = self._cache_key(dep_stage)
                if not self._prior_valid(dep_stage, dep_key):
                    return False, dep
            return True, None

        def execute_body(
            name: str, stage: StageSpec, cache_key: str,
            input_hashes: Mapping[str, str | None],
            dependency_keys: Mapping[str, str | None],
        ) -> tuple[StageExecution, dict[str, Any]]:
            started = _utc_now()
            t0 = perf_counter()
            worker = current_thread().name
            missing_tools = [tool for tool in stage.tool_requirements if shutil.which(tool) is None]
            if missing_tools:
                reason = "missing required tool(s): " + ", ".join(missing_tools)
                completed = _utc_now()
                elapsed = (perf_counter() - t0) * 1000.0
                execution = StageExecution(
                    name, "unavailable", cache_key, False, {}, reason,
                    started, completed, elapsed, worker,
                )
                state = {
                    "status": "unavailable", "cache_key": cache_key, "input_sha256": dict(input_hashes),
                    "dependency_cache_keys": dict(dependency_keys), "config_sha256": self._config_digest(stage),
                    "cache_version": stage.cache_version, "tool_requirements": list(stage.tool_requirements),
                    "reason": reason, "started_utc": started, "completed_utc": completed,
                    "duration_ms": elapsed, "worker": worker,
                }
                return execution, state

            try:
                raw = stage.runner(self.context)
                result = dict(raw or {})
            except ToolUnavailableError as exc:
                completed = _utc_now()
                elapsed = (perf_counter() - t0) * 1000.0
                execution = StageExecution(
                    name, "unavailable", cache_key, False, {}, str(exc),
                    started, completed, elapsed, worker,
                )
                state = {
                    "status": "unavailable", "cache_key": cache_key, "input_sha256": dict(input_hashes),
                    "dependency_cache_keys": dict(dependency_keys), "config_sha256": self._config_digest(stage),
                    "cache_version": stage.cache_version, "tool_requirements": list(stage.tool_requirements),
                    "reason": str(exc), "started_utc": started, "completed_utc": completed,
                    "duration_ms": elapsed, "worker": worker,
                }
                return execution, state
            except Exception as exc:
                completed = _utc_now()
                elapsed = (perf_counter() - t0) * 1000.0
                reason = f"{type(exc).__name__}: {exc}"
                execution = StageExecution(
                    name, "failed", cache_key, False, {}, reason,
                    started, completed, elapsed, worker,
                )
                state = {
                    "status": "failed", "cache_key": cache_key, "input_sha256": dict(input_hashes),
                    "dependency_cache_keys": dict(dependency_keys), "config_sha256": self._config_digest(stage),
                    "cache_version": stage.cache_version, "tool_requirements": list(stage.tool_requirements),
                    "reason": reason, "started_utc": started, "completed_utc": completed,
                    "duration_ms": elapsed, "worker": worker,
                }
                return execution, state

            output_hashes = _hash_paths(_normalize_paths(self.context, stage.outputs))
            missing_outputs = [p for p, digest in output_hashes.items() if digest is None]
            if missing_outputs:
                status = "failed"
                reason = "declared output(s) missing: " + ", ".join(missing_outputs)
            elif result.get("success") is False:
                status = "failed"
                reason = result.get("reason")
            else:
                status = "passed"
                reason = None
            completed = _utc_now()
            elapsed = (perf_counter() - t0) * 1000.0
            execution = StageExecution(
                name, status, cache_key, False, result, reason,
                started, completed, elapsed, worker,
            )
            state = {
                "status": status, "cache_key": cache_key, "input_sha256": dict(input_hashes),
                "output_sha256": output_hashes, "dependency_cache_keys": dict(dependency_keys),
                "config_sha256": self._config_digest(stage), "cache_version": stage.cache_version,
                "tool_requirements": list(stage.tool_requirements), "result": result,
                "started_utc": started, "completed_utc": completed,
                "duration_ms": elapsed, "worker": worker,
            }
            if reason:
                state["reason"] = reason
            return execution, state

        with ThreadPoolExecutor(max_workers=int(max_workers), thread_name_prefix="openeda-stage") as pool:
            while pending or running:
                made_progress = False

                # Cached stages are resolved synchronously and can immediately
                # unlock downstream stages without consuming worker slots.
                for name in self._order:
                    if name not in pending or name not in selected:
                        continue
                    ready, bad_dep = dependency_state(name)
                    if bad_dep is not None:
                        stage = self._stages[name]
                        cache_key, _, _ = self._cache_key(stage)
                        executions[name] = StageExecution(
                            name, "blocked", cache_key, False, {},
                            f"dependency '{bad_dep}' is not valid",
                        )
                        pending.remove(name)
                        made_progress = True
                        continue
                    if not ready:
                        continue
                    stage = self._stages[name]
                    cache_key, _, _ = self._cache_key(stage)
                    if resume and not force and self._prior_valid(stage, cache_key):
                        prior = self._state["stages"][name]
                        executions[name] = StageExecution(
                            name, "cached", cache_key, True, dict(prior.get("result", {})),
                        )
                        pending.remove(name)
                        made_progress = True

                # Fail-fast after a required failure: already-running independent
                # work is allowed to finish, but no new stage is launched.
                if required_failure_seen and not running:
                    for name in list(pending):
                        stage = self._stages[name]
                        cache_key, _, _ = self._cache_key(stage)
                        executions[name] = StageExecution(
                            name, "blocked", cache_key, False, {},
                            "not scheduled after required stage failure",
                        )
                        pending.remove(name)
                    break

                # Fill available worker slots in stable topological order while
                # honoring per-resource-group concurrency limits.
                if not required_failure_seen:
                    free_slots = int(max_workers) - len(running)
                    if free_slots > 0:
                        for name in self._order:
                            if free_slots <= 0:
                                break
                            if name not in pending or name not in selected:
                                continue
                            ready, bad_dep = dependency_state(name)
                            if not ready or bad_dep is not None:
                                continue
                            stage = self._stages[name]
                            group = stage.resource_group
                            if group is not None and active_groups.get(group, 0) >= limits.get(group, int(max_workers)):
                                continue
                            cache_key, input_hashes, dependency_keys = self._cache_key(stage)
                            # Cache may have become valid after an upstream completion.
                            if resume and not force and self._prior_valid(stage, cache_key):
                                prior = self._state["stages"][name]
                                executions[name] = StageExecution(
                                    name, "cached", cache_key, True, dict(prior.get("result", {})),
                                )
                                pending.remove(name)
                                made_progress = True
                                continue
                            fut = pool.submit(execute_body, name, stage, cache_key, input_hashes, dependency_keys)
                            running[fut] = (name, group)
                            if group is not None:
                                active_groups[group] = active_groups.get(group, 0) + 1
                            pending.remove(name)
                            free_slots -= 1
                            made_progress = True
                        max_parallel_observed = max(max_parallel_observed, len(running))

                if running:
                    done, _ = wait(set(running), return_when=FIRST_COMPLETED)
                    for fut in done:
                        name, group = running.pop(fut)
                        if group is not None:
                            active_groups[group] = max(0, active_groups.get(group, 1) - 1)
                        execution, state_row = fut.result()
                        executions[name] = execution
                        self._state.setdefault("stages", {})[name] = state_row
                        self._save_state()
                        if self._stages[name].required and execution.status in {"failed", "unavailable"}:
                            required_failure_seen = True
                    made_progress = True
                    continue

                if pending and not made_progress:
                    unresolved = ", ".join(name for name in self._order if name in pending)
                    raise FlowDependencyError(f"parallel scheduler made no progress; unresolved stages: {unresolved}")

        ordered = [executions[n].to_dict() for n in self._order if n in executions]
        for row in ordered:
            row["resource_group"] = self._stages[row["name"]].resource_group
        blocking = [
            x for x in ordered
            if self._stages[x["name"]].required and x["status"] in {"failed", "unavailable", "blocked"}
        ]
        optional_failures = [
            x for x in ordered
            if not self._stages[x["name"]].required and x["status"] in {"failed", "unavailable", "blocked"}
        ]
        return {
            "schema": "openeda-flow-engine-report-v1",
            "success": len(blocking) == 0,
            "state_path": str(self.state_path),
            "order": self._order,
            "stages": ordered,
            "summary": {
                "blocking_failures": len(blocking),
                "optional_failures": len(optional_failures),
                "blocked": sum(x["status"] == "blocked" for x in ordered),
            },
            "scheduler": {
                "mode": "parallel",
                "max_workers": int(max_workers),
                "resource_limits": limits,
                "max_parallel_observed": max_parallel_observed,
            },
            "timeline": [
                {k: row[k] for k in ("name", "status", "started_utc", "completed_utc", "duration_ms", "worker") if k in row}
                for row in ordered
            ],
        }

    def run(self, *, resume: bool = True, force: bool = False, from_stage: str | None = None, to_stage: str | None = None) -> dict[str, Any]:
        selected = self._selection(from_stage, to_stage)
        executions: dict[str, StageExecution] = {}

        for name in self._order:
            stage = self._stages[name]
            cache_key, input_hashes, dependency_keys = self._cache_key(stage)

            if name not in selected:
                if self._prior_valid(stage, cache_key):
                    executions[name] = StageExecution(name, "cached", cache_key, True, self._state["stages"][name].get("result", {}))
                else:
                    executions[name] = StageExecution(name, "skipped", cache_key, False, {}, "outside selected stage range")
                continue

            for dep in stage.dependencies:
                dep_exec = executions.get(dep)
                dep_stage = self._stages[dep]
                dep_cache_key, _, _ = self._cache_key(dep_stage)
                dep_ok = bool(
                    dep_exec and (
                        (dep_exec.success and dep_exec.status != "skipped")
                        or (not dep_stage.required and dep_exec.status in {"failed", "unavailable"})
                    )
                ) or self._prior_valid(dep_stage, dep_cache_key)
                if not dep_ok:
                    raise FlowDependencyError(f"stage '{name}' requires valid dependency '{dep}'")

            if resume and not force and self._prior_valid(stage, cache_key):
                prior = self._state["stages"][name]
                executions[name] = StageExecution(name, "cached", cache_key, True, dict(prior.get("result", {})))
                continue

            missing_tools = [tool for tool in stage.tool_requirements if shutil.which(tool) is None]
            if missing_tools:
                reason = "missing required tool(s): " + ", ".join(missing_tools)
                execution = StageExecution(name, "unavailable", cache_key, False, {}, reason)
                executions[name] = execution
                self._state["stages"][name] = {
                    "status": "unavailable", "cache_key": cache_key, "input_sha256": input_hashes,
                    "dependency_cache_keys": dependency_keys, "config_sha256": self._config_digest(stage),
                    "cache_version": stage.cache_version, "tool_requirements": list(stage.tool_requirements),
                    "reason": reason, "completed_utc": _utc_now(),
                }
                self._save_state()
                if stage.required:
                    break
                continue

            started = _utc_now()
            try:
                raw = stage.runner(self.context)
                result = dict(raw or {})
            except ToolUnavailableError as exc:
                execution = StageExecution(name, "unavailable", cache_key, False, {}, str(exc))
                executions[name] = execution
                self._state["stages"][name] = {
                    "status": "unavailable", "cache_key": cache_key, "input_sha256": input_hashes,
                    "dependency_cache_keys": dependency_keys, "config_sha256": self._config_digest(stage),
                    "cache_version": stage.cache_version, "tool_requirements": list(stage.tool_requirements),
                    "reason": str(exc), "completed_utc": _utc_now(),
                }
                self._save_state()
                if stage.required:
                    break
                continue
            except Exception as exc:
                execution = StageExecution(name, "failed", cache_key, False, {}, f"{type(exc).__name__}: {exc}")
                executions[name] = execution
                self._state["stages"][name] = {
                    "status": "failed", "cache_key": cache_key, "input_sha256": input_hashes,
                    "dependency_cache_keys": dependency_keys, "config_sha256": self._config_digest(stage),
                    "cache_version": stage.cache_version, "tool_requirements": list(stage.tool_requirements),
                    "reason": execution.reason,
                    "started_utc": started, "completed_utc": _utc_now(),
                }
                self._save_state()
                break

            output_hashes = _hash_paths(_normalize_paths(self.context, stage.outputs))
            missing_outputs = [p for p, digest in output_hashes.items() if digest is None]
            if missing_outputs:
                execution = StageExecution(name, "failed", cache_key, False, result, "declared output(s) missing: " + ", ".join(missing_outputs))
                status = "failed"
            elif result.get("success") is False:
                execution = StageExecution(name, "failed", cache_key, False, result, result.get("reason"))
                status = "failed"
            else:
                execution = StageExecution(name, "passed", cache_key, False, result)
                status = "passed"

            executions[name] = execution
            self._state["stages"][name] = {
                "status": status, "cache_key": cache_key, "input_sha256": input_hashes,
                "output_sha256": output_hashes, "dependency_cache_keys": dependency_keys,
                "config_sha256": self._config_digest(stage), "cache_version": stage.cache_version,
                "tool_requirements": list(stage.tool_requirements),
                "result": result, "started_utc": started, "completed_utc": _utc_now(),
            }
            self._save_state()
            if status == "failed" and stage.required:
                break

        ordered = [executions[n].to_dict() for n in self._order if n in executions]
        for row in ordered:
            row["resource_group"] = self._stages[row["name"]].resource_group
        blocking = [
            x for x in ordered
            if self._stages[x["name"]].required and x["status"] in {"failed", "unavailable"}
        ]
        optional_failures = [
            x for x in ordered
            if not self._stages[x["name"]].required and x["status"] in {"failed", "unavailable"}
        ]
        success = len(blocking) == 0
        return {
            "schema": "openeda-flow-engine-report-v1",
            "success": success,
            "state_path": str(self.state_path),
            "order": self._order,
            "stages": ordered,
            "summary": {
                "blocking_failures": len(blocking),
                "optional_failures": len(optional_failures),
            },
        }
