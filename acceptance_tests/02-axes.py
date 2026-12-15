"""Acceptance workflow 02: the configuration of every motor record. Read-only.

Run in the collection profile started at the beamline::

    %run -i acceptance_tests/02-axes.py

For every connected motor (stage axes, slit blades and single motors) prints its
position, units, soft limits and velocity, and fails it if a move could not work: no
units, no velocity, or a readback outside its soft limits, which makes ophyd-async
refuse every move. Things to judge with the controls engineer are marked REVIEW: no
soft limits, a limit switch active, a setpoint away from the readback (e.g. after an
IOC reboot), encoders next to their motors, and the slit gaps computed from the
blades. Compare the values with the CSS screens. Moves nothing and writes nothing.
"""
# pyright: reportUndefinedVariable=false

import sys
from pathlib import Path

if (_here := str(Path(__file__).parent)) not in sys.path:
    sys.path.insert(0, _here)

from acceptance_helpers import (
    Checklist,
    connection_errors,
    encoder_of,
    get_values,
    motors_in,
    named_descendants,
    top_level_devices,
)
from nslsii.ophyd_async.devices import Slits
from ophyd_async.epics.motor import Motor

from sxn_tools.devices.motors import Encoder


def workflow() -> None:
    """Review the configuration of every connected motor record."""
    checks = Checklist("02 axis configuration")
    devices = top_level_devices(globals())
    errors = connection_errors(devices, mock=MOCK)
    for name, device in sorted(devices.items()):
        motors = motors_in(device)
        encoders = [
            c for _, _, c in named_descendants(device) if isinstance(c, Encoder)
        ]
        if not motors:
            continue
        checks.section(name)
        if name in errors:
            checks.skip(name, "not connected; see workflow 01")
            continue
        for motor in motors:
            _review_motor(checks, motor)
        paired = set()
        for motor in motors:
            encoder = encoder_of(motor)
            if encoder is not None:
                paired.add(encoder)
                _review_encoder_pair(checks, motor, encoder)
        for encoder in encoders:
            if encoder not in paired:
                value, egu = get_values(encoder.user_readback, encoder.motor_egu)
                checks.review(encoder.name, f"{value:.6g} {egu}")
        if isinstance(device, Slits):
            _review_slit_gaps(checks, device)
    checks.finish()


def _review_motor(checks: Checklist, motor: Motor) -> None:
    (rbv, val, egu, velocity, resolution, deadband) = get_values(
        motor.user_readback,
        motor.user_setpoint,
        motor.motor_egu,
        motor.velocity,
        motor.motor_resolution,
        motor.deadband,
    )
    (llm, hlm, dllm, dhlm, done, high_switch, low_switch) = get_values(
        motor.low_limit_travel,
        motor.high_limit_travel,
        motor.dial_low_limit_travel,
        motor.dial_high_limit_travel,
        motor.motor_done_move,
        motor.high_limit_switch,
        motor.low_limit_switch,
    )
    limits_set = not (dllm == 0 and dhlm == 0)
    tol = max(deadband, abs(resolution))
    summary = (
        f"{rbv:.6g} {egu}, soft limits [{llm:.6g}, {hlm:.6g}], "
        f"velocity {velocity:.6g} {egu}/s"
    )
    problems = []
    if not egu.strip():
        problems.append("no engineering units (.EGU)")
    if velocity <= 0:
        problems.append("velocity (.VELO) is not positive, so moves can not finish")
    if limits_set and not llm <= rbv <= hlm:
        problems.append("readback outside the soft limits, so every move is refused")
    checks.check(motor.name, not problems, "; ".join([summary, *problems]))
    if not limits_set:
        checks.review(motor.name, "no soft limits (.DLLM = .DHLM = 0); moves unchecked")
    if high_switch or low_switch:
        checks.review(motor.name, "a limit switch is active")
    if not done:
        checks.review(motor.name, "moving while read; read it again")
    elif abs(val - rbv) > tol:
        checks.review(
            motor.name,
            f"at rest {abs(val - rbv):.3g} {egu} from its setpoint {val:.6g} "
            f"(tolerance {tol:.3g})",
        )


def _review_encoder_pair(checks: Checklist, motor: Motor, encoder: Encoder) -> None:
    motor_value, motor_egu, encoder_value, encoder_egu = get_values(
        motor.user_readback,
        motor.motor_egu,
        encoder.user_readback,
        encoder.motor_egu,
    )
    checks.review(
        encoder.name,
        f"{encoder_value:.6g} {encoder_egu}; motor {motor_value:.6g} {motor_egu}; "
        f"difference {encoder_value - motor_value:+.4g}",
    )


def _review_slit_gaps(checks: Checklist, slits: Slits) -> None:
    for pair in ("horizontal", "vertical"):
        gap, center = get_values(
            getattr(slits, f"{pair}_gap").readback,
            getattr(slits, f"{pair}_center").readback,
        )
        note = "; negative: blades crossed, or a blade's sign is reversed" * (gap < 0)
        checks.review(
            f"{slits.name} {pair}", f"gap {gap:.6g}, center {center:.6g}{note}"
        )


workflow()
