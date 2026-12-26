"""Deterministic in-memory provider for controller and worker tests."""
from __future__ import annotations

_runtimes: dict[int, dict[str, object]] = {}
_snapshots: dict[str, int] = {}


def reset() -> None:
    _runtimes.clear()
    _snapshots.clear()


def provision(generation: int, snapshot: str | None) -> None:
    if generation in _runtimes:
        raise RuntimeError("runtime already exists")
    if snapshot is not None and snapshot not in _snapshots:
        raise RuntimeError("snapshot missing")
    _runtimes[generation] = {"status": "ready", "snapshot": snapshot}


def inspect(generation: int) -> str:
    runtime = _runtimes.get(generation)
    return str(runtime["status"]) if runtime else "missing"


def save(generation: int, keep_paused: bool) -> str:
    if generation not in _runtimes:
        raise RuntimeError("runtime missing")
    ident = f"mock-{generation:08d}"
    _snapshots[ident] = generation
    if keep_paused:
        _runtimes[generation]["status"] = "paused"
    return ident


def terminate(generation: int) -> None:
    _runtimes.pop(generation, None)


def resume(generation: int) -> None:
    if generation not in _runtimes:
        raise RuntimeError("runtime missing")
    _runtimes[generation]["status"] = "ready"
