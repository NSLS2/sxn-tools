# Devices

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

## Fast shutters and filter wheels

Each branch has a fast shutter (`{Sh:Fast-Ax:E}`) and a filter wheel (`{Fltr:1-Ax:Rz}`,
in degrees) on MDrive steppers, for example `XF:29ID1-OP:1{Fltr:1-Ax:Rz}Mtr`. The
collection profile connects them as plain `Motor` instances (`fast_shutter_1`,
`fast_shutter_2`, `filter_wheel_1`, `filter_wheel_2`); filter wheels are moved by angle
until named filter positions are defined.

## Gate valves

`sxn_tools.devices.vacuum.GateValveStatus` reads a gate valve's position status
(`<prefix>Pos-Sts`) and has no writable signal: actuating a valve needs vacuum-group
approval. The status is read as the IOC's enum string under the device name, for
example `{"gv_diag_m1": {"value": "Closed", ...}}`; confirm the strings on the IOC
before code interprets them.

The valves are served by the shared 29-ID EPS IOC. The collection profile connects the
two shared valves `XF:29IDA-VA{Diag:1-GV:1}` and `{Mir:1-GV:1}`, and the 11 SXN valves:
`XF:29ID1-VA{Diag:M1-GV:1}`, `{Mir:2-GV:1}`, `{Diag:M2-GV:1}`, and on each branch
`XF:29ID1-VA:<n>` `{Mir:3-GV:1}`, `{PS:1-GV:1}`, `{PS:2-GV:1}`, plus `{Slt:1-GV:1}` and
`{GC:1-GV:1}` on branch 1.

```python
from sxn_tools.devices.vacuum import GateValveStatus

with init_devices():
    gv_diag_m1 = GateValveStatus("XF:29ID1-VA{Diag:M1-GV:1}")

RE(bps.rd(gv_diag_m1))
```
