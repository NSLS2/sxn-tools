"""Read-only preflight check of the collection profile.

`run_preflight` connects to the profile's devices, reads camera and electrometer IOC
settings, the RunEngine metadata and the Tiled API key, and checks the Tiled backup
directory. It never moves, sets or writes anything: device checks only connect and
read, and the Tiled check only asks the server about the API key.
"""

import asyncio
import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, cast

from bluesky.run_engine import call_in_bluesky_event_loop
from ophyd_async.core import DEFAULT_TIMEOUT, Device, NotConnectedError
from ophyd_async.epics.adcore import (
    ADImageMode,
    ContAcqDetector,
    NDCircularBuffIO,
    NDFileHDF5IO,
)
from ophyd_async.epics.core import epics_signal_r
from tiled.client.base import BaseClient

#: Prefixes of the SXN NSLS2EM electrometer IOCs.
NSLS2EM_PREFIXES = (
    "XF:29ID1-BI{RG:A-NSLS2EM:1}",
    "XF:29ID1-BI{RG:A-NSLS2EM:2}",
    "XF:29ID1-BI{RG:A-NSLS2EM:3}",
    "XF:29ID1-BI{RG:B-NSLS2EM:1}",
    "XF:29ID1-BI{RG:B-NSLS2EM:2}",
    "XF:29ID1-BI{RG:B-NSLS2EM:3}",
    "XF:29ID1-BI{RG:B-NSLS2EM:4}",
    "XF:29ID1-BI{RG:C-NSLS2EM:1}",
)

#: RunEngine metadata keys that `NSLS2PathProvider` needs to build file paths.
REQUIRED_METADATA = ("cycle", "data_session")

#: Tiled scopes `TiledWriter` needs: create runs, write their metadata and tables,
#: and register externally written detector files.
TILED_WRITE_SCOPES = frozenset(
    {"create:node", "write:metadata", "write:data", "register"}
)

# Unreachable PVs listed per device before the rest are counted.
_MAX_LISTED_PVS = 3


class Status(StrEnum):
    """Outcome of one check."""

    OK = "ok"
    FAIL = "FAIL"
    SKIP = "skip"


class Section(StrEnum):
    """Report sections, in report order."""

    CONNECTIONS = "Device connections"
    CAMERAS = "Camera IOCs"
    ELECTROMETERS = "Electrometer IOCs (CB1:Stats1:)"
    METADATA = "RunEngine metadata"
    TILED = "Tiled"


@dataclass(frozen=True)
class Check:
    """Result of one check.

    Parameters
    ----------
    section : Section
        Report section the check belongs to.
    subject : str
        What was checked, e.g. ``"cam_a_1 HDF1:NDArrayPort"``.
    status : Status
        Outcome.
    detail : str
        Observed state, and why it fails.
    """

    section: Section
    subject: str
    status: Status
    detail: str = ""


@dataclass(frozen=True, repr=False)
class PreflightReport:
    """All checks of one preflight run; `str` gives the printed report.

    Parameters
    ----------
    checks : tuple[Check, ...]
        Every check run, in any order.
    """

    checks: tuple[Check, ...]

    @property
    def failures(self) -> tuple[Check, ...]:
        """Checks that failed."""
        return tuple(check for check in self.checks if check.status is Status.FAIL)

    @property
    def ok(self) -> bool:
        """True if no check failed."""
        return not self.failures

    @property
    def summary(self) -> str:
        """One line: passed, or how many checks failed."""
        if self.ok:
            return f"Preflight passed {len(self.checks)} checks."
        return f"Preflight failed {len(self.failures)} of {len(self.checks)} checks."

    def __str__(self) -> str:
        """Report: one line per check, grouped by section, then the summary."""
        lines = []
        for section in Section:
            checks = [check for check in self.checks if check.section is section]
            if checks:
                width = max(len(check.subject) for check in checks)
                lines.append(section.value)
                lines.extend(
                    f"  [{check.status.value:^4}] {check.subject:<{width}}  "
                    f"{check.detail}".rstrip()
                    for check in checks
                )
        lines.append(self.summary)
        return "\n".join(lines)

    def __repr__(self) -> str:
        """Summary only, so an interactive session does not repeat the report."""
        return f"<PreflightReport: {self.summary}>"


def _unreachable(error: NotConnectedError) -> list[str]:
    """Leaf messages of a nested `NotConnectedError`, e.g. ``ca://<PV>``."""
    if not error.sub_errors:
        return [str(error).strip()]
    return [
        leaf
        for sub_error in error.sub_errors.values()
        for leaf in (
            _unreachable(sub_error)
            if isinstance(sub_error, NotConnectedError)
            else [f"{type(sub_error).__name__}: {sub_error}"]
        )
    ]


async def _check_connection(
    section: Section, name: str, device: Device, timeout: float
) -> Check:
    try:
        # Returns at once for a device whose earlier connect succeeded
        await device.connect(timeout=timeout)
    except NotConnectedError as error:
        leaves = _unreachable(error)
        detail = ", ".join(leaves[:_MAX_LISTED_PVS])
        if len(leaves) > _MAX_LISTED_PVS:
            detail += f" and {len(leaves) - _MAX_LISTED_PVS} more"
        return Check(section, name, Status.FAIL, f"unreachable: {detail}")
    except Exception as error:
        return Check(section, name, Status.FAIL, f"{type(error).__name__}: {error}")
    return Check(section, name, Status.OK)


async def check_connections(
    devices: Mapping[str, Device],
    timeout: float = DEFAULT_TIMEOUT,
    section: Section = Section.CONNECTIONS,
) -> list[Check]:
    """Connect devices in real (non-mock) mode, retrying those that failed before.

    Connecting reads PV metadata only.

    Parameters
    ----------
    devices : Mapping[str, Device]
        Devices by name; never mock-connected ones, which reconnecting would reset.
    timeout : float
        Seconds to wait for each device.
    section : Section
        Report section of the checks.

    Returns
    -------
    list[Check]
        One check per device, with the device name as subject.
    """
    return list(
        await asyncio.gather(
            *(
                _check_connection(section, name, device, timeout)
                for name, device in devices.items()
            )
        )
    )


async def check_electrometers(
    prefixes: Iterable[str] = NSLS2EM_PREFIXES, timeout: float = DEFAULT_TIMEOUT
) -> list[Check]:
    """Check that each electrometer IOC serves the ``CB1:Stats1:`` NDStats plugin.

    Connects a read-only signal to ``<prefix>CB1:Stats1:MeanValue_RBV``, a record
    every NDStats plugin serves.

    Parameters
    ----------
    prefixes : Iterable[str]
        Electrometer IOC prefixes.
    timeout : float
        Seconds to wait for each IOC.

    Returns
    -------
    list[Check]
        One check per prefix, with the prefix as subject.
    """
    probes = {
        prefix: epics_signal_r(float, f"{prefix}CB1:Stats1:MeanValue_RBV")
        for prefix in prefixes
    }
    return await check_connections(probes, timeout, Section.ELECTROMETERS)


def _port_check(subject: str, port: str, source: str, expected: str, why: str) -> Check:
    """Check a plugin's ``NDArrayPort`` against the port it must read from."""
    if port == expected:
        return Check(Section.CAMERAS, subject, Status.OK, f"{port!r}, the {source}")
    return Check(
        Section.CAMERAS,
        subject,
        Status.FAIL,
        f"{port!r}, must be the {source} {expected!r}{why}",
    )


async def _check_camera(name: str, camera: ContAcqDetector) -> list[Check]:
    driver = camera.driver
    cb = camera.get_plugin("cb", NDCircularBuffIO)
    hdf = camera.get_plugin("hdf", NDFileHDF5IO)
    try:
        (
            image_mode,
            acquiring,
            driver_port,
            cb_input,
            cb_port,
            hdf_input,
        ) = await asyncio.gather(
            driver.image_mode.get_value(),
            driver.acquire.get_value(),
            driver.port_name.get_value(),
            cb.nd_array_port.get_value(),
            cb.port_name.get_value(),
            hdf.nd_array_port.get_value(),
        )
    except Exception as error:
        return [
            Check(
                Section.CAMERAS,
                name,
                Status.FAIL,
                f"cannot read: {type(error).__name__}: {error}",
            )
        ]
    driver_state = f"{image_mode}, {'acquiring' if acquiring else 'not acquiring'}"
    if image_mode == ADImageMode.CONTINUOUS and acquiring:
        driver_check = Check(Section.CAMERAS, f"{name} cam1", Status.OK, driver_state)
    else:
        driver_check = Check(
            Section.CAMERAS,
            f"{name} cam1",
            Status.FAIL,
            f"{driver_state}, must be Continuous and acquiring",
        )
    return [
        driver_check,
        _port_check(
            f"{name} CB1:NDArrayPort",
            cb_input,
            "driver port",
            driver_port,
            ", else staging raises",
        ),
        _port_check(
            f"{name} HDF1:NDArrayPort",
            hdf_input,
            "CB port",
            cb_port,
            ", else files hold every frame, not just the gated ones",
        ),
    ]


async def check_cameras(cameras: Mapping[str, ContAcqDetector]) -> list[Check]:
    """Check the continuous-acquisition plugin chain of connected cameras.

    The driver (``cam1``) must acquire in Continuous image mode, the circular buffer
    (``CB1``) must read from the driver, and the HDF5 writer (``HDF1``) must read from
    ``CB1``. ophyd-async checks the first two only when a plan stages the camera, and
    never the third, without which files hold every frame instead of the gated ones.

    Parameters
    ----------
    cameras : Mapping[str, ContAcqDetector]
        Connected cameras by name, each with an HDF5 writer named ``hdf``.

    Returns
    -------
    list[Check]
        Three checks per camera, or one if the camera cannot be read.
    """
    per_camera = await asyncio.gather(
        *(_check_camera(name, camera) for name, camera in cameras.items())
    )
    return [check for checks in per_camera for check in checks]


def check_metadata(md: Mapping[str, Any]) -> list[Check]:
    """Check that ``RE.md`` has the keys `NSLS2PathProvider` builds paths from.

    Parameters
    ----------
    md : Mapping[str, Any]
        RunEngine metadata.

    Returns
    -------
    list[Check]
        One check per key in `REQUIRED_METADATA`.
    """
    return [
        Check(Section.METADATA, key, Status.OK, f"{md[key]!r}")
        if md.get(key)
        else Check(
            Section.METADATA,
            key,
            Status.FAIL,
            "missing; file-writing detectors cannot build paths",
        )
        for key in REQUIRED_METADATA
    ]


def check_tiled_api_key(client: BaseClient) -> Check:
    """Check that the client's API key has the scopes `TiledWriter` needs.

    Asks the server about the key and its principal; writes nothing. The effective
    scopes are the key's scopes limited to the principal's roles (``inherit`` grants
    all of them). Per-node access tags, which can still deny writes, are not checked.

    Parameters
    ----------
    client : BaseClient
        Tiled client of the catalog runs are written to.

    Returns
    -------
    Check
        Subject is the API key and the catalog URI.
    """
    subject = f"API key for {client.uri}"
    context = client.context
    if context.server_info.authentication.links is None:
        return Check(
            Section.TILED, subject, Status.OK, "single-user server grants every scope"
        )
    if not context.api_key:
        return Check(Section.TILED, subject, Status.FAIL, "no API key configured")
    try:
        # Both return a dict on servers with authentication, checked above
        key = cast(dict[str, Any], context.which_api_key())
        principal = cast(dict[str, Any], context.whoami())
    except Exception as error:
        return Check(Section.TILED, subject, Status.FAIL, f"{error}")
    principal_scopes = {
        scope for role in principal["roles"] for scope in role["scopes"]
    }
    key_scopes = set(key["scopes"])
    scopes = (
        principal_scopes if "inherit" in key_scopes else key_scopes & principal_scopes
    )
    who = ", ".join(identity["id"] for identity in principal["identities"])
    detail = f"principal {who or principal['uuid']}"
    if missing := TILED_WRITE_SCOPES - scopes:
        return Check(
            Section.TILED,
            subject,
            Status.FAIL,
            f"{detail} lacks scopes {', '.join(sorted(missing))}",
        )
    return Check(Section.TILED, subject, Status.OK, detail)


def check_backup_directory(directory: str | os.PathLike[str]) -> Check:
    """Check that `TiledWriter` can write its backup files to a directory.

    `TiledWriter` creates the directory if needed, so a missing directory passes if
    its nearest existing parent is writable.

    Parameters
    ----------
    directory : str | os.PathLike[str]
        Backup directory.

    Returns
    -------
    Check
        Subject is the backup directory.
    """
    path = Path(directory)
    subject = f"backup directory {path}"
    existing = next(parent for parent in (path, *path.parents) if parent.exists())
    if not os.access(existing, os.W_OK | os.X_OK):
        return Check(Section.TILED, subject, Status.FAIL, f"{existing} is not writable")
    if existing != path:
        return Check(
            Section.TILED, subject, Status.OK, f"will be created in {existing}"
        )
    return Check(Section.TILED, subject, Status.OK, "writable")


async def _check_devices(
    devices: Mapping[str, Device], mock: bool, timeout: float
) -> list[Check]:
    if mock:
        connections = [
            Check(Section.CONNECTIONS, "all devices", Status.SKIP, "mock mode"),
            Check(Section.ELECTROMETERS, "all electrometers", Status.SKIP, "mock mode"),
        ]
        connected = set(devices)
    else:
        device_checks, electrometer_checks = await asyncio.gather(
            check_connections(devices, timeout), check_electrometers(timeout=timeout)
        )
        connections = [*device_checks, *electrometer_checks]
        connected = {
            check.subject for check in device_checks if check.status is Status.OK
        }
    cameras = {
        name: device
        for name, device in devices.items()
        if isinstance(device, ContAcqDetector) and name in connected
    }
    return [*connections, *await check_cameras(cameras)]


def run_preflight(
    devices: Mapping[str, Device],
    md: Mapping[str, Any],
    tiled_client: BaseClient,
    backup_directory: str | os.PathLike[str],
    *,
    mock: bool = False,
    timeout: float = DEFAULT_TIMEOUT,
) -> PreflightReport:
    """Run every read-only check; call from a session with a RunEngine.

    Device checks run in the Bluesky event loop the devices were connected in.

    Parameters
    ----------
    devices : Mapping[str, Device]
        The session's devices by name. Cameras among them are `ContAcqDetector`
        instances.
    md : Mapping[str, Any]
        RunEngine metadata, ``RE.md``.
    tiled_client : BaseClient
        Tiled client of the catalog runs are written to.
    backup_directory : str | os.PathLike[str]
        `TiledWriter` backup directory.
    mock : bool
        True if the devices were connected in mock mode. Connections are then not
        checked, since reconnecting a mock device resets it.
    timeout : float
        Seconds to wait for each device or IOC to connect.

    Returns
    -------
    PreflightReport
        All checks; print it for the report.
    """
    device_checks = call_in_bluesky_event_loop(_check_devices(devices, mock, timeout))
    return PreflightReport(
        (
            *device_checks,
            *check_metadata(md),
            check_tiled_api_key(tiled_client),
            check_backup_directory(backup_directory),
        )
    )
