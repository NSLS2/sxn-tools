# Commissioning plans

`sxn_tools.plans.commissioning` provides Bluesky plans for beamline commissioning:

| Plan | Does | Ends at |
|---|---|---|
| `align` | relative scan, then moves to the peak, center or edge | the target, or the start position if none is found |
| `knife_edge_scan` | relative scan of a slit blade; edge position and beam width from the derivative | the start position |
| `snapshot` | a single `count` of a camera with user metadata | |
| `mirror_pitch_scan` | relative scan of a mirror pitch axis | the start position |

```python
from sxn_tools.plans.commissioning import (
    align,
    knife_edge_scan,
    mirror_pitch_scan,
    snapshot,
)
```

## Alignment

`align(detector, motor, start, stop, num, target=...)` runs a `rel_scan` and analyzes
one detector field with `bluesky.callbacks.fitting.PeakStats`. The scan returns the
motor to its start position, then the motor moves to the target:

- `"peak"`: position of the signal maximum
- `"center"` (default): midpoint of the signal's half-maximum crossings
- `"edge"`: midpoint of the half-maximum crossings of the derivative around the
  steepest rising or falling edge

The motor stays at its start position if the target is not found: the signal range
(maximum minus minimum) must exceed `threshold`, and the peak (of the signal, or of
its derivative for `"edge"`) must fall to half maximum on both sides inside the scan.
A peak cut off by the end of the scan, a flat signal or one within `threshold` of the
dark current is not a target. The plan returns the position moved to, or `None`.

`field` selects the detector data field and defaults to the detector name, which is
the field of a signal or of a device whose reading is named after it. Pass it for
multi-field detectors.

```python
# Center M3 pitch on the beam; `detector` is any detector downstream with a scalar field
RE(align(detector, m3_1.ry, -0.05, 0.05, 41))
```

## Knife-edge scan

`knife_edge_scan(detector, blade, start, stop, num)` scans a slit blade or knife edge
through the beam. The derivative of the transmitted signal is the beam profile: its
half-maximum center is the edge (beam) position and its full width at half maximum is
the beam size. The plan returns an `EdgeStats(position, width)` in blade units, or
`None` under the same conditions as `align`, and leaves the blade at its start
position. If the scan crosses both edges of the beam, the steeper one is analyzed. To
leave a blade at the edge instead, use `align(..., target="edge")`.

## Camera snapshot

`snapshot(camera, md={...})` takes one frame in its own run, with `md` added to the
run start document:

```python
RE(snapshot(cam_a_1, md={"screen": "m1_diag.yag", "note": "first light"}))
```

## Mirror pitch scan

`mirror_pitch_scan(detectors, pitch, start, stop, num)` scans a pitch axis relative to
its position and returns it to the start: `ry` of a `FivePointMirror` (M1, M3) or
`rx_sinebar` of a `SineBarMirror` (M2, grating), in the axis units. Include the pitch
encoder, e.g. `m2.rx_enc`, in `detectors` to record it. Use `align` to move the pitch
to the best position instead.

```python
RE(mirror_pitch_scan([cam_a_2, m2.rx_enc], m2.rx_sinebar, -0.02, 0.02, 21))
```

## Queue server

The [collection profile](profile.md) imports these plans by name, so its queue server
offers them. Device parameters are annotated with
`bluesky.protocols` types (`Readable`, `NamedMovable`, `Sequence[Readable]`). Queue
server 0.0.27 maps them to its `__READABLE__` and `__MOVABLE__` types when it generates
the list of existing plans, so queued plans take device and subdevice names, and the
plans do not import `bluesky_queueserver`. For example:

```python
from bluesky_queueserver_api import BPlan

BPlan("snapshot", "cam_a_1", md={"note": "first light"})
BPlan("mirror_pitch_scan", ["cam_a_2", "m2.rx_enc"], "m2.rx_sinebar", -0.02, 0.02, 21)
```

`target` is validated against `"peak"`, `"center"` and `"edge"`, and `detectors` of
`mirror_pitch_scan` must be a list.
