"""Helpers shared by the acceptance workflows in this directory.

The workflows run inside the collection profile with ``%run -i``, so they use the
profile's RunEngine, devices and Tiled clients. Each records its checks in a
`Checklist`, which prints every outcome as it is recorded, and ends with
`Checklist.finish`, which raises `AcceptanceError` if any check failed.
"""

import asyncio
import math
import time
from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from typing import Any, Literal, TypeVar

from bluesky import RunEngine
from bluesky.run_engine import call_in_bluesky_event_loop
from ophyd_async.core import Device, SignalR
from ophyd_async.epics.motor import Motor

from sxn_tools.devices.motors import Encoder

T = TypeVar("T")
Outcome = Literal["PASS", "FAIL", "REVIEW", "SKIP"]


class AcceptanceError(Exception):
    """At least one check of an acceptance workflow failed."""


class Checklist:
    """Outcomes of one workflow's checks, printed as they are recorded.

    The workflow decides PASS and FAIL. REVIEW records something a person must judge,
    e.g. against a CSS screen or with the controls engineer. SKIP records a check that
    did not run, and why.

    Parameters
    ----------
    workflow : str
        Name printed in the header and the summary.
    """

    def __init__(self, workflow: str):
        self.workflow = workflow
        self.results: list[tuple[Outcome, str]] = []
        print(f"\n=== Acceptance workflow {workflow} ===")

    def section(self, title: str) -> None:
        """Print a section heading."""
        print(f"\n--- {title} ---")

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        """Record PASS if ``ok``, else FAIL, and return ``ok``."""
        self._record("PASS" if ok else "FAIL", name, detail)
        return ok

    def review(self, name: str, detail: str) -> None:
        """Record a value for a person to judge."""
        self._record("REVIEW", name, detail)

    def skip(self, name: str, reason: str) -> None:
        """Record a check that did not run."""
        self._record("SKIP", name, reason)

    def attempt(self, name: str, func: Callable[[], T]) -> tuple[bool, T | None]:
        """Call ``func``, recording PASS if it returns and FAIL if it raises.

        Returns
        -------
        tuple[bool, T | None]
            Whether ``func`` returned, and what it returned.
        """
        try:
            result = func()
        except Exception as exc:  # recorded as the check's failure
            self._record("FAIL", name, describe_error(exc))
            return False, None
        self._record("PASS", name, "")
        return True, result

    def finish(self) -> None:
        """Print the summary; raise `AcceptanceError` if any check failed."""
        counts = Counter(outcome for outcome, _ in self.results)
        summary = ", ".join(
            f"{counts[o]} {o}" for o in ("PASS", "FAIL", "REVIEW", "SKIP")
        )
        print(f"\n=== {self.workflow}: {summary} ===")
        failed = [name for outcome, name in self.results if outcome == "FAIL"]
        if failed:
            raise AcceptanceError(f"{len(failed)} failed: " + "; ".join(failed))

    def _record(self, outcome: Outcome, name: str, detail: str) -> None:
        self.results.append((outcome, name))
        print(f"[{outcome:^6}] {name}" + (f": {detail}" if detail else ""))


def describe_error(exc: BaseException) -> str:
    """Name an exception and its causes, one line each, e.g. a status's error."""
    parts = []
    error: BaseException | None = exc
    while error is not None:
        lines = str(error).strip().splitlines()
        parts.append(f"{type(error).__name__}: {lines[0] if lines else ''}")
        error = error.__cause__
    return " <- ".join(parts)


def caused_by(exc: BaseException, error_type: type[BaseException]) -> bool:
    """Whether ``exc`` or one of its causes is an ``error_type``."""
    error: BaseException | None = exc
    while error is not None:
        if isinstance(error, error_type):
            return True
        error = error.__cause__
    return False


def confirm(question: str) -> bool:
    """Ask the operator a question; only typing ``yes`` answers yes."""
    return input(f"\n>>> {question} Type 'yes' for yes: ").strip().lower() == "yes"


def acceptance_md(workflow: str) -> dict[str, str]:
    """Start-document metadata that marks a run as an acceptance-test run."""
    return {"purpose": "acceptance test", "acceptance_workflow": workflow}


def get_values(*signals: SignalR) -> list[Any]:
    """Read the current values of ``signals`` concurrently."""

    async def read_all() -> list[Any]:
        return list(await asyncio.gather(*(s.get_value() for s in signals)))

    return call_in_bluesky_event_loop(read_all())


def top_level_devices(namespace: Mapping[str, Any]) -> dict[str, Device]:
    """Devices bound to public names in the session, without their children."""
    return {
        name: obj
        for name, obj in namespace.items()
        if isinstance(obj, Device) and obj.parent is None and not name.startswith("_")
    }


def connection_errors(
    devices: Mapping[str, Device], *, mock: bool, timeout: float = 5.0
) -> dict[str, BaseException]:
    """Connect every device again and return the errors of those that failed.

    A device that is already connected returns at once; one that failed when the
    profile started is retried. In mock mode nothing is reconnected, since that would
    replace the mock devices' state, and the result is empty.
    """
    if mock:
        return {}

    async def connect_all() -> list[BaseException | None]:
        return list(
            await asyncio.gather(
                *(device.connect(timeout=timeout) for device in devices.values()),
                return_exceptions=True,
            )
        )

    results = call_in_bluesky_event_loop(connect_all())
    return {
        name: result
        for name, result in zip(devices, results, strict=True)
        if isinstance(result, BaseException)
    }


def named_descendants(device: Device) -> Iterator[tuple[Device, str, Device]]:
    """Yield ``(parent, attribute, child)`` for every device below ``device``."""
    for attr, child in device.children():
        yield device, attr, child
        yield from named_descendants(child)


def motors_in(device: Device) -> list[Motor]:
    """Return the `Motor` records of a device: itself, or its descendants."""
    if isinstance(device, Motor):
        return [device]
    return [
        child for _, _, child in named_descendants(device) if isinstance(child, Motor)
    ]


def encoder_of(motor: Motor) -> Encoder | None:
    """Return the read-only encoder ``<axis>_enc`` next to a motor axis, if any."""
    parent = motor.parent
    if parent is None:
        return None
    attr = next(name for name, child in parent.children() if child is motor)
    encoder = getattr(parent, f"{attr}_enc", None)
    return encoder if isinstance(encoder, Encoder) else None


def tolerance(motor: Motor) -> float:
    """Positioning tolerance of a motor record: its retry deadband or resolution."""
    deadband, resolution = get_values(motor.deadband, motor.motor_resolution)
    # A tiny floor keeps comparisons meaningful for mock motors, whose fields are 0
    return max(deadband, abs(resolution), 1e-9)


def close(value: float, target: float, tol: float) -> bool:
    """Whether ``value`` is within ``tol`` of ``target``."""
    return math.isclose(value, target, rel_tol=0.0, abs_tol=tol)


def runs_can_proceed(checks: Checklist, RE: RunEngine) -> bool:
    """Check no suspender is tripped, which would hold every run until it clears.

    During shutdown and maintenance the beam current suspender does not trip. In other
    ring modes without beam (setup, studies) it does, and a run would wait for beam.
    """
    tripped = [type(s).__name__ for s in RE.suspenders if s.tripped]
    return checks.check(
        "No suspender is tripped",
        not tripped,
        (
            f"tripped: {', '.join(tripped)}. Runs would wait until it clears. For a "
            "no-beam test outside shutdown or maintenance, ask the beamline scientist "
            "before running RE.clear_suspenders(), and restart the profile afterwards."
        )
        if tripped
        else "",
    )


def wait_for_run(client: Any, uid: str, timeout: float = 60.0) -> Any:
    """Return a run from Tiled once its stop document is there.

    The profile writes to Tiled through a buffer, so a run can arrive after the
    RunEngine has returned.
    """
    deadline = time.monotonic() + timeout
    while True:
        if uid in client:
            run = client[uid]
            if run.metadata.get("stop") is not None:
                return run
        if time.monotonic() > deadline:
            raise TimeoutError(f"run {uid} was not complete in Tiled after {timeout} s")
        time.sleep(1.0)
