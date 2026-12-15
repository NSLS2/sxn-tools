# SXN acceptance tests

Workflows that check at the beamline what unit tests and the mock profile can not: the
real IOCs and their motor record configuration, the Redis and Tiled services, camera
IOCs writing files that Tiled serves, and how the hardware moves and stops. As at other
NSLS-II beamlines, they are scripts run by hand in the collection profile, with a person
in the loop.

## Running

Start the profile at the beamline:

```bash
BS_PROFILE=collection pixi run start
```

Then run each workflow in the session, in order:

```python
%run -i acceptance_tests/01-startup.py
```

Every check prints `PASS`, `FAIL`, `REVIEW` or `SKIP`, and each workflow ends with a
summary. It raises `AcceptanceError` at the end if any check failed. `REVIEW` lines
need a person: compare them with the CSS or EPS screens, or decide with the controls
engineer. Paste the output into the issue or pull request the test is for.

Runs are written to the active proposal with `purpose: acceptance test`. To find them:

```python
from tiled.queries import Eq

c.search(Eq("purpose", "acceptance test"))
```

## Workflows

| Workflow | Needs | Moves | Checks |
|---|---|---|---|
| `01-startup.py` | IOCs, Redis, Tiled | nothing | every device connects; `RE.md` is in Redis with the proposal; detector files go under the proposal's assets; the Tiled API key authenticates and does not expire within 30 days; the backup and JSON log directories are the deployed ones; the beam current suspender lets runs proceed in shutdown and maintenance; PPS shutter status |
| `02-axes.py` | motor IOCs | nothing | each motor record's units, velocity and soft limits; limit switches; setpoint against readback; encoders against their motors; slit gaps from the blades |
| `03-run-data-flow.py` | Redis, Tiled | nothing | a run's scan ID in Redis; the run in Tiled with its proposal metadata, baseline and the values the RunEngine emitted; no fallback to the backup directory; the JSON document log |
| `04-cameras.py` | camera IOCs, proposal assets directory | nothing | `cam1` acquiring in continuous mode, `CB1` reading the driver and `HDF1` reading `CB1`; the IOC writes the HDF5 file under the proposal; Tiled serves the frames; the frames differ |
| `05-motion.py` | the controls engineer | the axes in `acceptance_moves` | arrival within the deadband; encoders follow; physical direction; scan positions in Tiled; refusal past a soft limit; stopping on a pause |

`03-run-data-flow.py` counts `storage_ring` unless the session defines
`acceptance_detectors`, a list of readable devices. `04-cameras.py` uses every camera
unless the session defines `acceptance_cameras`.

## Safety

- `01` to `03` write nothing to EPICS. `04` sets up the HDF writer and triggers the
  cameras' `CB1` plugin, as any camera count does. None of them moves anything.
- `05` moves only the axes in `acceptance_moves`, each only after the operator types
  `yes`, with the responsible controls engineer present. Choose small steps; include
  mirrors and the grating only when the optics engineer agrees. For each motor it also
  commands a move just past a soft limit, which ophyd-async refuses before writing, and
  a pause partway through a move of at least 2 s.
- If `01` shows the beam current suspender tripped, e.g. the ring in setup or studies
  mode without beam, runs would wait for beam. `03` to `05` then stop at their first
  check. Ask the beamline scientist before clearing the suspenders for a no-beam test,
  and restart the profile afterwards.

Define the axes for `05-motion.py` in the session first, mapping each to a positive
step in its units:

```python
acceptance_moves = {
    m1_diag.yag: 0.5,
    exit_slit_1.h_gap: 0.01,
    m1_slits.horizontal_gap: 0.1,
    m1_slits.horizontal_center: 0.1,
}
%run -i acceptance_tests/05-motion.py
```

Axes can be motor records or slit gaps and centers. Only the hardware shows whether a
positive slit gap opens the slit, so the workflow asks the operator.

## Dry run in mock mode

After editing a workflow, run it in `BS_PROFILE=collection pixi run start --mock`.
Checks that need real services are skipped, and the mock devices fail the configuration
checks of `02` and the IOC checks of `04`, since they have no real configuration. `05`
skips the soft limit and stop checks: mock motors have no limits and move instantly. A
dry run checks the workflow, not the beamline.

## Not covered

The beam current suspender pausing and resuming a run on a real beam loss, and anything
that needs beam on the optics, need beam and are not covered by these workflows.
