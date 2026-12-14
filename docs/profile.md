# Collection profile

`sxn_tools.profiles.collection` is the Bluesky profile that starts the RunEngine,
connects the devices (storage ring, PPS shutters, slits, diagnostic screens, cameras,
electrometers, mirrors, grating and exit slits) and sets up callbacks.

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

## Electrometers

The NSLS-II electrometers (`nsls2em-*` IOCs on `xf29id1-inst-ioc1`) are
`nslsii.ophyd_async.devices.ContAcqQuadEM` step-scan detectors with prefix
`XF:29ID1-BI{RG:<rack>-NSLS2EM:<n>}`: `em_a_1` to `em_a_3`, `em_b_1` to `em_b_4` and
`em_c_1`.

Acquisition keeps running between and during scans. Each trigger passes the next
complete block through the IOC's `CB1:` circular buffer and reads the mean of each
channel of that block from `CB1:Stats1:`. Events contain `<name>-current_1` to
`<name>-current_4` (hinted), `-sum_x`, `-sum_y`, `-sum_all`, `-diff_x`, `-diff_y`,
`-pos_x` and `-pos_y`.

The device never starts acquisition or changes the averaging time, so before a scan:

- the IOC must acquire with `AcquireMode` `Continuous`, otherwise `prepare` raises;
- a requested exposure time must equal `AveragingTime`, which sets the block length;
- the IOC must load `CB1:` and `CB1:Stats1:`. The `nsls2em` role of
  `nsls2.ioc_deploy` adds them since December 2026, so IOCs deployed earlier need a
  redeploy. Staging raises if `CB1:` does not read the all-channels block (NDArray
  address 14).

```python
RE(bp.count([em_a_1], num=5))
```
