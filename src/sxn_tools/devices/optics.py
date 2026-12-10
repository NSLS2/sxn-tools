"""Ophyd-Async devices for the SXN (29-ID-1) beamline optics.

The layout follows the ``Motion axis summary`` sheet of the actuator/controller
list. Most axis PVs use ``<component prefix>Ax:<axis>``, e.g.
``XF:29ID1-OP:1{Mir:1}Ax:X1``. The nanoISM exit slit's HX motor uses
``XF:29ID1-OP:1{Slt:1-Ax:HX}Mtr``. Axes are grouped per optical component:

* steppers and piezos are :class:`~ophyd_async.epics.motor.Motor` records,
* ``*e`` axes are read-only scaled encoders (:class:`ScaledEncoder`),
* virtual (pseudo) axes are also motor records, implemented in the controller.
"""

from ophyd_async.core import StandardReadable
from ophyd_async.core import StandardReadableFormat as Format
from ophyd_async.epics.core import epics_signal_r
from ophyd_async.epics.motor import Motor


def _axis(prefix: str, axis: str) -> str:
    return f"{prefix}Ax:{axis}}}Mtr"


class ScaledEncoder(StandardReadable):
    """Read-only encoder axis (motor-record readback only)."""

    def __init__(self, prefix: str, name: str = ""):
        with self.add_children_as_readables(Format.HINTED_SIGNAL):
            self.position = epics_signal_r(float, f"{prefix}.RBV")
        super().__init__(name=name)


class FivePointMirror(StandardReadable):
    """Mirror on five steppers (X1, X2, Y1, Y2, Y3) with virtual axes.

    Used for M1 and M3. ``ry_fine`` is the piezo fine pitch.

    Parameters
    ----------
    prefix
        Component prefix, e.g. ``XF:29ID1-OP:1{Mir:1}``.
    """

    def __init__(self, prefix: str, name: str = ""):
        ax = lambda a: _axis(prefix, a)  # noqa: E731
        self.x1 = Motor(ax("X1"))
        self.x2 = Motor(ax("X2"))
        self.y1 = Motor(ax("Y1"))
        self.y2 = Motor(ax("Y2"))
        self.y3 = Motor(ax("Y3"))
        # Virtual axes
        self.x = Motor(ax("X"))
        self.y = Motor(ax("Y"))
        self.rx = Motor(ax("Rx"))  # yaw
        self.ry = Motor(ax("Ry"))  # pitch
        self.rz = Motor(ax("Rz"))  # roll
        self.ry_fine = Motor(ax("Ryf"))
        self.add_readables([child for _, child in self.children()])
        super().__init__(name=name)


class SineBarMirror(StandardReadable):
    """Pitch mirror/grating: SineBar Rx, X, their encoders and a fine piezo.

    Used for M2 and the grating on both beamlines.
    """

    def __init__(self, prefix: str, name: str = ""):
        ax = lambda a: _axis(prefix, a)  # noqa: E731
        self.rx_sinebar = Motor(ax("Rxsb"))
        self.rx_enc = ScaledEncoder(ax("Rxe"))
        self.rx_fine = Motor(ax("Rxf"))
        self.x = Motor(ax("X"))
        self.x_enc = ScaledEncoder(ax("Xe"))
        self.add_readables([child for _, child in self.children()])
        super().__init__(name=name)


class ExitSlit(StandardReadable):
    """Exit slit with horizontal X/gap, vertical gap and their encoders.

    Used for the SXN exit slit (both nanoISM and future configurations).
    """

    def __init__(self, prefix: str, name: str = "", *, hx_motor_pv: str | None = None):
        ax = lambda a: _axis(prefix, a)  # noqa: E731
        self.h_x = Motor(ax("HX") if hx_motor_pv is None else hx_motor_pv)
        self.h_gap = Motor(ax("HGap"))
        self.v_gap = Motor(ax("VGap"))
        self.h_x_enc = ScaledEncoder(ax("HXe"))
        self.h_gap_enc = ScaledEncoder(ax("HGape"))
        self.v_gap_enc = ScaledEncoder(ax("VGape"))
        self.add_readables([child for _, child in self.children()])
        super().__init__(name=name)


class SxnFoe(StandardReadable):
    """First Optical Enclosure (FOE) optics, common section: M1, M2 and grating."""

    def __init__(self, prefix: str = "XF:29ID1-OP:1", name: str = ""):
        self.m1 = FivePointMirror(f"{prefix}{{Mir:1}}")
        self.m2 = SineBarMirror(f"{prefix}{{Mir:2}}")
        self.grating = SineBarMirror(f"{prefix}{{Mir:Grt}}")
        super().__init__(name=name)


class SxnBranch(StandardReadable):
    """SXN optics downstream of the FOE: M3 and the exit slit."""

    def __init__(self, prefix: str = "XF:29ID1-OP:1", name: str = ""):
        # The nanoISM M3 piezo is on OP:1; the "future" one is on OP:2
        self.m3 = FivePointMirror(f"{prefix}{{Mir:3}}")
        self.m3_future_ry_fine = Motor(_axis("XF:29ID1-OP:2{Mir:3}", "Ryf"))
        self.exit_slit = ExitSlit(
            f"{prefix}{{Slt:1}}", hx_motor_pv=f"{prefix}{{Slt:1-Ax:HX}}Mtr"
        )
        self.exit_slit_future = ExitSlit("XF:29ID1-OP:2{Slt:1}")
        super().__init__(name=name)


class SxnOptics(StandardReadable):
    """All SXN (29-ID-1) optics: the common FOE followed by the SXN branch."""

    def __init__(self, name: str = ""):
        self.foe = SxnFoe()
        self.branch = SxnBranch()
        super().__init__(name=name)
