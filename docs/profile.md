# Collection profile

`sxn_tools.profiles.collection` is the Bluesky profile that starts the RunEngine,
connects the devices (storage ring, PPS shutters, slits, diagnostic screens, cameras,
electrometers, mirrors, grating, exit slits, GPIO couplers, fast shutters, filter wheels
and gate valve status) and sets up callbacks.

Start it with pixi:

```bash
BS_PROFILE=collection pixi run -e terminal start
```

Add `--mock` to run with simulated devices and metadata, for example on a
development machine or in CI. `BS_MOCK=1` does the same where arguments cannot reach
the profile, as in the queue server.

If the facility Tiled service is unreachable, use `--local-tiled` to keep live
devices, Redis metadata, and the normal detector file paths:

```bash
BS_PROFILE=collection pixi run -e terminal start --local-tiled
```

The `start` and `qs-backend` tasks preset `BEAMLINE_ACRONYM=SXN` and use
`xf29id1-sxn-redis1.nsls2.bnl.gov:6380` for RunEngine metadata. The queue needs a
separate Redis server without TLS on `localhost:6379`, including in mock mode.

The profile reads these environment variables:

| Variable | Purpose |
|---|---|
| `BEAMLINE_ACRONYM` / `ENDSTATION_ACRONYM` | Beamline TLA (required) |
| `BS_MOCK` | `1` for mock mode, `0` or unset otherwise; other values are an error |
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
grating, exit slits, GPIO couplers, filter wheels and gate valve statuses into its
`baseline` stream, once at the start and once at the end. Cameras and fast shutters are
not part of the baseline; boundary readings do not show shutter position during exposure.

While the devices connect, the profile prints one status line per device and records
which connected (`sxn_tools.utils.ConnectionRecorder`). Devices that did not connect
are left out of the baseline, so a down IOC does not fail every run, and the profile
prints them:

```text
Left out of the baseline (not connected): m1, grating
```

Restart the profile after the IOC is back to record those devices again.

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

## Queue server

The `qs` environment runs the profile in a
[Bluesky Queue Server](https://blueskyproject.io/bluesky-queueserver/). Start the RE
Manager, then optionally the HTTP server, from the repository root:

```bash
pixi run -e qs qs-backend   # RE Manager; loads the profile when the environment opens
pixi run -e qs qs-server    # HTTP server on localhost:60610
pixi run -e qs queue-monitor  # Graphical client; connects directly to the local manager
```

`qs-backend` loads `src/sxn_tools/profiles/collection.py` in the RE Worker each time
the environment is opened and sets `BEAMLINE_ACRONYM`. The worker inherits the
arguments of `start-re-manager`, so select mock mode with
`BS_MOCK=1 pixi run -e qs qs-backend`.

Defaults set by `qs-backend`:

| Setting | Value |
|---|---|
| Queue Redis | `localhost:6379` |
| Queue Redis key prefix | `sxn_mock` with `BS_MOCK=1`, otherwise `sxn_live` |
| 0MQ control address | `tcp://127.0.0.1:60615` |
| 0MQ info address (console output published) | `tcp://127.0.0.1:60625` |
| User group permissions | `src/sxn_tools/profiles/user_group_permissions.yaml` |
| Existing plans and devices | `.qserver/<mode>/existing_plans_and_devices.yaml` (`mock` or `live`) |

Arguments after the task name are appended to `start-re-manager`, and a repeated
option overrides the default, for example
`pixi run -e qs qs-backend --redis-addr localhost:60700 --zmq-control-addr tcp://127.0.0.1:60715`.
The 0MQ sockets are unauthenticated, so they listen only on the loopback interface by
default; `qs-server` is the network-facing frontend. It connects to
`tcp://localhost:60615` and `tcp://localhost:60625`; to change that, point
`QSERVER_HTTP_SERVER_CONFIG` at a config file with a `qserver_zmq_configuration`
section. Set `QSERVER_HTTP_SERVER_SINGLE_USER_API_KEY` to choose its API key; otherwise
it generates one at startup.

The queue offers the plans that the profile imports by name (`count`, `scan`,
`rel_scan`, `grid_scan`, `list_scan`, `mv`, `mvr`) and the devices it creates.
`user_group_permissions.yaml` defines two groups: `root` filters plans and devices for
every group and excludes the PPS shutters, which are never operated from the queue;
`primary` (beamline staff) may use all remaining plans and devices but no function
execution.

On every environment open the RE Manager rewrites
`.qserver/<mode>/existing_plans_and_devices.yaml` from the profile
(`--update-existing-plans-devices ENVIRONMENT_OPEN`). The file is not checked in; it
lets the manager validate queue items while no environment is open, and is empty until
the environment is first opened.

A minimal session with the Python client, after `BS_MOCK=1 pixi run -e qs qs-backend`:

```python
from bluesky_queueserver_api import BPlan
from bluesky_queueserver_api.zmq import REManagerAPI

RM = REManagerAPI(zmq_control_addr="tcp://127.0.0.1:60615")
RM.environment_open()
RM.wait_for_idle(timeout=180)
added = RM.item_add(BPlan("count", ["m1_diag"], num=2), user="me", user_group="primary")
RM.queue_start()
RM.wait_for_idle(timeout=120)
uid = added["item"]["item_uid"]
item = next(i for i in RM.history_get()["items"] if i["item_uid"] == uid)
print(item["result"]["exit_status"], item["result"]["run_uids"])  # completed [...]
RM.environment_close()
RM.wait_for_idle(timeout=60)
RM.close()
```
