"""Acceptance workflow 01: the profile's services and connections. Read-only.

Run in the collection profile started at the beamline::

    %run -i acceptance_tests/01-startup.py

Checks that every device connects, that RE.md lives in Redis with the proposal
metadata that detector file paths need, where detector files will go, that the Tiled
API key authenticates and does not expire soon, that the Tiled backup and JSON log
directories are the deployed ones, and whether the beam current suspender would hold
runs in the ring's present mode. Moves nothing and writes nothing.
"""
# pyright: reportUndefinedVariable=false

import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath

if (_here := str(Path(__file__).parent)) not in sys.path:
    sys.path.insert(0, _here)

from acceptance_helpers import (
    Checklist,
    connection_errors,
    describe_error,
    get_values,
    top_level_devices,
)
from nslsii.ophyd_async.devices import PPSShutter
from nslsii.ophyd_async.devices.machine import NSLS2OpsMode
from nslsii.suspenders import BeamCurrentSuspender
from nslsii.utils import open_redis_client
from redis_json_dict.redis_json_dict import RedisJSONDict


def workflow() -> None:
    """Check the profile's services and connections."""
    checks = Checklist("01 startup and services")
    devices = top_level_devices(globals())

    checks.section("Profile")
    checks.check("Profile runs against the beamline, not --mock", not MOCK)
    checks.check("Beamline acronym", TLA == "SXN", TLA)
    versions = RE.md.get("versions", {})
    checks.check(
        "RE.md records package versions",
        "sxn_tools" in versions,
        ", ".join(f"{name} {version}" for name, version in sorted(versions.items())),
    )

    checks.section("Device connections")
    errors = connection_errors(devices, mock=MOCK)
    if MOCK:
        checks.skip("Device connections", "mock devices are not reconnected")
    for name in sorted(devices):
        if name in errors:
            checks.check(name, False, describe_error(errors[name]))
        elif not MOCK:
            checks.check(name, True)

    checks.section("RunEngine metadata")
    for key in ("cycle", "data_session", "proposal"):
        checks.check(f"RE.md has {key}", bool(RE.md.get(key)), str(RE.md.get(key)))
    if MOCK:
        checks.skip("RE.md is stored in Redis", "mock metadata is in memory")
    elif checks.check(
        "RE.md is stored in Redis",
        isinstance(RE.md, RedisJSONDict),
        type(RE.md).__name__,
    ):
        other = RedisJSONDict(open_redis_client(redis_ssl=True), "")
        keys = ("cycle", "data_session", "scan_id")
        differing = [key for key in keys if other.get(key) != RE.md.get(key)]
        checks.check(
            "A second Redis client reads the same metadata",
            not differing,
            f"differ: {', '.join(differing)}" if differing else ", ".join(keys),
        )

    checks.section("Detector file location")
    ok, info = checks.attempt(
        "path_provider gives a directory for a detector",
        lambda: path_provider("acceptance"),
    )
    if MOCK:
        checks.skip("Detector files go to the proposal", "mock files go under /tmp")
    elif ok and info is not None:
        assets = PurePosixPath(
            f"/nsls2/data/{TLA.lower()}/proposals/{RE.md['cycle']}"
            f"/{RE.md['data_session']}/assets"
        )
        checks.check(
            "Detector files go under the proposal's assets directory",
            PurePosixPath(info.directory_path).is_relative_to(assets),
            str(info.directory_path),
        )
        if Path("/nsls2/data").is_dir():
            checks.check(
                "The proposal's assets directory exists",
                Path(assets).is_dir(),
                str(assets),
            )
        else:
            checks.skip(
                "The proposal's assets directory exists", "/nsls2/data not mounted"
            )

    checks.section("Tiled")
    checks.check("Reading client c is defined", "c" in globals())
    if MOCK:
        checks.skip("Tiled API key", "mock Tiled is a local server without keys")
    else:
        checks.check(
            "Writing client uses the <tla>/raw catalog",
            str(tiled_writing_client.uri).rstrip("/").endswith(f"/{TLA.lower()}/raw"),
            str(tiled_writing_client.uri),
        )
        context = tiled_writing_client.context
        ok, principal = checks.attempt("Tiled API key authenticates", context.whoami)
        if ok and principal is not None:
            ids = [i.get("id") for i in principal.get("identities", [])]
            checks.review("API key principal", f"{principal.get('type')} {ids}")
        ok, key = checks.attempt("Tiled reports the API key", context.which_api_key)
        if ok and key is not None:
            checks.review("API key scopes", str(key.get("scopes")))
            expiry = key.get("expiration_time")
            expires = None if expiry is None else datetime.fromisoformat(str(expiry))
            if expires is not None and expires.tzinfo is None:
                expires = expires.replace(tzinfo=UTC)
            checks.check(
                "API key does not expire within 30 days",
                expires is None or expires > datetime.now(UTC) + timedelta(days=30),
                f"expires {expiry}",
            )
    backup = Path(TILED_BACKUP_ROOT)
    if MOCK:
        checks.skip("Tiled backup directory is writable", f"mock backs up to {backup}")
    else:
        checks.check(
            "Tiled backup directory is writable",
            backup.is_dir() and os.access(backup, os.W_OK),
            str(backup),
        )

    checks.section("JSON logs")
    log_dir = Path(os.environ["BLUESKY_JSON_LOG_DIR"])
    if MOCK:
        checks.skip(
            "JSON logs go to the collected directory", f"mock logs to {log_dir}"
        )
    else:
        checks.check(
            "JSON logs go to the collected directory, not the /tmp fallback",
            log_dir != Path("/tmp/bluesky-logs"),
            str(log_dir),
        )
    files = sorted(log_dir.glob(f"*-{os.getpid()}.*.jsonl"))
    checks.check(
        "This session writes JSON log files",
        bool(files),
        ", ".join(f.name for f in files) or f"none for pid {os.getpid()} in {log_dir}",
    )

    checks.section("Storage ring and suspender")
    if "storage_ring" in errors:
        checks.skip("Ring mode and suspender", "storage_ring is not connected")
    else:
        mode, current = get_values(
            storage_ring.operating_mode, storage_ring.beam_current
        )
        suspenders = [s for s in RE.suspenders if isinstance(s, BeamCurrentSuspender)]
        if checks.check("Beam current suspender is installed", len(suspenders) == 1):
            tripped = suspenders[0].tripped
            state = f"mode {mode.value}, {current:.1f} mA, tripped={tripped}"
            if mode in (NSLS2OpsMode.SHUTDOWN, NSLS2OpsMode.MAINTENANCE):
                checks.check(
                    "Runs proceed without beam in shutdown and maintenance",
                    not tripped,
                    state,
                )
            else:
                checks.review("Suspender state; runs wait while tripped", state)

    checks.section("PPS shutters")
    for name, device in sorted(devices.items()):
        if isinstance(device, PPSShutter) and name not in errors:
            (status,) = get_values(device.status)
            checks.review(f"{name} status (compare with the EPS screen)", status.value)

    checks.finish()


workflow()
