"""Durable, append-only records for experiment evaluations.

The generated experiment decides what its metrics mean.  ``Run`` gives it a
consistent way to record those metrics, time-series, events, warnings, and
output files so the Worker and Reviewer can rely on the same evidence.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
import math
from pathlib import Path
import threading
import time
from typing import Any
from uuid import uuid4


class RunStatus(str, Enum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    INVALID = "invalid"


def _json_value(value: Any) -> Any:
    """Convert ordinary numerical and path-like values into JSON-safe values."""
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("run evidence cannot contain NaN or infinite values")
        return value
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if hasattr(value, "tolist"):
        try:
            return _json_value(value.tolist())
        except TypeError:
            pass
    if hasattr(value, "item"):
        try:
            return _json_value(value.item())
        except ValueError:
            pass
    return value


def file_hash(path: str | Path) -> str | None:
    """Return a SHA-256 digest for provenance, or ``None`` for a missing file."""
    target = Path(path)
    if not target.is_file():
        return None
    digest = hashlib.sha256()
    with target.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class RunRecord:
    """The final JSON representation of one evaluation."""

    run_id: str
    candidate_id: str
    scenario_id: str
    candidate: dict[str, Any]
    scenario: dict[str, Any]
    seed: int
    stage: str
    status: RunStatus
    started_at: str
    finished_at: str
    duration_s: float
    metrics: dict[str, Any] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    attachments: dict[str, str] = field(default_factory=dict)
    error: str | None = None
    provenance: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["status"] = self.status.value
        return _json_value(value)


class RunLedger:
    """Append ``RunRecord`` values to the visible experiment ledger safely."""

    _lock = threading.RLock()

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path).expanduser().resolve()

    def append(self, record: RunRecord) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(record.to_dict(), ensure_ascii=False, sort_keys=True) + "\n"
        with self._lock:
            with self.path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(line)

    def records(self) -> list[RunRecord]:
        if not self.path.is_file():
            return []
        records: list[RunRecord] = []
        for number, line in enumerate(self.path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
                value["status"] = RunStatus(value["status"])
                records.append(RunRecord(**value))
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                raise ValueError(f"invalid run record at {self.path}:{number}: {exc}") from exc
        return records


class Run:
    """Mutable recorder passed to one generated experiment evaluation."""

    def __init__(
        self,
        ledger: RunLedger,
        *,
        experiment_dir: str | Path,
        candidate_id: str,
        scenario_id: str,
        candidate: dict[str, Any],
        scenario: dict[str, Any],
        seed: int,
        stage: str = "search",
        provenance: dict[str, str] | None = None,
        world_xml_path: str | Path | None = None,
    ) -> None:
        self.ledger = ledger
        self.experiment_dir = Path(experiment_dir).expanduser().resolve()
        self.run_id = f"run_{uuid4().hex[:12]}"
        self.candidate_id = str(candidate_id)
        self.scenario_id = str(scenario_id)
        self.candidate = _json_value(dict(candidate))
        self.scenario = _json_value(dict(scenario))
        self.seed = int(seed)
        self.stage = str(stage)
        self.provenance = dict(provenance or {})
        self.world_xml_path = (
            Path(world_xml_path).expanduser().resolve() if world_xml_path is not None else None
        )
        self._metrics: dict[str, Any] = {}
        self._events: list[dict[str, Any]] = []
        self._warnings: list[str] = []
        self._attachments: dict[str, str] = {}
        self._started_at = datetime.now(timezone.utc)
        self._started_clock = time.monotonic()
        self._closed = False

    def metric(self, name: str, value: Any) -> None:
        """Record one final metric using its identifier from ``experiment.md``."""
        if self._closed:
            raise RuntimeError("cannot record a metric after the run is closed")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("metric name must be a non-empty string")
        self._metrics[name] = _json_value(value)

    def event(self, name: str, *, time_s: float | None = None, **data: Any) -> None:
        """Record a named event, optionally at a simulation time in seconds."""
        if self._closed:
            raise RuntimeError("cannot record an event after the run is closed")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("event name must be a non-empty string")
        event = {"name": name, **_json_value(data)}
        if time_s is not None:
            event["time_s"] = float(time_s)
        self._events.append(event)

    def series(self, name: str, times: list[float], values: list[Any]) -> Path:
        """Save a named time-series as visible JSON evidence and attach it to the run."""
        if self._closed:
            raise RuntimeError("cannot record a series after the run is closed")
        if len(times) != len(values):
            raise ValueError("series times and values must have the same length")
        data_dir = self.experiment_dir / "artifacts" / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        path = data_dir / f"{self.run_id}_{name}.json"
        path.write_text(
            json.dumps({"name": name, "time_s": _json_value(times), "values": _json_value(values)}, indent=2) + "\n",
            encoding="utf-8",
        )
        self.attach(name, path)
        return path

    def attach(self, name: str, path: str | Path) -> None:
        """Attach an existing visible experiment file as evidence for this run."""
        if self._closed:
            raise RuntimeError("cannot attach a file after the run is closed")
        target = Path(path).expanduser().resolve()
        if not target.is_file():
            raise FileNotFoundError(f"run attachment does not exist: {target}")
        try:
            relative = target.relative_to(self.experiment_dir)
        except ValueError as exc:
            raise ValueError("run attachments must remain inside the visible experiment directory") from exc
        self._attachments[name] = relative.as_posix()

    def warn(self, message: str) -> None:
        """Record an execution caveat that does not invalidate the run."""
        if self._closed:
            raise RuntimeError("cannot record a warning after the run is closed")
        self._warnings.append(str(message))

    def finish(self, *, status: RunStatus = RunStatus.SUCCEEDED, error: str | None = None) -> RunRecord:
        """Close and append this run exactly once."""
        if self._closed:
            raise RuntimeError("run is already closed")
        self._closed = True
        finished_at = datetime.now(timezone.utc)
        record = RunRecord(
            run_id=self.run_id,
            candidate_id=self.candidate_id,
            scenario_id=self.scenario_id,
            candidate=self.candidate,
            scenario=self.scenario,
            seed=self.seed,
            stage=self.stage,
            status=status,
            started_at=self._started_at.isoformat(),
            finished_at=finished_at.isoformat(),
            duration_s=round(time.monotonic() - self._started_clock, 6),
            metrics=self._metrics,
            events=self._events,
            warnings=self._warnings,
            attachments=self._attachments,
            error=error,
            provenance=self.provenance,
        )
        self.ledger.append(record)
        return record

    def fail(self, error: str, *, invalid: bool = False) -> RunRecord:
        """Close a failed or invalid evaluation and preserve its partial evidence."""
        status = RunStatus.INVALID if invalid else RunStatus.FAILED
        return self.finish(status=status, error=str(error))


__all__ = ["Run", "RunLedger", "RunRecord", "RunStatus", "file_hash"]
