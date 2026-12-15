"""Acceptance workflow 04: camera acquisition through the IOC to Tiled. Nothing moves.

Run in the collection profile started at the beamline, with the camera IOCs running::

    %run -i acceptance_tests/04-cameras.py

Uses every camera in the session, or the list ``acceptance_cameras`` if the session
defines it. For each camera, checks the IOC wiring that a triggered count relies on:
``cam1`` acquiring in continuous mode, ``CB1`` reading the driver and ``HDF1``
reading ``CB1`` (ophyd-async does not check this one; otherwise files hold every
frame, not only the triggered ones). Then counts three frames and checks that the IOC
wrote the HDF5 file under the proposal, that Tiled serves the frames from it, which
proves the Tiled server can read the proposal directory, and that the frames differ.
Runs are written to the active proposal, marked ``purpose: acceptance test``.
"""
# pyright: reportUndefinedVariable=false

import sys
import time
from pathlib import Path, PurePosixPath

if (_here := str(Path(__file__).parent)) not in sys.path:
    sys.path.insert(0, _here)

import numpy as np
from acceptance_helpers import (
    Checklist,
    acceptance_md,
    connection_errors,
    describe_error,
    get_values,
    runs_can_proceed,
    top_level_devices,
    wait_for_run,
)
from bluesky.plans import count
from ophyd_async.epics.adcore import (
    ADImageMode,
    ContAcqDetector,
    NDCircularBuffIO,
    NDFileHDF5IO,
)


def workflow() -> None:
    """Check each camera's IOC wiring, then count frames through to Tiled."""
    checks = Checklist("04 camera acquisition")
    if not runs_can_proceed(checks, RE):
        checks.finish()
        return
    cameras = globals().get("acceptance_cameras") or [
        device
        for device in top_level_devices(globals()).values()
        if isinstance(device, ContAcqDetector)
    ]
    errors = connection_errors({cam.name: cam for cam in cameras}, mock=MOCK)
    for camera in cameras:
        checks.section(camera.name)
        if camera.name in errors:
            checks.check(
                f"{camera.name} connects", False, describe_error(errors[camera.name])
            )
        elif _ioc_ready(checks, camera):
            _count(checks, camera)
        else:
            checks.skip(f"{camera.name}: count", "the IOC is not set up for triggering")
    checks.finish()


def _ioc_ready(checks: Checklist, camera: ContAcqDetector) -> bool:
    cb = camera.get_plugin("cb", NDCircularBuffIO)
    hdf = camera.get_plugin("hdf", NDFileHDF5IO)
    driver = camera.driver
    mode, acquiring, driver_port, cb_input, cb_port, hdf_input = get_values(
        driver.image_mode,
        driver.acquire,
        driver.port_name,
        cb.nd_array_port,
        cb.port_name,
        hdf.nd_array_port,
    )
    exposure, period = get_values(driver.acquire_time, driver.acquire_period)
    checks.review(f"{camera.name}: exposure and period", f"{exposure} s, {period} s")
    return all(
        [
            checks.check(
                f"{camera.name}: cam1 is in continuous mode",
                mode == ADImageMode.CONTINUOUS,
                str(mode),
            ),
            checks.check(f"{camera.name}: cam1 is acquiring", bool(acquiring)),
            checks.check(
                f"{camera.name}: CB1 reads the driver",
                cb_input == driver_port,
                f"CB1:NDArrayPort {cb_input!r}, driver port {driver_port!r}",
            ),
            checks.check(
                f"{camera.name}: HDF1 reads CB1",
                hdf_input == cb_port,
                f"HDF1:NDArrayPort {hdf_input!r}, CB1 port {cb_port!r}",
            ),
        ]
    )


def _count(checks: Checklist, camera: ContAcqDetector) -> None:
    hdf = camera.get_plugin("hdf", NDFileHDF5IO)
    began = time.monotonic()
    ok, uids = checks.attempt(
        f"{camera.name}: count of 3 frames completes",
        lambda: RE(count([camera], num=3, md=acceptance_md("04"))),
    )
    if not ok or not uids:
        return
    checks.review(f"{camera.name}: count duration", f"{time.monotonic() - began:.1f} s")
    (uid,) = uids
    file_name, size_x, size_y = get_values(
        hdf.full_file_name, camera.driver.array_size_x, camera.driver.array_size_y
    )
    directory = PurePosixPath(path_provider(camera.name).directory_path)
    checks.check(
        f"{camera.name}: file is in the detector's proposal directory",
        PurePosixPath(file_name).is_relative_to(directory),
        file_name,
    )
    if MOCK or Path("/nsls2/data").is_dir():
        checks.check(
            f"{camera.name}: file exists", Path(file_name).is_file(), file_name
        )
    else:
        checks.skip(f"{camera.name}: file exists", "/nsls2/data not mounted")

    ok, run = checks.attempt(
        f"{camera.name}: Tiled has the run with its stop document",
        lambda: wait_for_run(c, uid),
    )
    if not ok or run is None:
        return
    ok, frames = checks.attempt(
        f"{camera.name}: Tiled serves the frames from the file",
        lambda: np.asarray(run["primary"][camera.name].read()),
    )
    if not ok or frames is None:
        return
    checks.check(
        f"{camera.name}: 3 frames of the camera's size",
        frames.shape[0] == 3 and frames.shape[-2:] == (size_y, size_x),
        f"shape {frames.shape}, camera {size_y} x {size_x}",
    )
    if any(not np.array_equal(frames[0], frame) for frame in frames[1:]):
        checks.check(
            f"{camera.name}: frames differ, so each trigger saved a new one", True
        )
    else:
        checks.review(
            f"{camera.name}: frames are identical",
            "a stale buffer, or an image without noise; check with light on the sensor",
        )


workflow()
