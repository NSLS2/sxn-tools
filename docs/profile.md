# Collection profile

`sxn_tools.profiles.collection` is the Bluesky profile that starts the RunEngine,
connects the devices (storage ring, PPS shutters, slits, diagnostic screens, cameras,
electrometers, mirrors, grating, exit slits and thermocouples) and sets up callbacks.

Start it with pixi:

```bash
BS_PROFILE=collection pixi run -e terminal start
```

Add `--mock` to run with simulated devices and metadata, for example on a
development machine or in CI.

If the facility Tiled service is unreachable, use `--local-tiled` to keep live
devices, Redis metadata, and the normal detector file paths:

```bash
BS_PROFILE=collection pixi run -e terminal start --local-tiled
```

The profile reads these environment variables:

| Variable | Purpose |
|---|---|
| `BEAMLINE_ACRONYM` / `ENDSTATION_ACRONYM` | Beamline TLA (required) |
| `REDIS_HOST`, `REDIS_PORT` | Redis server for the RunEngine metadata |
| `BLUESKY_JSON_LOG_DIR` | Directory for JSON logs (defaults to `/var/log/bluesky`) |
| `TILED_BLUESKY_WRITING_API_KEY_<TLA>` | API key for writing runs to Tiled |

Runs are written to the `<tla>/raw` catalog (`sxn/raw`) on
`https://tiled.nsls2.bnl.gov`, so starting without either mock flag requires
that catalog and its writing API key. Runs that fail to write are backed up as JSON
Lines under `/nsls2/data/<tla>/shared/config/bluesky/tiled_backup`. In interactive
sessions `c` reads the same catalog. With `--mock` or `--local-tiled`, run documents
go to a temporary local Tiled catalog that `c` can read during the session. They
are not uploaded to the facility catalog; failed local writes are backed up under
`/tmp/bluesky-docs`.

## Baseline

Every run reads the storage ring, PPS shutters, slits, diagnostic screens, mirrors,
grating, exit slits and thermocouples (see [Devices](devices.md)) into its `baseline`
stream, once at the start and once at the end. The cameras are detectors and are not
part of the baseline.

While the devices connect, the profile prints one status line per device and records
which connected (`sxn_tools.utils.ConnectionRecorder`). Devices that did not connect
are left out of the baseline, so a down IOC does not fail every run, and the profile
prints them:

```text
Left out of the baseline (not connected): m1, grating
```

Restart the profile after the IOC is back to record those devices again.

## Thermocouple monitors

To also record the thermocouples continuously during runs, call
`monitor_thermocouples()`. Each of the 56 channels then becomes its own
`<channel>_monitor` stream, for example `thermocouples-gpio1_pos3_ch5_monitor`, in every
following run. `monitor_thermocouples(False)` turns this off again; it is off when the
profile starts.

## Electrometers

The NSLS-II electrometers are `nslsii.ophyd_async.devices.ContAcqQuadEM` step-scan
detectors with prefix `XF:29ID1-BI{RG:<rack>-EM:<n>}`: `em_a_1` to `em_a_3`,
`em_b_1` to `em_b_4` and `em_c_1`.

Acquisition keeps running between and during scans. Each trigger passes the next
complete block through the IOC's `CB1:` circular buffer and reads the mean of each
channel of that block from `CB1:Stats1:`. Events contain `<name>-current_1` to
`<name>-current_4` (hinted), `-sum_x`, `-sum_y`, `-sum_all`, `-diff_x`, `-diff_y`,
`-pos_x` and `-pos_y`.

```python
RE(bp.count([em_a_1], num=5))
```
