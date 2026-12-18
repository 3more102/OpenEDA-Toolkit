from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re


_UNIT_PREFIX = {
    "F": 1.0, "PF": 1e-12, "FF": 1e-15, "NF": 1e-9,
    "OHM": 1.0, "KOHM": 1e3, "MOHM": 1e6,
    "S": 1.0, "MS": 1e-3, "US": 1e-6, "NS": 1e-9, "PS": 1e-12, "FS": 1e-15,
}


def _unit_scale(number: str, unit: str) -> float:
    key = unit.strip().upper()
    if key not in _UNIT_PREFIX:
        raise ValueError(f"unsupported SPEF unit: {unit}")
    return float(number) * _UNIT_PREFIX[key]


def _clean_name(name: str) -> str:
    return name.strip().replace("\\/", "/").replace("\\[", "[").replace("\\]", "]")


def _base_net(node: str, delimiter: str = ":") -> str:
    """Best-effort conversion of a SPEF node (net:pin) to its owning net name."""
    name = _clean_name(node)
    # SPEF internal nodes are commonly encoded as <net>:<index>.  Preserve
    # hierarchical ':' names when the suffix is not a decimal node index.
    if delimiter in name:
        head, tail = name.rsplit(delimiter, 1)
        if tail.isdigit():
            return head
    return name


@dataclass(frozen=True)
class SPEFCoupling:
    net_a: str
    net_b: str
    capacitance_f: float

    @property
    def key(self) -> tuple[str, str]:
        return tuple(sorted((self.net_a, self.net_b)))  # type: ignore[return-value]

    def to_dict(self) -> dict:
        return {"net_a": self.net_a, "net_b": self.net_b, "capacitance_f": self.capacitance_f}


@dataclass(frozen=True)
class SPEFNet:
    name: str
    capacitance_f: float
    resistance_ohm: float
    delay_ns: float
    ground_capacitance_f: float = 0.0
    coupling_capacitance_f: float = 0.0

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "capacitance_f": self.capacitance_f,
            "ground_capacitance_f": self.ground_capacitance_f,
            "coupling_capacitance_f": self.coupling_capacitance_f,
            "resistance_ohm": self.resistance_ohm,
            "lumped_rc_delay_ns": self.delay_ns,
        }


@dataclass
class SPEFParasitics:
    source: str
    nets: dict[str, SPEFNet] = field(default_factory=dict)
    couplings: tuple[SPEFCoupling, ...] = ()
    capacitance_unit_f: float = 1e-12
    resistance_unit_ohm: float = 1.0
    time_unit_s: float = 1e-9

    @classmethod
    def from_file(cls, path: str | Path) -> "SPEFParasitics":
        p = Path(path)
        text = p.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        c_scale = 1e-12
        r_scale = 1.0
        t_scale = 1e-9
        delimiter = ":"
        name_map: dict[str, str] = {}
        in_name_map = False
        for raw in lines:
            line = raw.strip()
            if not line:
                continue
            if line.startswith("*C_UNIT"):
                parts = line.split(); c_scale = _unit_scale(parts[1], parts[2])
            elif line.startswith("*R_UNIT"):
                parts = line.split(); r_scale = _unit_scale(parts[1], parts[2])
            elif line.startswith("*T_UNIT"):
                parts = line.split(); t_scale = _unit_scale(parts[1], parts[2])
            elif re.match(r"^\*DELIMITER\s+\S+$", line):
                delimiter = line.split()[1]
            elif line == "*NAME_MAP":
                in_name_map = True
            elif in_name_map and re.match(r"^\*\d+\s+", line):
                key, value = line.split(None, 1); name_map[key] = _clean_name(value)
            elif in_name_map and line.startswith("*") and not re.match(r"^\*\d+\s+", line):
                in_name_map = False

        def resolve(name: str) -> str:
            return name_map.get(name, _clean_name(name))

        def resolve_net(node: str) -> str:
            # Strip the internal-node suffix before expanding the owning net's
            # alias, so a separator inside a mapped name is never reinterpreted.
            if node in name_map:
                return name_map[node]
            return resolve(_base_net(node, delimiter))

        raw_nets: dict[str, dict[str, float]] = {}
        coupling_map: dict[tuple[str, str], float] = {}
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            if not line.startswith("*D_NET"):
                i += 1; continue
            parts = line.split()
            if len(parts) < 3:
                raise ValueError(f"invalid SPEF *D_NET line: {line}")
            name = resolve(parts[1])
            total_cap = float(parts[2]) * c_scale
            total_r = 0.0
            ground_cap = 0.0
            coupling_cap = 0.0
            i += 1
            section = None
            while i < len(lines):
                row = lines[i].strip()
                if row.startswith("*D_NET"):
                    break
                if row == "*END":
                    i += 1; break
                if row in {"*CONN", "*CAP", "*RES"}:
                    section = row; i += 1; continue
                if section == "*CAP" and row and not row.startswith("*"):
                    cols = row.split()
                    try:
                        if len(cols) == 3:
                            ground_cap += float(cols[-1]) * c_scale
                        elif len(cols) >= 4:
                            cap = float(cols[-1]) * c_scale
                            net_a = resolve_net(cols[-3])
                            net_b = resolve_net(cols[-2])
                            if net_a != net_b:
                                coupling_cap += cap
                                key = tuple(sorted((net_a, net_b)))
                                # A coupling capacitor can be emitted in both D_NET sections.
                                # Keep the largest identical entry rather than double-counting it.
                                coupling_map[key] = max(coupling_map.get(key, 0.0), cap)
                            else:
                                ground_cap += cap
                    except ValueError:
                        pass
                elif section == "*RES" and row and not row.startswith("*"):
                    cols = row.split()
                    if len(cols) >= 4:
                        try:
                            total_r += float(cols[-1]) * r_scale
                        except ValueError:
                            pass
                i += 1
            raw_nets[name] = {
                "total_cap": total_cap,
                "total_r": total_r,
                "ground_cap": ground_cap,
                "section_coupling": coupling_cap,
            }

        coupling_by_net: dict[str, float] = {name: 0.0 for name in raw_nets}
        for (a, b), cap in coupling_map.items():
            coupling_by_net[a] = coupling_by_net.get(a, 0.0) + cap
            coupling_by_net[b] = coupling_by_net.get(b, 0.0) + cap

        nets: dict[str, SPEFNet] = {}
        for name, raw in raw_nets.items():
            ground = raw["ground_cap"]
            coupling = coupling_by_net.get(name, raw["section_coupling"])
            # If explicit CAP rows were absent, retain the *D_NET total as a
            # conservative ground-equivalent capacitance for legacy SPEFs.
            nominal_cap = raw["total_cap"]
            rc_cap = nominal_cap if nominal_cap > 0 else (ground + coupling)
            delay_ns = raw["total_r"] * rc_cap * 1e9
            nets[name] = SPEFNet(name, nominal_cap, raw["total_r"], delay_ns, ground, coupling)

        couplings = tuple(
            SPEFCoupling(a, b, cap)
            for (a, b), cap in sorted(coupling_map.items())
        )
        return cls(str(p), nets, couplings, c_scale, r_scale, t_scale)

    def to_net_delays(self, *, early_scale: float = 0.5, late_scale: float = 1.0, minimum_ns: float = 0.0) -> dict[str, dict[str, float]]:
        if early_scale < 0 or late_scale < 0 or early_scale > late_scale:
            raise ValueError("SPEF delay scales must satisfy 0 <= early <= late")
        result = {}
        for name, net in self.nets.items():
            late = max(minimum_ns, net.delay_ns * late_scale)
            early = max(minimum_ns, net.delay_ns * early_scale)
            result[name] = {"early": early, "late": late}
        return result

    def to_si_net_delays(
        self,
        *,
        early_coupling_factor: float = 0.0,
        late_coupling_factor: float = 2.0,
        early_scale: float = 1.0,
        late_scale: float = 1.0,
        minimum_ns: float = 0.0,
    ) -> dict[str, dict[str, float]]:
        """Return Miller-style coupling-aware early/late RC annotations.

        This is a deterministic analytical approximation, not a noise-window
        signoff engine.  A same-direction aggressor can cancel coupling
        (factor~0), a quiet aggressor is roughly factor~1, and opposite switching
        can approach factor~2.  Explicit SPEF coupling capacitors are required;
        nets without them fall back to their nominal *D_NET capacitance.
        """
        if early_coupling_factor < 0 or late_coupling_factor < 0:
            raise ValueError("coupling factors cannot be negative")
        if early_scale < 0 or late_scale < 0:
            raise ValueError("SI delay scales cannot be negative")
        result: dict[str, dict[str, float]] = {}
        for name, net in self.nets.items():
            if net.ground_capacitance_f > 0 or net.coupling_capacitance_f > 0:
                ground = net.ground_capacitance_f
                coupling = net.coupling_capacitance_f
            else:
                ground = net.capacitance_f
                coupling = 0.0
            early_cap = max(0.0, ground + early_coupling_factor * coupling)
            late_cap = max(0.0, ground + late_coupling_factor * coupling)
            early = max(minimum_ns, net.resistance_ohm * early_cap * 1e9 * early_scale)
            late = max(minimum_ns, net.resistance_ohm * late_cap * 1e9 * late_scale)
            if early > late:
                early, late = late, early
            result[name] = {
                "early": early,
                "late": late,
                "nominal": net.delay_ns,
                "ground_capacitance_f": ground,
                "coupling_capacitance_f": coupling,
            }
        return result

    def noise_summary(
        self,
        *,
        supply_voltage: float,
        receiver_threshold_fraction: float = 0.3,
        extra_victim_load_f: float = 0.0,
    ) -> dict:
        """Estimate worst-case capacitive crosstalk noise on each victim net.

        Uses a lumped charge-sharing upper-bound Vnoise ~= VDD*Ccouple/(Cground+Ccouple+Cload).
        This deliberately ignores driver resistance, waveform alignment, and receiver nonlinearities;
        it is an early-routing screening metric, not signoff noise-window analysis.
        """
        if supply_voltage <= 0:
            raise ValueError("supply_voltage must be > 0")
        if not 0 < receiver_threshold_fraction < 1:
            raise ValueError("receiver threshold fraction must be between 0 and 1")
        if extra_victim_load_f < 0:
            raise ValueError("extra victim load cannot be negative")
        rows={}
        violations=[]
        threshold=supply_voltage*receiver_threshold_fraction
        for name, net in sorted(self.nets.items()):
            cc=net.coupling_capacitance_f
            cg=net.ground_capacitance_f or max(0.0, net.capacitance_f-cc)
            denom=cg+cc+extra_victim_load_f
            noise=0.0 if cc <= 0 or denom <= 0 else supply_voltage*cc/denom
            ratio=0.0 if supply_voltage <= 0 else noise/supply_voltage
            violated=noise >= threshold
            row={
                "ground_capacitance_f":cg,"coupling_capacitance_f":cc,"extra_load_f":extra_victim_load_f,
                "worst_case_noise_v":noise,"noise_fraction_vdd":ratio,"threshold_v":threshold,"violated":violated,
            }
            rows[name]=row
            if violated: violations.append(name)
        worst=max(rows.items(),key=lambda kv:kv[1]["worst_case_noise_v"],default=None)
        return {
            "schema":"openeda-si-noise-v1","model":"lumped capacitive charge-sharing upper bound; not signoff noise-window analysis",
            "supply_voltage":supply_voltage,"receiver_threshold_fraction":receiver_threshold_fraction,
            "violations":violations,"violation_count":len(violations),
            "worst_victim":({"net":worst[0],**worst[1]} if worst else None),"nets":rows,
        }

    def coupling_risk_summary(
        self,
        *,
        activity: dict[str, float] | None = None,
        top: int | None = None,
        minimum_coupling_f: float = 0.0,
    ) -> dict:
        """Rank directional victim/aggressor coupling pairs for early SI triage.

        The score is intentionally transparent: victim coupling fraction multiplied
        by aggressor activity. Incremental delay uses Rvictim*Ccouple, corresponding
        to the extra delay when moving from a quiet-aggressor Miller factor of 1 to
        an opposite-switching factor of 2. This is screening, not signoff SI.
        """
        if top is not None and top <= 0:
            raise ValueError("top must be positive")
        if minimum_coupling_f < 0:
            raise ValueError("minimum coupling cannot be negative")
        act = activity or {}
        for name, value in act.items():
            if not 0.0 <= float(value) <= 1.0:
                raise ValueError(f"activity for {name} must be between 0 and 1")

        rows: list[dict] = []
        for coupling in self.couplings:
            if coupling.capacitance_f < minimum_coupling_f:
                continue
            for victim, aggressor in ((coupling.net_a, coupling.net_b), (coupling.net_b, coupling.net_a)):
                vnet = self.nets.get(victim)
                if vnet is None:
                    continue
                cc = coupling.capacitance_f
                cg = vnet.ground_capacitance_f or max(0.0, vnet.capacitance_f - vnet.coupling_capacitance_f)
                denom = cg + vnet.coupling_capacitance_f
                fraction = 0.0 if denom <= 0 else cc / denom
                aggressor_activity = float(act.get(aggressor, 1.0))
                victim_activity = float(act.get(victim, 1.0))
                incremental_delay_ns = vnet.resistance_ohm * cc * 1e9
                risk = fraction * aggressor_activity
                rows.append({
                    "victim": victim,
                    "aggressor": aggressor,
                    "coupling_capacitance_f": cc,
                    "victim_ground_capacitance_f": cg,
                    "victim_total_coupling_capacitance_f": vnet.coupling_capacitance_f,
                    "coupling_fraction": fraction,
                    "aggressor_activity": aggressor_activity,
                    "victim_activity": victim_activity,
                    "worst_case_incremental_delay_ns": incremental_delay_ns,
                    "risk_score": risk,
                })
        rows.sort(key=lambda row: (-row["risk_score"], -row["worst_case_incremental_delay_ns"], row["victim"], row["aggressor"]))
        total_rows = len(rows)
        if top is not None:
            rows = rows[:top]
        return {
            "schema": "openeda-spef-coupling-risk-v1",
            "analysis_class": "directional_coupling_screen",
            "signoff": False,
            "source": self.source,
            "coupling_pairs": len(self.couplings),
            "directional_rows_total": total_rows,
            "rows_returned": len(rows),
            "minimum_coupling_f": minimum_coupling_f,
            "activity_provided": bool(activity),
            "ranking": rows,
            "model": "coupling-fraction x aggressor-activity ranking with R*C incremental-delay estimate; not signoff crosstalk-window analysis",
        }

    def coupling_summary(self) -> dict:
        total = sum(c.capacitance_f for c in self.couplings)
        strongest = max(self.couplings, key=lambda c: c.capacitance_f, default=None)
        return {
            "coupling_pairs": len(self.couplings),
            "total_coupling_capacitance_f": total,
            "strongest_coupling": strongest.to_dict() if strongest else None,
            "model": "Miller-factor analytical coupling model; not signoff crosstalk-window analysis",
        }

    def summary(self) -> dict:
        total_c = sum(n.capacitance_f for n in self.nets.values())
        max_delay = max((n.delay_ns for n in self.nets.values()), default=0.0)
        return {
            "source": self.source,
            "nets": len(self.nets),
            "total_capacitance_f": total_c,
            "max_lumped_rc_delay_ns": max_delay,
            "model": "conservative_lumped_R_times_C",
            **self.coupling_summary(),
        }

    def to_dict(self, *, include_nets: bool = True, include_couplings: bool = True) -> dict:
        data = self.summary()
        if include_nets:
            data["net_parasitics"] = {name: net.to_dict() for name, net in sorted(self.nets.items())}
        if include_couplings:
            data["couplings"] = [c.to_dict() for c in self.couplings]
        return data
