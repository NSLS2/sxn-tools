# Motorized devices

`sxn_tools.devices.motors` provides ophyd-async devices built on
`nslsii.ophyd_async.devices.MotorizedStage`. Every axis is a motor record with PV
`<system>{<component>-Ax:<axis>}Mtr`, for example `XF:29ID1-OP:1{Slt:1-Ax:HX}Mtr`.
Virtual (pseudo) axes are motor records computed by the controller. Encoder axes (`*e`)
are read-only motor records. They are declared like motors, as `Encoder` annotations on
a `MotorizedStageWithEncoders`, but are not stage axes, so moving a stage never writes
to them. An `Encoder` reads like a motor without a setpoint: its readback (`.RBV`) is the
reading, and its units (`.EGU`), resolutions (`.MRES`, `.ERES`) and offset (`.OFF`) are
configuration.

Pass `mock=True` to `init_devices` to work without EPICS.

## Optics

| Class | Used for | Motor axes | Encoders |
|---|---|---|---|
| `FivePointMirror` | M1, M3 | steppers `x1`, `x2`, `y1`, `y2`, `y3`; virtual `x`, `y`, `rx`, `ry`, `rz`; piezo `ry_fine` | none |
| `SineBarMirror` | M2, grating | `rx_sinebar`, `x`; piezo `rx_fine` | `rx_enc`, `x_enc` |
| `ExitSlit` | Exit slits | `h_x`, `h_gap`, `v_gap` | `h_x_enc`, `h_gap_enc`, `v_gap_enc` |

The virtual axes of a `FivePointMirror` drive its five steppers, so move either the
steppers or the virtual axes in one `set`, not both.

The axes are served by the Power PMAC IOCs `rga1-ppmac2` (M1), `rga3-ppmac4` (M2 and
grating), `rga3-ppmac5` (branch 1 M3) and `rgb5-ppmac3` (both exit slits); each piezo
fine-pitch axis has its own `a-nfak` IOC. Branch 2 has only its M3 piezo,
`XF:29ID1-OP:2{Mir:3-Ax:Ryf}Mtr`, which the collection profile connects as a plain
`Motor`.

```python
import bluesky.plan_stubs as bps
from ophyd_async.core import init_devices

from sxn_tools.devices.motors import ExitSlit

with init_devices():
    exit_slit_1 = ExitSlit("XF:29ID1-OP:1{Slt:1")

RE(bps.mv(exit_slit_1.h_gap, 0.1))
```

## PGM energy

`sxn_tools.devices.pgm.PgmEnergy` is the photon energy axis, in eV. Setting it moves
the grating and M2 `rx_sinebar` axes concurrently to the angles of that energy at fixed
cff. Its reading is the energy from the `rx_enc` encoders, and `locate()` also returns
the energy of the `rx_sinebar` setpoints. The grating line density, diffraction order
and cff are configuration.

The physics is in `PgmGeometry`, which needs no EPICS. All angles are grazing angles in
radians: grating incidence `alpha`, diffraction `beta` and M2 `theta`, with
`cos(alpha) - cos(beta) = order * line_density * wavelength`,
`cff = sin(beta) / sin(alpha)` and `2 * theta = alpha + beta`. The energy read back
from the two angles does not depend on cff. `SXN_PGM` is the SXN design: 150 lines/mm
at the grating centre, first order, and cff 1.4057590097829877, which at 249.98 eV
gives `alpha` = 0.0390297 rad and `theta` = 0.0469548 rad.

The collection profile does not create a `PgmEnergy` yet, because the relation between
the grazing angles and the axes is not known. Each optic needs a `SineBarCalibration`:

| Field | Meaning |
|---|---|
| `motor` | `AngleMapping(scale, offset)` with `rx_sinebar = offset + scale * angle` |
| `encoder` | `AngleMapping(scale, offset)` with `rx_enc = offset + scale * angle` |
| `limits` | `(low, high)` range of `rx_sinebar`, in its units, that energy moves may command |

`scale` is in axis units per radian and is negative if the axis decreases as the grazing
angle grows; `offset` is the axis position at zero grazing angle. A move whose target is
outside either optic's `limits` raises `ValueError` and moves neither axis.

Before creating the device, confirm with the optics/controls engineer, for the grating
and for M2:

- the units of `rx_sinebar` (`XF:29ID1-OP:1{Mir:Grt-Ax:Rxsb}Mtr`,
  `XF:29ID1-OP:1{Mir:2-Ax:Rxsb}Mtr`) and of `rx_enc` (`...-Ax:Rxe}Mtr`), and that both
  are linear in the grazing angle; a sine-bar axis in actuator travel (proportional to
  the sine of the angle) needs a different mapping;
- the sign: whether each axis increases or decreases with the grazing angle;
- the offset: each axis's position at zero grazing angle, first from the alignment, then
  calibrated on known absorption edges with beam;
- the soft limits of `rx_sinebar` for energy moves.

Then add, in the profile's `init_devices` block after `m2` and `grating`, with the
confirmed numbers:

```python
from sxn_tools.devices.pgm import AngleMapping, PgmEnergy, SineBarCalibration

grating_calibration = SineBarCalibration(
    motor=AngleMapping(scale=GRATING_MOTOR_SCALE, offset=GRATING_MOTOR_OFFSET),
    encoder=AngleMapping(scale=GRATING_ENCODER_SCALE, offset=GRATING_ENCODER_OFFSET),
    limits=(GRATING_MOTOR_LOW, GRATING_MOTOR_HIGH),
)
m2_calibration = SineBarCalibration(
    motor=AngleMapping(scale=M2_MOTOR_SCALE, offset=M2_MOTOR_OFFSET),
    encoder=AngleMapping(scale=M2_ENCODER_SCALE, offset=M2_ENCODER_OFFSET),
    limits=(M2_MOTOR_LOW, M2_MOTOR_HIGH),
)
pgm_energy = PgmEnergy(grating, m2, grating_calibration, m2_calibration)
```

`PgmEnergy` reads and moves the existing `grating` and `m2` devices without renaming
them, so create it in the same `init_devices` block. Then `RE(bps.mv(pgm_energy, 500))`
selects 500 eV.

## Diagnostic screens

`DiagnosticScreen` is for screens with a YAG (`yag`, `YaG`) and a multilayer (`ml`,
`ML`) axis: Diag 1, M1, M2 and the branch 2 exit slit diagnostic. Each axis is an
MDrive stepper, for example `XF:29ID1-OP{Diag:M1-Ax:YaG}Mtr`.

`M3Diagnostic` groups each branch's M3 screens (`yag`, `ml`) with its absorber
diagnostic element (`absorber`, `{Diag:Abs-Ax:E}`). It takes the branch system prefix,
e.g. `M3Diagnostic("XF:29ID1-OP:1{Diag:")`.

Single-axis devices (the branch 1 exit slit YAG and PA Rz) are plain
`ophyd_async.epics.motor.Motor` instances in the collection profile.

```python
from sxn_tools.devices.motors import DiagnosticScreen

with init_devices():
    m1_diag = DiagnosticScreen("XF:29ID1-OP{Diag:M1")

RE(bps.mv(m1_diag.yag, 10))
```
