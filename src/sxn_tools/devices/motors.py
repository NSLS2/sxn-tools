"""Ophyd-Async motorized devices for the SXN (29-ID-1) beamline.

Every axis is an EPICS motor record named ``<system>{<component>-Ax:<axis>}Mtr``, for
example ``XF:29ID1-OP:1{Slt:1-Ax:HX}Mtr``. Virtual (pseudo) axes are motor records
computed by the controller. Encoder axes (``*e``) are motor records too, but read-only:
they are declared like motors, as `Encoder` annotations, and are not stage axes, so
moving a stage never writes to them.
"""

from typing import Annotated, Any, ClassVar, get_args, get_origin, get_type_hints

from nslsii.ophyd_async.devices import AxisSuffix, MotorizedStage
from ophyd_async.core import StandardReadable
from ophyd_async.core import StandardReadableFormat as Format
from ophyd_async.epics.core import epics_signal_r
from ophyd_async.epics.motor import Motor


class DiagnosticScreen(MotorizedStage):
    """Diagnostic with a YAG screen and a multilayer (ML) axis."""

    yag: Annotated[Motor, AxisSuffix("YaG")]
    ml: Motor


class M3Diagnostic(DiagnosticScreen):
    """M3 diagnostic screens plus the branch's absorber diagnostic element.

    The absorber axis lives under ``{Diag:Abs`` rather than ``{Diag:M3``, so axis
    suffixes include the component, e.g. ``XF:29ID1-OP:1{Diag:Abs-Ax:E}Mtr``.

    Parameters
    ----------
    prefix
        Branch system prefix, e.g. ``XF:29ID1-OP:1{Diag:``.
    """

    yag: Annotated[Motor, AxisSuffix("M3-Ax:YaG")]
    ml: Annotated[Motor, AxisSuffix("M3-Ax:ML")]
    absorber: Annotated[Motor, AxisSuffix("Abs-Ax:E")]

    def __init__(self, prefix: str, name: str = ""):
        super().__init__(prefix, name=name, append_ax=False)


class FivePointMirror(MotorizedStage):
    """Mirror on five steppers (``x1``, ``x2``, ``y1``, ``y2``, ``y3``).

    The virtual axes ``x``, ``y``, ``rx`` (yaw), ``ry`` (pitch) and ``rz`` (roll)
    drive the same five steppers, so move either the steppers or the virtual axes in
    one `set`, not both. ``ry_fine`` is the piezo fine pitch.

    Parameters
    ----------
    prefix : str
        Component prefix, e.g. ``"XF:29ID1-OP:1{Mir:3"``.
    name : str
        Name of the device.
    """

    x1: Motor
    x2: Motor
    y1: Motor
    y2: Motor
    y3: Motor
    x: Motor
    y: Motor
    rx: Annotated[Motor, AxisSuffix("Rx")]
    ry: Annotated[Motor, AxisSuffix("Ry")]
    rz: Annotated[Motor, AxisSuffix("Rz")]
    ry_fine: Annotated[Motor, AxisSuffix("Ryf")]


class Encoder(StandardReadable):
    """Read-only motor record used as an extra encoder of an axis.

    Reads like a `Motor` without a setpoint: the user readback (``.RBV``) is named
    after the device and hinted, and the units and scaling are configuration.

    Parameters
    ----------
    prefix : str
        Motor record name, e.g. ``"XF:29ID1-OP:1{Mir:2-Ax:Rxe}Mtr"``.
    name : str
        Name of the device.
    """

    def __init__(self, prefix: str, name: str = ""):
        with self.add_children_as_readables(Format.CONFIG_SIGNAL):
            self.motor_egu = epics_signal_r(str, prefix + ".EGU")
            self.motor_resolution = epics_signal_r(float, prefix + ".MRES")
            self.encoder_resolution = epics_signal_r(float, prefix + ".ERES")
            self.offset = epics_signal_r(float, prefix + ".OFF")
        with self.add_children_as_readables(Format.HINTED_SIGNAL):
            self.user_readback = epics_signal_r(float, prefix + ".RBV")
        super().__init__(name=name)

    def set_name(self, name: str, *, child_name_separator: str | None = None) -> None:
        """Name the readback after the encoder, as a motor's readback is."""
        super().set_name(name, child_name_separator=child_name_separator)
        self.user_readback.set_name(name)


class MotorizedStageWithEncoders(MotorizedStage):
    """`MotorizedStage` that also builds read-only `Encoder` axes from annotations.

    Encoders are declared like motors, e.g.
    ``x_enc: Annotated[Encoder, AxisSuffix("Xe")]``, and follow the same PV
    convention, but they are not in ``axes``: ``set``, ``locate`` and ``stop`` never
    touch them. Takes the same parameters as `MotorizedStage`.
    """

    _encoders: ClassVar[dict[str, tuple[type[Encoder], str]]] = {}

    def __init_subclass__(cls, **kwargs):
        """Collect the `Encoder` annotations and their PV axis components."""
        super().__init_subclass__(**kwargs)
        cls._encoders = {}
        for attr, hint in get_type_hints(cls, include_extras=True).items():
            hint, *metadata = (
                get_args(hint) if get_origin(hint) is Annotated else (hint,)
            )
            if isinstance(hint, type) and issubclass(hint, Encoder):
                suffixes = [m.suffix for m in metadata if isinstance(m, AxisSuffix)]
                cls._encoders[attr] = (hint, suffixes[-1] if suffixes else attr.upper())

    def __init__(
        self,
        prefix: str,
        name: str = "",
        motor_suffix: str = "}Mtr",
        append_ax: bool = True,
        **kwargs: Any,
    ):
        axis_prefix = prefix
        if append_ax and not prefix.endswith("-Ax:"):
            axis_prefix = f"{prefix}-Ax:"
        with self.add_children_as_readables():
            for attr, (encoder_cls, suffix) in self._encoders.items():
                setattr(self, attr, encoder_cls(f"{axis_prefix}{suffix}{motor_suffix}"))
        super().__init__(
            prefix, name=name, motor_suffix=motor_suffix, append_ax=append_ax, **kwargs
        )


class SineBarMirror(MotorizedStageWithEncoders):
    """Sine-bar pitch mirror or grating, with read-only pitch and X encoders.

    Parameters
    ----------
    prefix : str
        Component prefix without ``-Ax:``, e.g. ``"XF:29ID1-OP:1{Mir:2"``.
    name : str
        Name of the device.
    """

    rx_sinebar: Annotated[Motor, AxisSuffix("Rxsb")]
    rx_fine: Annotated[Motor, AxisSuffix("Rxf")]
    x: Motor
    rx_enc: Annotated[Encoder, AxisSuffix("Rxe")]
    x_enc: Annotated[Encoder, AxisSuffix("Xe")]


class ExitSlit(MotorizedStageWithEncoders):
    """Exit slit with horizontal position and gap, vertical gap and their encoders.

    Parameters
    ----------
    prefix : str
        Component prefix without ``-Ax:``, e.g. ``"XF:29ID1-OP:1{Slt:1"``.
    name : str
        Name of the device.
    """

    h_x: Annotated[Motor, AxisSuffix("HX")]
    h_gap: Annotated[Motor, AxisSuffix("HGap")]
    v_gap: Annotated[Motor, AxisSuffix("VGap")]
    h_x_enc: Annotated[Encoder, AxisSuffix("HXe")]
    h_gap_enc: Annotated[Encoder, AxisSuffix("HGape")]
    v_gap_enc: Annotated[Encoder, AxisSuffix("VGape")]
