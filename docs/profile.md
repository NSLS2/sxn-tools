# Collection profile

`sxn_tools.profiles.collection` is the Bluesky profile that starts the RunEngine,
connects the devices (storage ring, PPS shutters, slits, diagnostic screens, cameras,
mirrors, grating and exit slits) and sets up callbacks.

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

## Preflight check

Run `preflight()` first thing on the first test day, and after any IOC or Tiled
change. It moves, sets and writes nothing: it connects, reads and asks the Tiled
server about its API key. It prints one line per check, grouped by section, ending in
a summary, and returns a `sxn_tools.preflight.PreflightReport` (`report.ok`,
`report.failures`).

With `--mock`, for example, it prints:

```text
Device connections
  [skip] all devices  mock mode
Camera IOCs
  [FAIL] cam_a_1 cam1              Single, not acquiring, must be Continuous and acquiring
  [ ok ] cam_a_1 CB1:NDArrayPort   '', the driver port
  [ ok ] cam_a_1 HDF1:NDArrayPort  '', the CB port
...
RunEngine metadata
  [ ok ] cycle         '2026-3'
  [ ok ] data_session  'pass-123456'
Tiled
  [ ok ] API key for http://127.0.0.1:35837/api/v1/metadata/  single-user server grants every scope
  [ ok ] backup directory /tmp/bluesky-docs                   writable
Preflight failed 4 of 18 checks.
```

It checks:

- **Device connections:** every device in the session connects. Devices that failed
  when the profile loaded are retried; a failure lists the unreachable PVs.
- **Camera IOCs** (connected `ContAcqDetector` cameras): `cam1` acquires in Continuous
  image mode, `CB1:NDArrayPort` is the driver's port, and `HDF1:NDArrayPort` is the
  `CB1` port. ophyd-async checks the first two only when a plan stages the camera and
  never checks the third; without it, files hold every frame instead of only the gated
  ones.
- **Electrometer IOCs:** each of the eight NSLS2EM IOCs (`XF:29ID1-BI{RG:A-NSLS2EM:1}`
  to `:3`, `{RG:B-NSLS2EM:1}` to `:4`, `{RG:C-NSLS2EM:1}`) serves the `CB1:Stats1:`
  plugin, by connecting to its `MeanValue_RBV`. IOCs deployed before
  `nsls2.ioc_deploy` `6133e93` do not.
- **RunEngine metadata:** `RE.md` has a non-empty `cycle` and `data_session`, which
  file-writing detectors need to build their paths. Set them by syncing the proposal.
- **Tiled:** the writing API key, limited to its principal's roles, has the scopes
  `TiledWriter` needs on `sxn/raw` (`create:node`, `write:metadata`, `write:data`,
  and `register` for camera files). Access tags on the catalog, which can still deny
  writes, are not checked. The backup directory is writable, or can be created.

With `--mock`, connections are not checked (reconnecting a mock device resets it), and
the cameras fail until their simulated drivers acquire continuously.
