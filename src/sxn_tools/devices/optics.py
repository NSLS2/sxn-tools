"""Ophyd-Async devices for the SXN/ARI beamline optics.

The layout follows the ``Motion axis summary`` sheet of the actuator/controller
list. Every axis PV is ``<component prefix>Ax:<axis>``, e.g.
``XF:29ID1-OP:1{Mir:1}Ax:X1``. Axes are grouped per optical component:

* steppers and piezos are :class:`~ophyd_async.epics.motor.Motor` records,
* ``*e`` axes are read-only scaled encoders (:class:`ScaledEncoder`),
* virtual (pseudo) axes are also motor records, implemented in the controller.
"""

from ophyd_async.core import StandardReadable
from ophyd_async.core import StandardReadableFormat as Format
from ophyd_async.epics.core import epics_signal_r
from ophyd_async.epics.motor import Motor


def _axis(prefix: str, axis: str) -> str:
    return f"{prefix}Ax:{axis}"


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
        super().__init__(name=name)


class ExitSlit(StandardReadable):
    """Exit slit with horizontal X/gap, vertical gap and their encoders.

    Used for the SXN exit slit (both nanoISM and future configurations).
    """

    def __init__(self, prefix: str, name: str = ""):
        ax = lambda a: _axis(prefix, a)  # noqa: E731
        self.h_x = Motor(ax("HX"))
        self.h_gap = Motor(ax("HGap"))
        self.v_gap = Motor(ax("VGap"))
        self.h_x_enc = ScaledEncoder(ax("HXe"))
        self.h_gap_enc = ScaledEncoder(ax("HGape"))
        self.v_gap_enc = ScaledEncoder(ax("VGape"))
        super().__init__(name=name)


class AriHorizontalExitSlit(StandardReadable):
    """ARI horizontal exit slit: X, gap, roll and encoders."""

    def __init__(self, prefix: str, name: str = ""):
        ax = lambda a: _axis(prefix, a)  # noqa: E731
        self.x = Motor(ax("HX"))
        self.gap = Motor(ax("HGap"))
        self.rz = Motor(ax("HRz"))
        self.x_enc = ScaledEncoder(ax("HXe"))
        self.gap_enc = ScaledEncoder(ax("HGape"))
        self.rz_enc = ScaledEncoder(ax("HRze"))
        super().__init__(name=name)


class AriVerticalExitSlit(StandardReadable):
    """ARI vertical exit slit: gap, roll and encoders."""

    def __init__(self, prefix: str, name: str = ""):
        ax = lambda a: _axis(prefix, a)  # noqa: E731
        self.gap = Motor(ax("VGap"))
        self.rz = Motor(ax("VRz"))
        self.gap_enc = ScaledEncoder(ax("VGape"))
        self.rz_enc = ScaledEncoder(ax("VRze"))
        super().__init__(name=name)


class AriM3(StandardReadable):
    """ARI M3: X stepper, encoder-only pitch/roll and a fine pitch piezo."""

    def __init__(self, prefix: str, name: str = ""):
        ax = lambda a: _axis(prefix, a)  # noqa: E731
        self.x = Motor(ax("X"))
        self.x_enc = ScaledEncoder(ax("Xe"))
        self.ry_enc = ScaledEncoder(ax("Rye"))
        self.rz_enc = ScaledEncoder(ax("Rze"))
        self.ry_fine = Motor(ax("Ryf"))
        super().__init__(name=name)


class AriM4(StandardReadable):
    """ARI M4 (RIXS or ARPES branch): three Y steppers with virtual axes."""

    def __init__(self, prefix: str, name: str = "", piezo_axis: str = "Rxf"):
        ax = lambda a: _axis(prefix, a)  # noqa: E731
        self.y1 = Motor(ax("Y1"))
        self.y2 = Motor(ax("Y2"))
        self.y3 = Motor(ax("Y3"))
        # Virtual axes
        self.y = Motor(ax("Y"))
        self.rx = Motor(ax("Rx"))  # pitch
        self.rz = Motor(ax("Rz"))  # roll
        # The ARPES piezo is listed as axis ``Ryf`` in the controller sheet
        # although it is named "Rx Fine".
        self.rx_fine = Motor(ax(piezo_axis))
        super().__init__(name=name)


class SxnOptics(StandardReadable):
    """All SXN (29ID1) optics."""

    def __init__(self, prefix: str = "XF:29ID1-OP:1", name: str = ""):
        self.m1 = FivePointMirror(f"{prefix}{{Mir:1}}")
        self.m2 = SineBarMirror(f"{prefix}{{Mir:2}}")
        self.grating = SineBarMirror(f"{prefix}{{Mir:Grt}}")
        # nanoISM M3 piezo is on OP:1; the "future" one is on OP:2
        self.m3 = FivePointMirror(f"{prefix}{{Mir:3}}")
        self.m3_future_ry_fine = Motor(_axis("XF:29ID1-OP:2{Mir:3}", "Ryf"))
        self.exit_slit = ExitSlit(f"{prefix}{{Slt:1}}")
        self.exit_slit_future = ExitSlit("XF:29ID1-OP:2{Slt:1}")
        super().__init__(name=name)


class AriOptics(StandardReadable):
    """All ARI (29ID2) optics."""

    def __init__(self, prefix: str = "XF:29ID2-OP:1", name: str = ""):
        self.m1 = FivePointMirror(f"{prefix}{{Mir:1}}")
        self.m2 = SineBarMirror(f"{prefix}{{Mir:2}}")
        self.grating = SineBarMirror(f"{prefix}{{Mir:Grt}}")
        self.exit_slit_h = AriHorizontalExitSlit(f"{prefix}{{Slt:H}}")
        self.exit_slit_v = AriVerticalExitSlit(f"{prefix}{{Slt:V}}")
        self.m3 = AriM3(f"{prefix}{{Mir:3}}")
        self.m4_rixs = AriM4("XF:29ID2D-OP:1{Mir:4}")
        self.m4_arpes = AriM4("XF:29ID2D-OP:2{Mir:4}", piezo_axis="Ryf")
        super().__init__(name=name)
