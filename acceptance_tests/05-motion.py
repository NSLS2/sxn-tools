"""Acceptance workflow 05: motion. Only with the responsible controls engineer present.

Moves only the axes the operator lists in ``acceptance_moves``, a mapping from each
axis to a step in its units, defined in the session first, for example::

    acceptance_moves = {
        m1_diag.yag: 0.5,
        exit_slit_1.h_gap: 0.01,
        m1_slits.horizontal_gap: 0.1,
        m1_slits.horizontal_center: 0.1,
    }
    %run -i acceptance_tests/05-motion.py

Axes are `Motor` records and slit gaps or centers. Nothing moves until the operator
types ``yes`` for that axis. For a motor, the workflow:

1. steps it out and back and checks it arrives within its deadband, that its encoder
   (``<axis>_enc``) follows, and asks whether it moved in the expected direction;
2. runs a 3-point relative scan and checks the positions Tiled recorded and that the
   motor returned to its start;
3. commands a move just past a soft limit and checks it is refused without writing to
   the motor;
4. starts a move of at least 2 s, pauses the RunEngine partway, aborts, and checks the
   motor stopped short of the target; then returns it to its start.

For a slit gap or center, steps 1 and 2: the blades must move as the gap or center
says, and the operator confirms the physical direction, since only the hardware shows
whether a positive gap opens the slit.
"""
# pyright: reportUndefinedVariable=false

import sys
import threading
import time
from pathlib import Path
from typing import cast

if (_here := str(Path(__file__).parent)) not in sys.path:
    sys.path.insert(0, _here)

from acceptance_helpers import (
    Checklist,
    acceptance_md,
    caused_by,
    close,
    confirm,
    describe_error,
    encoder_of,
    get_values,
    runs_can_proceed,
    tolerance,
    wait_for_run,
)
from bluesky import plan_stubs as bps
from bluesky.plans import rel_scan
from bluesky.utils import RunEngineInterrupted
from nslsii.ophyd_async.devices import SlitCenter, SlitGap, Slits
from ophyd_async.epics.motor import Motor, MotorLimitsError

# Blades moved by each slit axis, from low to high: a gap is high - low
_BLADES = {
    "horizontal_gap": ("inboard", "outboard"),
    "horizontal_center": ("inboard", "outboard"),
    "vertical_gap": ("bottom", "top"),
    "vertical_center": ("bottom", "top"),
}


def workflow() -> None:
    """Move the operator's axes and check how they move."""
    checks = Checklist("05 motion")
    moves = globals().get("acceptance_moves")
    if not moves:
        print(__doc__)
        checks.skip("Motion", "acceptance_moves is not defined, so nothing moves")
        checks.finish()
        return
    if not runs_can_proceed(checks, RE):
        checks.finish()
        return
    for axis, step in moves.items():
        checks.section(axis.name)
        if not step > 0:
            checks.skip(axis.name, f"step {step} is not positive")
            continue
        if isinstance(axis, Motor):
            _motor(checks, axis, step)
        elif isinstance(axis, SlitGap | SlitCenter):
            _slit_axis(checks, axis, step)
        else:
            checks.skip(axis.name, f"a {type(axis).__name__}, not a motor or slit axis")
    checks.finish()


def _motor(checks: Checklist, motor: Motor, step: float) -> None:
    start, egu, llm, hlm, dllm, dhlm, velocity = get_values(
        motor.user_readback,
        motor.motor_egu,
        motor.low_limit_travel,
        motor.high_limit_travel,
        motor.dial_low_limit_travel,
        motor.dial_high_limit_travel,
        motor.velocity,
    )
    tol = tolerance(motor)
    limits_set = not (dllm == 0 and dhlm == 0)
    print(
        f"{motor.name} is at {start:.6g} {egu}; soft limits [{llm:.6g}, {hlm:.6g}]; "
        f"velocity {velocity:.6g} {egu}/s; tolerance {tol:.3g} {egu}"
    )
    if limits_set and not llm <= start - step < start + step <= hlm:
        checks.skip(
            motor.name, f"{start:.6g} ± {step} {egu} is outside the soft limits"
        )
        return
    if not confirm(
        f"Move {motor.name} to {start + step:.6g} and back to {start:.6g} {egu}, then "
        f"scan it from {start - step:.6g} to {start + step:.6g} {egu}?"
    ):
        checks.skip(motor.name, "the operator did not agree to move it")
        return

    checks.section(f"{motor.name}: step out and back")
    encoder = encoder_of(motor)
    encoder_start = get_values(encoder.user_readback)[0] if encoder else 0.0
    if _move(checks, motor, start + step, tol, egu) and encoder is not None:
        (moved_to,) = get_values(motor.user_readback)
        (encoder_now,) = get_values(encoder.user_readback)
        checks.check(
            f"{encoder.name} follows the motor",
            (encoder_now - encoder_start) * (moved_to - start) > 0,
            f"motor {moved_to - start:+.6g}, "
            f"encoder {encoder_now - encoder_start:+.6g}",
        )
    checks.check(
        f"{motor.name} moved in its positive direction (operator)",
        confirm(f"Did {motor.name} physically move in its positive direction?"),
    )
    _move(checks, motor, start, tol, egu)

    checks.section(f"{motor.name}: relative scan")
    _relative_scan(checks, motor, motor.user_readback, step, start, tol)

    checks.section(f"{motor.name}: soft limit")
    if limits_set:
        _refused_past_limit(checks, motor, hlm + abs(step), tol)
    else:
        checks.skip(f"{motor.name}: soft limit", "no soft limits (.DLLM = .DHLM = 0)")

    checks.section(f"{motor.name}: stop")
    _stop_partway(checks, motor, step, start, (llm, hlm) if limits_set else None)


def _move(checks: Checklist, motor: Motor, target: float, tol: float, egu: str) -> bool:
    ok, _ = checks.attempt(
        f"{motor.name}: move to {target:.6g} {egu}", lambda: RE(bps.mv(motor, target))
    )
    if not ok:
        return False
    readback, done = get_values(motor.user_readback, motor.motor_done_move)
    return checks.check(
        f"{motor.name}: at rest within tolerance of {target:.6g} {egu}",
        bool(done) and close(readback, target, tol),
        f"readback {readback:.6g}, off by {readback - target:+.3g} "
        f"(tolerance {tol:.3g})",
    )


def _relative_scan(checks, axis, readback, step: float, start: float, tol: float):
    ok, uids = checks.attempt(
        f"{axis.name}: 3-point relative scan completes",
        lambda: RE(rel_scan([axis], axis, -step, step, 3, md=acceptance_md("05"))),
    )
    if not ok or not uids:
        return
    (uid,) = uids
    (final,) = get_values(readback)
    checks.check(
        f"{axis.name}: back at its start after the scan",
        close(final, start, tol),
        f"{final:.6g}, start {start:.6g}",
    )
    ok, run = checks.attempt(
        f"{axis.name}: Tiled has the scan with its stop document",
        lambda: wait_for_run(c, uid),
    )
    if ok and run is not None:
        recorded = list(run["primary"].read()[axis.name].values)
        targets = [start - step, start, start + step]
        checks.check(
            f"{axis.name}: Tiled recorded the scan positions",
            len(recorded) == 3 and all(map(close, recorded, targets, [tol] * 3)),
            f"recorded {[f'{v:.6g}' for v in recorded]}, "
            f"targets {[f'{v:.6g}' for v in targets]}",
        )


def _refused_past_limit(checks: Checklist, motor: Motor, target: float, tol: float):
    before = get_values(motor.user_readback, motor.user_setpoint)
    try:
        RE(bps.mv(motor, target))
    except Exception as exc:  # the refusal is the expected outcome
        refused = caused_by(exc, MotorLimitsError)
        detail = describe_error(exc)
    else:
        refused, detail = False, "the move was accepted"
    after = get_values(motor.user_readback, motor.user_setpoint)
    checks.check(f"{motor.name}: move to {target:.6g} is refused", refused, detail)
    checks.check(
        f"{motor.name}: nothing written or moved",
        after[1] == before[1] and close(after[0], before[0], tol),
        f"setpoint {before[1]:.6g} -> {after[1]:.6g}, "
        f"readback {before[0]:.6g} -> {after[0]:.6g}",
    )


def _stop_partway(
    checks: Checklist,
    motor: Motor,
    step: float,
    start: float,
    limits: tuple[float, float] | None,
) -> None:
    name = f"{motor.name}: pause stops the motor"
    if MOCK:
        checks.skip(name, "mock motors move instantly")
        return
    velocity, egu = get_values(motor.velocity, motor.motor_egu)
    distance = max(10 * abs(step), 2.0 * velocity)
    low, high = limits if limits is not None else (float("-inf"), float("inf"))
    if start + distance <= high:
        target = start + distance
    elif start - distance >= low:
        target = start - distance
    else:
        checks.skip(name, f"no room for a {distance:.6g} {egu} move inside the limits")
        return
    duration = distance / velocity
    if not confirm(
        f"Move {motor.name} towards {target:.6g} {egu} ({duration:.1f} s), pause it "
        f"after {duration / 3:.1f} s, then return it to {start:.6g} {egu}?"
    ):
        checks.skip(name, "the operator did not agree to move it")
        return

    def pause() -> None:
        try:
            RE.request_pause()
        except RuntimeError:  # the move already ended; the check below reports it
            pass

    timer = threading.Timer(duration / 3, pause)
    timer.start()
    try:
        RE(bps.mv(motor, target))
    except RunEngineInterrupted:
        RE.abort("acceptance test: stop partway")
    finally:
        timer.cancel()
    deadline = time.monotonic() + 30.0
    while not get_values(motor.motor_done_move)[0] and time.monotonic() < deadline:
        time.sleep(0.2)
    (stopped_at,) = get_values(motor.user_readback)
    tol = tolerance(motor)
    checks.check(
        name,
        not close(stopped_at, start, tol) and not close(stopped_at, target, tol),
        f"start {start:.6g}, stopped at {stopped_at:.6g}, target {target:.6g} {egu}",
    )
    _move(checks, motor, start, tol, egu)


def _slit_axis(checks: Checklist, axis: SlitGap | SlitCenter, step: float) -> None:
    slits = cast(Slits, axis.parent)
    attr = next(name for name, child in slits.children() if child is axis)
    low, high = (getattr(slits, blade) for blade in _BLADES[attr])
    start, low_start, high_start = get_values(
        axis.readback, low.user_readback, high.user_readback
    )
    tol = tolerance(low) + tolerance(high)
    gap = isinstance(axis, SlitGap)
    print(
        f"{axis.name} is {start:.6g}; {low.name} {low_start:.6g}, "
        f"{high.name} {high_start:.6g}; tolerance {tol:.3g}"
    )
    if not confirm(
        f"Move {axis.name} to {start + step:.6g} and back to {start:.6g}, then scan "
        f"it from {start - step:.6g} to {start + step:.6g}?"
    ):
        checks.skip(axis.name, "the operator did not agree to move it")
        return

    checks.section(f"{axis.name}: step out and back")
    ok, _ = checks.attempt(
        f"{axis.name}: move to {start + step:.6g}",
        lambda: RE(bps.mv(axis, start + step)),
    )
    if ok:
        low_now, high_now = get_values(low.user_readback, high.user_readback)
        expected = (-step / 2, step / 2) if gap else (step, step)
        moved = (low_now - low_start, high_now - high_start)
        checks.check(
            f"{axis.name}: blades moved as expected",
            all(map(close, moved, expected, [tol, tol])),
            f"{low.name} {moved[0]:+.4g}, {high.name} {moved[1]:+.4g}; "
            f"expected {expected[0]:+.4g}, {expected[1]:+.4g}",
        )
        question = (
            f"Did the {attr.split('_')[0]} slit physically open?"
            if gap
            else f"Did the {attr.split('_')[0]} slit physically move towards "
            f"{high.name.rsplit('-', 1)[-1]}?"
        )
        checks.check(f"{axis.name}: physical direction (operator)", confirm(question))
    ok, _ = checks.attempt(
        f"{axis.name}: move back to {start:.6g}", lambda: RE(bps.mv(axis, start))
    )
    if ok:
        (back,) = get_values(axis.readback)
        checks.check(
            f"{axis.name}: back at its start",
            close(back, start, tol),
            f"{back:.6g}, start {start:.6g}",
        )

    checks.section(f"{axis.name}: relative scan")
    _relative_scan(checks, axis, axis.readback, step, start, tol)


workflow()
