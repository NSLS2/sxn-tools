import asyncio
import os
import runpy
import sys
import time

import httpx
import numpy as np
import pytest
from bluesky.plans import count
from bluesky.run_engine import call_in_bluesky_event_loop
from nslsii.ophyd_async.devices.shutter import ShutterStatus
from tiled.client import from_uri
from tiled.queries import Eq, Key


@pytest.fixture
def operator_catalog():
    tla = os.getenv("ENDSTATION_ACRONYM") or os.getenv("BEAMLINE_ACRONYM")
    if not tla or tla.upper() != "SXN":
        pytest.fail("Set ENDSTATION_ACRONYM or BEAMLINE_ACRONYM to SXN")
    writing_key = os.getenv("TILED_BLUESKY_WRITING_API_KEY_SXN")
    if writing_key and os.getenv("TILED_API_KEY") == writing_key:
        pytest.fail("Use operator reading credentials, not the acquisition key")
    root = from_uri(
        "https://tiled.nsls2.bnl.gov",
        timeout=httpx.Timeout(10),
        prompt_for_reauthentication=False,
    )
    with root.context:
        yield root["sxn/raw"]


def _check_run(run, uid):
    assert run.metadata["start"]["uid"] == uid
    assert run.metadata["stop"]["exit_status"] == "success", uid


def test_read_recent_run(operator_catalog):
    runs = (
        operator_catalog.search(Eq("stop.exit_status", "success"))
        .search(Key("stop.num_events.primary") > 0)
        .sort(("start.time", -1))
    )
    for uid, run in runs.items():
        primary = run["primary"]
        for descriptor in primary.descriptors:
            for field, key in descriptor["data_keys"].items():
                if not key["shape"]:
                    print(f"Reading {uid}/primary/{field}")
                    sample = primary[field].read(slice=slice(0, 1))
                    assert np.asarray(sample).size == 1, f"Empty scalar {field} in {uid}"
                    return
    pytest.fail("No successful run with scalar primary data found in sxn/raw")


@pytest.mark.hardware
@pytest.mark.timeout(120)
def test_acquire_dark_frame(operator_catalog):
    if os.getenv("BS_MOCK", "0") != "0" or any(
        flag in sys.argv for flag in ("--mock", "--local-tiled")
    ):
        pytest.fail("Dark acquisition requires a live collection profile")
    if not os.getenv("TILED_BLUESKY_WRITING_API_KEY_SXN"):
        pytest.fail("Collection requires TILED_BLUESKY_WRITING_API_KEY_SXN")
    session = runpy.run_module("sxn_tools.profiles.collection")
    assert not session["MOCK"]
    RE = session["RE"]
    camera = session["cam_a_1"]
    shutter = session["fe_shutter"]

    async def readiness():
        await camera.connect(timeout=5)
        return await asyncio.gather(
            shutter.status.get_value(),
            camera.driver.array_size_y.get_value(),
            camera.driver.array_size_x.get_value(),
        )

    shutter_state, height, width = call_in_bluesky_event_loop(readiness(), timeout=15)
    assert shutter_state == ShutterStatus.CLOSED, "FE shutter must already be closed"
    assert height > 0 and width > 0, "cam_a_1 has invalid image dimensions"
    assert not any(s.tripped for s in RE.suspenders), "Collection suspender is tripped"
    (uid,) = RE(count([camera], num=1, md={"purpose": "acceptance test"}))

    # The normal profile writes asynchronously. Only retry incomplete publication;
    # permission errors, unsuccessful stops and unreadable frames must fail.
    deadline = time.monotonic() + 45
    while True:
        if uid in operator_catalog:
            run = operator_catalog[uid]
            if run.metadata.get("stop") is not None:
                break
        if time.monotonic() >= deadline:
            pytest.fail(f"cam_a_1 run {uid} did not reach sxn/raw with a stop document")
        time.sleep(1)
    _check_run(run, uid)
    frames = np.asarray(run["primary"][camera.name].read())
    assert frames.shape == (1, height, width), f"cam_a_1 run {uid}: {frames.shape}"
