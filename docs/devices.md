# Optics devices

`sxn_tools.devices.optics` provides ophyd-async devices for the SXN optics. The
layout follows the *Motion axis summary* of the actuator/controller list: axes are
grouped per optical component. Most axis PVs use `<component prefix>Ax:<axis>`,
for example `XF:29ID1-OP:1{Mir:1}Ax:X1`. The nanoISM exit slit's `h_x` motor
uses `XF:29ID1-OP:1{Slt:1-Ax:HX}Mtr`.

## Structure

The optics are shared up to the First Optical Enclosure (FOE) and split after it.

```{mermaid}
flowchart LR
    SxnOptics --> foe[SxnFoe]
    SxnOptics --> branch[SxnBranch]
    foe --> m1[m1: FivePointMirror]
    foe --> m2[m2: SineBarMirror]
    foe --> grating[grating: SineBarMirror]
    branch --> m3[m3: FivePointMirror]
    branch --> slit[exit_slit: ExitSlit]
    branch --> slitf[exit_slit_future: ExitSlit]
```

## Axis types

| Type | Implementation |
|---|---|
| Stepper, piezo, virtual (pseudo) axis | `ophyd_async.epics.motor.Motor` |
| Scaled encoder (`*e` axes) | `ScaledEncoder`, read-only readback |

## Components

| Class | Used for | Axes |
|---|---|---|
| `FivePointMirror` | M1, M3 | `x1`, `x2`, `y1`, `y2`, `y3`; virtual `x`, `y`, `rx`, `ry`, `rz`; piezo `ry_fine` |
| `SineBarMirror` | M2, grating | `rx_sinebar`, `x`, `rx_fine` (piezo); encoders `rx_enc`, `x_enc` |
| `ExitSlit` | Exit slit | `h_x`, `h_gap`, `v_gap`; encoders `h_x_enc`, `h_gap_enc`, `v_gap_enc` |

## Usage

```python
import bluesky.plan_stubs as bps
from ophyd_async.core import init_devices

from sxn_tools.devices.optics import SxnOptics

with init_devices():
    sxn = SxnOptics()

RE(bps.mv(sxn.foe.m1.ry, 0.5))
```

Pass `mock=True` to `init_devices` to work without EPICS.

# Diagnostic screens

`sxn_tools.devices.motors` provides `DiagnosticScreen`, built on
`nslsii.ophyd_async.devices.MotorizedStage`, for screens with a YAG (`yag`, `YaG`) and a
multilayer (`ml`, `ML`) axis: Diag 1, M1, M2 and the branch 2 exit slit diagnostic.
Each axis is an MDrive stepper with PV `<prefix>-Ax:<axis>}Mtr`, for example
`XF:29ID1-OP{Diag:M1-Ax:YaG}Mtr`.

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
