# Optics devices

`sxn_tools.devices.optics` provides ophyd-async devices for the SXN optics. The
layout follows the *Motion axis summary* of the actuator/controller list: axes are
grouped per optical component, and every axis PV is
`<component prefix>Ax:<axis>`, for example `XF:29ID1-OP:1{Mir:1}Ax:X1`.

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

:::{list-table}
:header-rows: 1

- - Type
  - Implementation
- - Stepper, piezo, virtual (pseudo) axis
  - `ophyd_async.epics.motor.Motor`
- - Scaled encoder (`*e` axes)
  - `ScaledEncoder`, read-only readback
:::

## Components

:::{list-table}
:header-rows: 1

- - Class
  - Used for
  - Axes
- - `FivePointMirror`
  - M1, M3
  - `x1`, `x2`, `y1`, `y2`, `y3`; virtual `x`, `y`, `rx`, `ry`, `rz`; piezo `ry_fine`
- - `SineBarMirror`
  - M2, grating
  - `rx_sinebar`, `x`, `rx_fine` (piezo); encoders `rx_enc`, `x_enc`
- - `ExitSlit`
  - Exit slit
  - `h_x`, `h_gap`, `v_gap`; encoders `h_x_enc`, `h_gap_enc`, `v_gap_enc`
:::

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
