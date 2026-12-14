# Collection profile

`sxn_tools.profiles.collection` is the Bluesky profile that starts the RunEngine,
connects the devices (storage ring, PPS shutters, slits, diagnostic screens, cameras,
mirrors, grating, exit slits and thermocouples) and sets up callbacks.

Start it with pixi:

```bash
BS_PROFILE=collection pixi run -e terminal start
```

Add `--mock` to run with simulated devices and metadata, for example on a
development machine or in CI.

The profile reads these environment variables:

| Variable | Purpose |
|---|---|
| `BEAMLINE_ACRONYM` / `ENDSTATION_ACRONYM` | Beamline TLA (required) |
| `REDIS_HOST`, `REDIS_PORT` | Redis server for the RunEngine metadata |
| `BLUESKY_JSON_LOG_DIR` | Directory for JSON logs (defaults to `/var/log/bluesky`) |
| `TILED_BLUESKY_WRITING_API_KEY_<TLA>` | API key for writing runs to Tiled |

Runs are written to the `<tla>/raw` catalog (`sxn/raw`) on
`https://tiled.nsls2.bnl.gov`, so starting the profile outside mock mode requires
that catalog and its writing API key. Runs that fail to write are backed up as JSON
Lines under `/nsls2/data/<tla>/shared/config/bluesky/tiled_backup`. In interactive
sessions `c` reads the same catalog. With `--mock`, runs go to a temporary local
Tiled server instead, which `c` reads.

## Baseline and monitors

Every run records the storage ring and the thermocouples (see [Devices](devices.md)) in
its `baseline` stream, read at the start and end of the run. If a GPIO IOC is
disconnected, the thermocouple baseline read fails and so does every run; remove the
device with `sd.baseline.remove(thermocouples)` until the IOC is back.

To also record the thermocouples continuously during runs, call
`monitor_thermocouples()`. Each of the 56 channels then becomes its own
`<channel>_monitor` stream, for example `thermocouples-gpio1_pos3_ch5_monitor`, in every
following run. `monitor_thermocouples(False)` turns this off again; it is off when the
profile starts.
