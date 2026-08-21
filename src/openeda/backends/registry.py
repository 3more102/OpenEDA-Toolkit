from __future__ import annotations

from dataclasses import dataclass
from importlib import metadata
from typing import Any, Callable, Iterable
import shutil


@dataclass(frozen=True)
class BackendDescriptor:
    name: str
    category: str
    stages: tuple[str, ...]
    executables: tuple[str, ...] = ()
    description: str = ""

    def availability(self) -> dict[str, Any]:
        found = {exe: shutil.which(exe) for exe in self.executables}
        available = True if not self.executables else any(found.values())
        return {"available": available, "executables": found}

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "category": self.category, "stages": list(self.stages), "description": self.description, **self.availability()}


@dataclass
class BackendAdapter:
    descriptor: BackendDescriptor
    runner: Callable[..., dict]
    config_type: type | None = None

    def run(self, config: Any, *, dry_run: bool = False) -> dict:
        if self.config_type is not None and isinstance(config, dict):
            config = self.config_type(**config)
        return self.runner(config, dry_run=dry_run)


class BackendRegistry:
    def __init__(self) -> None:
        self._backends: dict[str, BackendAdapter] = {}

    def register(self, backend: BackendAdapter, *, replace: bool = False) -> None:
        name = backend.descriptor.name
        if name in self._backends and not replace:
            raise ValueError(f"backend '{name}' is already registered")
        self._backends[name] = backend

    def get(self, name: str) -> BackendAdapter:
        try:
            return self._backends[name]
        except KeyError as exc:
            raise KeyError(f"unknown backend '{name}'") from exc

    def names(self) -> list[str]:
        return sorted(self._backends)

    def describe(self) -> list[dict[str, Any]]:
        return [self._backends[name].descriptor.to_dict() for name in self.names()]

    def by_category(self, category: str) -> list[BackendAdapter]:
        return [self._backends[name] for name in self.names() if self._backends[name].descriptor.category == category]

    def load_entry_points(self, group: str = "openeda.backends") -> list[str]:
        loaded: list[str] = []
        eps = metadata.entry_points()
        candidates = eps.select(group=group) if hasattr(eps, "select") else eps.get(group, [])
        for ep in candidates:
            obj = ep.load()
            backend = obj() if isinstance(obj, type) else obj
            if not isinstance(backend, BackendAdapter):
                raise TypeError(f"entry point '{ep.name}' did not provide BackendAdapter")
            self.register(backend)
            loaded.append(backend.descriptor.name)
        return loaded


def builtin_backend_registry(*, load_plugins: bool = False) -> BackendRegistry:
    from .yosys import SynthesisConfig, run_synthesis
    from .opensta import OpenSTAConfig, run_opensta
    from .openroad import PhysicalConfig, run_physical_design

    registry = BackendRegistry()
    registry.register(BackendAdapter(
        BackendDescriptor("yosys", "synthesis", ("synthesis",), ("yosys",), "Yosys RTL synthesis and technology mapping"),
        run_synthesis, SynthesisConfig,
    ))
    registry.register(BackendAdapter(
        BackendDescriptor("opensta", "sta", ("sta", "post_route_sta"), ("sta", "opensta"), "Standalone OpenSTA timing analysis"),
        run_opensta, OpenSTAConfig,
    ))
    registry.register(BackendAdapter(
        BackendDescriptor("openroad", "physical", ("floorplan", "placement", "cts", "routing", "extraction"), ("openroad",), "OpenROAD physical design flow"),
        run_physical_design, PhysicalConfig,
    ))
    if load_plugins:
        registry.load_entry_points()
    return registry
