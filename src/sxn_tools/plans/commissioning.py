"""Commissioning plans: alignment, knife-edge, camera snapshot and mirror pitch scans.

Device parameters are annotated with `bluesky.protocols` types, which the queue server
maps to its built-in device types (`Readable` to ``__READABLE__``, `NamedMovable` to
``__MOVABLE__``), so queued plans take device names without importing
``bluesky_queueserver``.
"""

from collections.abc import Sequence
from typing import Any, Literal, NamedTuple

import numpy as np
from bluesky import plan_stubs as bps
from bluesky import plans as bp
from bluesky import preprocessors as bpp
from bluesky.callbacks.fitting import PeakStats
from bluesky.protocols import NamedMovable, Readable
from bluesky.utils import MsgGenerator

AlignTarget = Literal["peak", "center", "edge"]


class EdgeStats(NamedTuple):
    """Edge located from the derivative of a signal along a scanned axis."""

    position: float
    """Axis position of the edge: the center of the derivative's half-maximum."""
    width: float
    """Full width at half maximum of the derivative, e.g. the beam size."""


def _edge_stats(x: np.ndarray, y: np.ndarray) -> EdgeStats | None:
    """Locate the steepest rising or falling edge from the half maximum of ``dy/dx``.

    The edge is the derivative peak around the steepest point, so other edges in the
    scan do not shift it. Returns ``None`` unless the derivative falls below half that
    peak on both sides inside the scan.
    """
    midpoints = (x[1:] + x[:-1]) / 2
    slope = np.diff(y) / np.diff(x)
    steepest = np.argmax(np.abs(slope))
    # Orient the derivative so that the edge is a positive peak
    profile = slope * np.sign(slope[steepest])
    half = profile[steepest] / 2
    below = np.flatnonzero(profile < half)
    before, after = below[below < steepest], below[below > steepest]
    if not (before.size and after.size):
        return None
    rising = [before[-1], before[-1] + 1]
    falling = [after[0], after[0] - 1]
    left = np.interp(half, profile[rising], midpoints[rising])
    right = np.interp(half, profile[falling], midpoints[falling])
    return EdgeStats(position=float((left + right) / 2), width=float(abs(right - left)))


def _target_position(stats: PeakStats, target: AlignTarget) -> float | None:
    """Axis position of ``target`` in the scanned data, or ``None`` if not found."""
    if target == "edge":
        edge = _edge_stats(stats.x_data, stats.y_data)
        return None if edge is None else edge.position
    # Fewer than two half-maximum crossings: the peak is not inside the scan
    if stats.fwhm is None:
        return None
    return float(stats.max[0] if target == "peak" else stats.cen)


def _rel_scan_stats(
    detector: Readable,
    motor: NamedMovable,
    start: float,
    stop: float,
    num: int,
    field: str | None,
    md: dict[str, Any],
) -> MsgGenerator[PeakStats]:
    """`rel_scan` one detector field against a motor, which returns to its start."""
    stats = PeakStats(x=motor.name, y=field or detector.name)
    yield from bpp.subs_wrapper(
        bp.rel_scan([detector], motor, start, stop, num, md=md), stats
    )
    return stats


def align(
    detector: Readable,
    motor: NamedMovable,
    start: float,
    stop: float,
    num: int,
    *,
    target: AlignTarget = "center",
    field: str | None = None,
    threshold: float = 0.0,
    md: dict[str, Any] | None = None,
) -> MsgGenerator[float | None]:
    """Scan a motor relative to its position, then move it to a peak, center or edge.

    The scan returns the motor to its start position. The motor then moves to the
    target only if it was found: the signal range (maximum minus minimum) exceeds
    ``threshold`` and the peak of the signal ("peak", "center") or of its derivative
    ("edge") falls to half maximum on both sides inside the scan. Otherwise the motor
    stays at its start position.

    Parameters
    ----------
    detector : Readable
        Detector to read at each point.
    motor : NamedMovable
        Motor to scan and move, e.g. ``m2.rx_sinebar``.
    start : float
        First position, relative to the current position.
    stop : float
        Last position, relative to the current position.
    num : int
        Number of points.
    target : {"peak", "center", "edge"}
        "peak": position of the signal maximum. "center": midpoint of the signal's
        half-maximum crossings. "edge": midpoint of the half-maximum crossings of
        the derivative around the steepest rising or falling edge.
    field : str, optional
        Detector data field to align on. Defaults to the detector name, the field
        of a signal or of a device whose reading is named after it.
    threshold : float
        Minimum signal range, in detector units, for the target to count as found,
        e.g. above the dark-current noise.
    md : dict, optional
        Metadata added to the run start document.

    Returns
    -------
    float or None
        Position the motor moved to, or ``None`` if the target was not found.
    """
    _md = {"plan_name": "align", "align_target": target, **(md or {})}
    stats = yield from _rel_scan_stats(detector, motor, start, stop, num, field, _md)
    found = np.ptp(stats.y_data) > threshold
    position = _target_position(stats, target) if found else None
    if position is None:
        print(f"align: no {target} found; {motor.name} stays at its start position")
        return None
    yield from bps.mv(motor, position)
    print(f"align: moved {motor.name} to the {target} at {position:g}")
    return position


def knife_edge_scan(
    detector: Readable,
    blade: NamedMovable,
    start: float,
    stop: float,
    num: int,
    *,
    field: str | None = None,
    threshold: float = 0.0,
    md: dict[str, Any] | None = None,
) -> MsgGenerator[EdgeStats | None]:
    """Scan a slit blade or knife edge through the beam and measure the beam profile.

    The derivative of the transmitted signal along the scan is the beam profile: its
    half-maximum center is the edge (beam) position and its full width at half
    maximum is the beam size. The blade returns to its start position.

    The edge counts as found only if the signal range (maximum minus minimum) exceeds
    ``threshold`` and the derivative falls to half maximum on both sides of the
    steepest point inside the scan. If the scan crosses both edges of the beam, the
    steeper one is analyzed.

    Parameters
    ----------
    detector : Readable
        Detector downstream of the blade.
    blade : NamedMovable
        Slit blade or knife-edge axis.
    start : float
        First position, relative to the current position.
    stop : float
        Last position, relative to the current position.
    num : int
        Number of points.
    field : str, optional
        Detector data field to analyze. Defaults to the detector name, the field of a
        signal or of a device whose reading is named after it.
    threshold : float
        Minimum signal range, in detector units, for the edge to count as found.
    md : dict, optional
        Metadata added to the run start document.

    Returns
    -------
    EdgeStats or None
        Edge position and beam width in blade units, or ``None`` if not found.
    """
    _md = {"plan_name": "knife_edge_scan", **(md or {})}
    stats = yield from _rel_scan_stats(detector, blade, start, stop, num, field, _md)
    found = np.ptp(stats.y_data) > threshold
    edge = _edge_stats(stats.x_data, stats.y_data) if found else None
    if edge is None:
        print(f"knife_edge_scan: no edge found along {blade.name}")
    else:
        print(
            f"knife_edge_scan: edge at {blade.name} = {edge.position:g}, "
            f"width {edge.width:g}"
        )
    return edge


def snapshot(
    camera: Readable, *, md: dict[str, Any] | None = None
) -> MsgGenerator[str]:
    """Take a single frame from a camera in its own run.

    Parameters
    ----------
    camera : Readable
        Camera, or any other detector, to read once.
    md : dict, optional
        Metadata added to the run start document, e.g. ``{"sample": "YAG"}``.

    Returns
    -------
    str
        UID of the run.
    """
    return (yield from bp.count([camera], md={"plan_name": "snapshot", **(md or {})}))


def mirror_pitch_scan(
    detectors: Sequence[Readable],
    pitch: NamedMovable,
    start: float,
    stop: float,
    num: int,
    *,
    md: dict[str, Any] | None = None,
) -> MsgGenerator[str]:
    """Scan a mirror pitch axis relative to its position and return it to the start.

    Use `align` instead to move the pitch to the best position.

    Parameters
    ----------
    detectors : Sequence[Readable]
        Detectors to read at each point, e.g. a downstream camera, electrometer or
        the pitch encoder ``m2.rx_enc``.
    pitch : NamedMovable
        Pitch axis: ``ry`` of a `FivePointMirror` (M1, M3) or ``rx_sinebar`` of a
        `SineBarMirror` (M2, grating).
    start : float
        First position, relative to the current pitch, in the axis units.
    stop : float
        Last position, relative to the current pitch, in the axis units.
    num : int
        Number of points.
    md : dict, optional
        Metadata added to the run start document.

    Returns
    -------
    str
        UID of the run.
    """
    _md = {"plan_name": "mirror_pitch_scan", **(md or {})}
    return (yield from bp.rel_scan(list(detectors), pitch, start, stop, num, md=_md))
