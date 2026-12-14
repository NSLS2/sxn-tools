"""Photon energy of the SXN (29-ID-1) plane-grating monochromator (PGM).

All angles are grazing angles in radians: ``alpha`` is the incidence angle on the
grating, ``beta`` its diffraction angle and ``theta`` the angle of the plane mirror M2
in front of it. The grating equation is
``cos(alpha) - cos(beta) = order * line_density * wavelength``, the fixed-focus
constant is ``cff = sin(beta) / sin(alpha)``, and M2 deflects the beam by as much as
the grating does, so ``2 * theta = alpha + beta``.

`PgmGeometry` holds this math and needs no EPICS. `PgmEnergy` is the energy axis: it
moves the grating and M2 ``rx_sinebar`` axes and reads the energy back from their
``rx_enc`` encoders, through a `SineBarCalibration` per optic.
"""

import asyncio
import math
from dataclasses import dataclass
from typing import NamedTuple

from bluesky.protocols import Locatable, Location, Stoppable
from ophyd_async.core import (
    AsyncStatus,
    SignalR,
    StandardReadable,
    derived_signal_r,
    soft_signal_r_and_setter,
)
from ophyd_async.core import StandardReadableFormat as Format

from sxn_tools.devices.motors import SineBarMirror

HC = 6.626_070_15e-34 * 299_792_458 / 1.602_176_634e-19
"""Planck constant times the speed of light, in eV m.

From the exact SI defining constants h, c and e (CODATA 2018).
"""


class PgmAngles(NamedTuple):
    """Grazing angles of the grating and M2, in radians."""

    alpha: float
    """Grazing incidence angle on the grating."""
    theta: float
    """Grazing angle of M2."""

    @property
    def beta(self) -> float:
        """Grazing diffraction angle of the grating."""
        return 2 * self.theta - self.alpha


@dataclass(frozen=True)
class PgmGeometry:
    """Grating constants and fixed-focus constant of a PGM.

    Attributes
    ----------
    line_density : float
        Groove density at the grating centre, in lines per mm.
    order : int
        Positive (inside) diffraction order, so that ``beta > alpha``.
    cff : float
        Fixed-focus constant ``sin(beta) / sin(alpha)``, greater than 1.

    Examples
    --------
    >>> geometry = PgmGeometry(line_density=150.0, order=1, cff=1.4)
    >>> round(geometry.energy(*geometry.angles(500.0)), 9)
    500.0
    """

    line_density: float
    order: int
    cff: float

    def angles(self, energy: float) -> PgmAngles:
        """Grating and M2 grazing angles that select ``energy`` (eV) at this cff."""
        # x = cos(alpha) - cos(beta); with cos(beta)^2 = 1 - cff^2 sin(alpha)^2 this
        # is a quadratic in cos(alpha). Its root below 1, written as 1 - cos(alpha)
        # without cancellation:
        x = self._lines_per_m * HC / energy
        cff2_minus_1 = self.cff**2 - 1
        one_minus_cos_alpha = (
            x * (2 - x) / (cff2_minus_1 + x + math.hypot(self.cff * x, cff2_minus_1))
        )
        alpha = 2 * math.asin(math.sqrt(one_minus_cos_alpha / 2))
        beta = math.asin(self.cff * math.sin(alpha))
        return PgmAngles(alpha=alpha, theta=(alpha + beta) / 2)

    def energy(self, alpha: float, theta: float) -> float:
        """Energy (eV) selected by grating angle ``alpha`` and M2 angle ``theta``.

        Follows from the grating equation alone, so it does not depend on cff.
        """
        # cos(alpha) - cos(beta) with beta = 2 theta - alpha, free of cancellation
        cos_difference = 2 * math.sin(theta) * math.sin(theta - alpha)
        return self._lines_per_m * HC / cos_difference

    @property
    def _lines_per_m(self) -> float:
        return self.order * self.line_density * 1e3


SXN_PGM = PgmGeometry(line_density=150.0, order=1, cff=1.4057590097829877)
"""SXN PGM: VLS grating with 150 lines/mm at its centre, first order.

The cff is the SXN design value used at 249.98 eV in the beamline's SRW model.
"""


@dataclass(frozen=True)
class AngleMapping:
    """Linear map ``position = offset + scale * angle`` of a grazing angle to an axis.

    Attributes
    ----------
    scale : float
        Axis units per radian of grazing angle, negative if the axis position
        decreases as the grazing angle grows.
    offset : float
        Axis position at zero grazing angle, in axis units.
    """

    scale: float
    offset: float

    def position(self, angle: float) -> float:
        """Axis position for a grazing angle in radians."""
        return self.offset + self.scale * angle

    def angle(self, position: float) -> float:
        """Grazing angle in radians for an axis position."""
        return (position - self.offset) / self.scale


@dataclass(frozen=True)
class SineBarCalibration:
    """Relation between a `SineBarMirror`'s grazing angle and its pitch axes.

    Attributes
    ----------
    motor : AngleMapping
        Grazing angle to ``rx_sinebar`` motor position.
    encoder : AngleMapping
        Grazing angle to ``rx_enc`` encoder reading.
    limits : tuple[float, float]
        Lowest and highest ``rx_sinebar`` position an energy move may command, in
        motor units.
    """

    motor: AngleMapping
    encoder: AngleMapping
    limits: tuple[float, float]

    def motor_position(self, angle: float) -> float:
        """``rx_sinebar`` position for a grazing angle in radians.

        Raises
        ------
        ValueError
            If the position is outside `limits`.
        """
        position = self.motor.position(angle)
        low, high = self.limits
        if not low <= position <= high:
            msg = (
                f"rx_sinebar position {position} for grazing angle {angle} rad is "
                f"outside the limits [{low}, {high}]"
            )
            raise ValueError(msg)
        return position


def _energy_signal(
    geometry: PgmGeometry,
    grating: SignalR[float],
    grating_mapping: AngleMapping,
    m2: SignalR[float],
    m2_mapping: AngleMapping,
) -> SignalR[float]:
    """Energy derived from a grating and an M2 position signal."""

    def energy(grating_position: float, m2_position: float) -> float:
        return geometry.energy(
            grating_mapping.angle(grating_position), m2_mapping.angle(m2_position)
        )

    return derived_signal_r(
        energy, derived_units="eV", grating_position=grating, m2_position=m2
    )


class PgmEnergy(StandardReadable, Locatable[float], Stoppable):
    """Photon energy (eV) of the PGM, moving the grating and M2 together at fixed cff.

    ``set`` moves the grating and M2 ``rx_sinebar`` axes concurrently to the angles
    of the requested energy; if either target is outside its calibration limits,
    neither axis moves. The reading, ``user_readback``, is the energy from the
    ``rx_enc`` encoders, which does not depend on cff; ``user_setpoint`` is the
    energy of the ``rx_sinebar`` setpoints. The geometry is configuration.

    The grating and M2 remain separate devices, which this one does not connect or
    rename: connect them in the same ``init_devices`` block or before.

    Parameters
    ----------
    grating : SineBarMirror
        The grating.
    m2 : SineBarMirror
        The plane mirror M2.
    grating_calibration : SineBarCalibration
        Grating angle ``alpha`` to the grating's pitch axes.
    m2_calibration : SineBarCalibration
        M2 angle ``theta`` to M2's pitch axes.
    geometry : PgmGeometry
        Grating constants and cff.
    name : str
        Name of the device.
    """

    def __init__(
        self,
        grating: SineBarMirror,
        m2: SineBarMirror,
        grating_calibration: SineBarCalibration,
        m2_calibration: SineBarCalibration,
        geometry: PgmGeometry = SXN_PGM,
        name: str = "",
    ):
        self._geometry = geometry
        # A tuple, so the axes are not adopted as children of this device
        self._axes = (
            (grating.rx_sinebar, grating_calibration),
            (m2.rx_sinebar, m2_calibration),
        )
        with self.add_children_as_readables(Format.HINTED_SIGNAL):
            self.user_readback = _energy_signal(
                geometry,
                grating.rx_enc.user_readback,
                grating_calibration.encoder,
                m2.rx_enc.user_readback,
                m2_calibration.encoder,
            )
        with self.add_children_as_readables(Format.CONFIG_SIGNAL):
            self.line_density, _ = soft_signal_r_and_setter(
                float, geometry.line_density, units="1/mm"
            )
            self.order, _ = soft_signal_r_and_setter(int, geometry.order)
            self.cff, _ = soft_signal_r_and_setter(float, geometry.cff)
        self.user_setpoint = _energy_signal(
            geometry,
            grating.rx_sinebar.user_setpoint,
            grating_calibration.motor,
            m2.rx_sinebar.user_setpoint,
            m2_calibration.motor,
        )
        super().__init__(name=name)

    def set_name(self, name: str, *, child_name_separator: str | None = None) -> None:
        """Name the readback after the device, as a motor's readback is."""
        super().set_name(name, child_name_separator=child_name_separator)
        self.user_readback.set_name(name)

    @AsyncStatus.wrap
    async def set(self, value: float) -> None:
        """Move the grating and M2 together to select ``value`` eV.

        Raises
        ------
        ValueError
            If either ``rx_sinebar`` target is outside its calibration limits; then
            neither axis moves.
        """
        angles = self._geometry.angles(value)
        (grating, grating_calibration), (m2, m2_calibration) = self._axes
        # Both targets are checked before either axis moves
        grating_target = grating_calibration.motor_position(angles.alpha)
        m2_target = m2_calibration.motor_position(angles.theta)
        await asyncio.gather(grating.set(grating_target), m2.set(m2_target))

    async def locate(self) -> Location[float]:
        """Return the energies of the motor setpoints and of the encoders."""
        setpoint, readback = await asyncio.gather(
            self.user_setpoint.get_value(), self.user_readback.get_value()
        )
        return Location(setpoint=setpoint, readback=readback)

    async def stop(self, *, success: bool = False) -> None:
        """Stop both axes, so pausing or aborting the RunEngine stops a move."""
        await asyncio.gather(*(axis.stop(success=success) for axis, _ in self._axes))
