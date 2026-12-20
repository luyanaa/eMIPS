"""Scheduling abstraction for m2v-ng.

The original M2V used a hand-written dependency-graph scheduler.  This module
keeps a small, replaceable scheduling API.  The shipped scheduler is the
conservative ``SequentialScheduler``: one micro-op per cycle, in program order,
with round-robin/static binding of register-file ports.  More sophisticated
schedulers (for example CP-SAT) can be registered via ``register_scheduler``
and selected with ``--scheduler <name>`` without touching the emitter.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class ResourceUse:
    read_regs: Tuple[int, ...] = ()
    write_reg: Optional[int] = None
    uses_memory: bool = False
    is_control: bool = False


@dataclass
class MicroOp:
    """One atomic scheduled action of a compiled basic block."""

    name: str
    kind: str
    deps: Tuple[str, ...] = ()
    resource: ResourceUse = field(default_factory=ResourceUse)
    latency: int = 1
    note: str = ""


@dataclass
class ScheduleEntry:
    name: str
    kind: str
    cycle: int
    state_index: int
    read_port: Optional[int] = None
    write_port: Optional[int] = None
    deps: Tuple[str, ...] = ()


@dataclass
class Schedule:
    scheduler: str
    entries: List[ScheduleEntry]
    total_cycles: int
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "scheduler": self.scheduler,
            "total_cycles": self.total_cycles,
            "notes": list(self.notes),
            "entries": [
                {
                    "name": e.name,
                    "kind": e.kind,
                    "cycle": e.cycle,
                    "state_index": e.state_index,
                    "read_port": e.read_port,
                    "write_port": e.write_port,
                    "deps": list(e.deps),
                }
                for e in self.entries
            ],
        }


class Scheduler(ABC):
    name = "abstract"

    @abstractmethod
    def schedule(self, ops: List[MicroOp], block_name: str = "") -> Schedule:
        raise NotImplementedError


class SequentialScheduler(Scheduler):
    """Conservative in-order scheduler: one MicroOp per cycle.

    The scheduler validates that dependencies refer to earlier ops (the
    compiler emits ops in dependency order) and assigns register-file ports
    in a deterministic round-robin fashion.  It is deliberately easy to
    replace with a constraint solver later; the emitted FSM only relies on the
    ordered micro-op list and manifest schedule metadata.
    """

    name = "sequential"

    def schedule(self, ops: List[MicroOp], block_name: str = "") -> Schedule:
        entries: List[ScheduleEntry] = []
        seen: Dict[str, int] = {}
        read_port = 1
        write_port = 1
        for idx, op in enumerate(ops):
            for dep in op.deps:
                if dep not in seen:
                    raise ValueError(
                        f"{block_name}: micro-op {op.name!r} depends on unknown/later op {dep!r}"
                    )
            rp = None
            if op.resource.read_regs:
                rp = read_port
                read_port = 1 if read_port >= 4 else read_port + 1
            wp = None
            if op.resource.write_reg is not None:
                wp = write_port
                write_port = 1 if write_port >= 2 else write_port + 1
            entries.append(
                ScheduleEntry(
                    name=op.name,
                    kind=op.kind,
                    cycle=idx,
                    state_index=idx,
                    read_port=rp,
                    write_port=wp,
                    deps=op.deps,
                )
            )
            seen[op.name] = idx
        notes = [
            "conservative one-micro-op-per-cycle schedule",
            "all register-file input reads are staged before execution micro-ops",
            "all architectural register writes are staged after the block finishes",
        ]
        return Schedule(self.name, entries, len(entries), notes)


_SCHEDULERS: Dict[str, type] = {}


def register_scheduler(name: str, cls: type) -> None:
    _SCHEDULERS[name] = cls


def get_scheduler(name: str) -> Scheduler:
    try:
        cls = _SCHEDULERS[name]
    except KeyError:
        raise ValueError(
            f"unknown scheduler {name!r}; available: {', '.join(sorted(_SCHEDULERS))}"
        ) from None
    return cls()


def list_schedulers() -> List[str]:
    return sorted(_SCHEDULERS)


register_scheduler(SequentialScheduler.name, SequentialScheduler)
