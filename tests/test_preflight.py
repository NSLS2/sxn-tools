import os

import pytest
from bluesky.run_engine import RunEngine
from ophyd_async.core import (
    Device,
    DeviceConnector,
    NotConnectedError,
    StaticFilenameProvider,
    StaticPathProvider,
    init_devices,
    set_mock_value,
)
from ophyd_async.epics.adcore import (
    ADImageMode,
    ADWriterFactory,
    ContAcqDetector,
    NDCircularBuffIO,
    NDFileHDF5IO,
)
from ophyd_async.epics.advimba import VimbaDriverIO
from tiled.catalog import in_memory
from tiled.client import Context, from_context
from tiled.client.context import password_grant
from tiled.config import (
    Authentication,
    AuthenticationProviderSpec,
    Database,
    TiledAdmin,
)
from tiled.server.app import build_app

from sxn_tools.preflight import (
    Section,
    Status,
    check_backup_directory,
    check_cameras,
    check_connections,
    check_metadata,
    check_tiled_api_key,
    run_preflight,
)

GOOD_MD = {"cycle": "2026-3", "data_session": "pass-123456"}


class _Unreachable(DeviceConnector):
    def __init__(self, pvs: list[str]):
        self.pvs = pvs

    async def connect_real(self, device, timeout, force_reconnect):
        raise NotConnectedError(
            {pv: NotConnectedError(f"ca://{pv}") for pv in self.pvs}
        )


async def test_check_connections_reports_unreachable_pvs():
    devices = {
        "good": Device(),
        "one_pv": Device(connector=_Unreachable(["A"])),
        "many_pvs": Device(connector=_Unreachable(["A", "B", "C", "D", "E"])),
    }
    checks = await check_connections(devices, timeout=0.1)
    assert [(c.subject, c.status, c.detail) for c in checks] == [
        ("good", Status.OK, ""),
        ("one_pv", Status.FAIL, "unreachable: ca://A"),
        ("many_pvs", Status.FAIL, "unreachable: ca://A, ca://B, ca://C and 2 more"),
    ]


def _camera(tmp_path) -> ContAcqDetector[VimbaDriverIO]:
    camera = ContAcqDetector[VimbaDriverIO](
        "XF:29ID1-BI{RG:A-Cam:1}",
        ADWriterFactory.hdf(StaticPathProvider(StaticFilenameProvider("f"), tmp_path)),
        driver_cls=VimbaDriverIO,
    )
    return camera


def _set_good_state(camera: ContAcqDetector[VimbaDriverIO]):
    cb = camera.get_plugin("cb", NDCircularBuffIO)
    hdf = camera.get_plugin("hdf", NDFileHDF5IO)
    set_mock_value(camera.driver.image_mode, ADImageMode.CONTINUOUS)
    set_mock_value(camera.driver.acquire, True)
    set_mock_value(camera.driver.port_name, "CAM1")
    set_mock_value(cb.nd_array_port, "CAM1")
    set_mock_value(cb.port_name, "CB1")
    set_mock_value(hdf.nd_array_port, "CB1")


@pytest.mark.parametrize(
    ("break_camera", "failing"),
    [
        (lambda cam: None, None),
        (
            lambda cam: set_mock_value(cam.driver.image_mode, ADImageMode.MULTIPLE),
            "cam1",
        ),
        (lambda cam: set_mock_value(cam.driver.acquire, False), "cam1"),
        (
            lambda cam: set_mock_value(
                cam.get_plugin("cb", NDCircularBuffIO).nd_array_port, "PROC1"
            ),
            "CB1:NDArrayPort",
        ),
        (
            lambda cam: set_mock_value(
                cam.get_plugin("hdf", NDFileHDF5IO).nd_array_port, "CAM1"
            ),
            "HDF1:NDArrayPort",
        ),
    ],
)
async def test_check_cameras(tmp_path, break_camera, failing):
    async with init_devices(mock=True):
        cam = _camera(tmp_path)
    _set_good_state(cam)
    break_camera(cam)

    checks = await check_cameras({"cam": cam})

    assert [c.subject for c in checks] == [
        "cam cam1",
        "cam CB1:NDArrayPort",
        "cam HDF1:NDArrayPort",
    ]
    assert [c.subject for c in checks if c.status is Status.FAIL] == (
        [f"cam {failing}"] if failing else []
    )


@pytest.mark.parametrize(
    ("md", "failing"),
    [
        (GOOD_MD, []),
        ({"data_session": "pass-123456"}, ["cycle"]),
        ({"cycle": "2026-3", "data_session": ""}, ["data_session"]),
    ],
)
def test_check_metadata(md, failing):
    checks = check_metadata(md)
    assert [c.subject for c in checks if c.status is Status.FAIL] == failing


def test_check_backup_directory_accepts_creatable_directory(tmp_path):
    assert check_backup_directory(tmp_path).status is Status.OK
    assert check_backup_directory(tmp_path / "a" / "b").status is Status.OK


@pytest.mark.skipif(os.geteuid() == 0, reason="root can write anywhere")
def test_check_backup_directory_rejects_read_only_directory(tmp_path):
    tmp_path.chmod(0o500)
    try:
        assert check_backup_directory(tmp_path).status is Status.FAIL
        assert check_backup_directory(tmp_path / "new").status is Status.FAIL
    finally:
        tmp_path.chmod(0o700)


@pytest.fixture
def tiled_app(tmp_path):
    """Tiled server with an admin (alice) and a plain user (bob)."""
    authentication = Authentication(
        providers=[
            AuthenticationProviderSpec(
                provider="toy",
                authenticator="tiled.authenticators:DictionaryAuthenticator",
                args={"users_to_passwords": {"alice": "secret", "bob": "secret"}},
            )
        ],
        tiled_admins=[TiledAdmin(provider="toy", id="alice")],
        secret_keys=["0123456789abcdef0123456789abcdef"],
        allow_anonymous_access=True,
    )
    return build_app(
        in_memory(writable_storage=str(tmp_path)),
        authentication=authentication,
        # API keys must outlive each client's app startup and shutdown
        server_settings={
            "database": Database(
                uri=f"sqlite:///{tmp_path / 'authn.db'}", init_if_not_exists=True
            )
        },
    )


def _api_key(app, username: str, scopes: list[str] | None) -> str:
    with Context.from_app(app) as context:
        providers = context.server_info.authentication.providers
        tokens = password_grant(
            context.http_client,
            providers[0].links["auth_endpoint"],
            "toy",
            username,
            "secret",
        )
        context.http_client.headers["Authorization"] = (
            f"Bearer {tokens['access_token']}"
        )
        key = context.create_api_key(scopes=scopes)
        assert key is not None
        return key["secret"]


@pytest.mark.parametrize(
    ("username", "scopes", "status", "detail"),
    [
        ("alice", None, Status.OK, "principal alice"),
        (
            "alice",
            ["read:metadata", "create:node", "write:metadata", "write:data"],
            Status.FAIL,
            "principal alice lacks scopes register",
        ),
        # The default user role cannot register externally written files
        ("bob", None, Status.FAIL, "principal bob lacks scopes register"),
    ],
)
def test_check_tiled_api_key(tiled_app, username, scopes, status, detail):
    api_key = _api_key(tiled_app, username, scopes)
    with Context.from_app(tiled_app) as context:
        context.api_key = api_key
        check = check_tiled_api_key(from_context(context))
    assert (check.status, check.detail) == (status, detail)


def test_check_tiled_api_key_without_key(tiled_app):
    with Context.from_app(tiled_app) as context:
        check = check_tiled_api_key(from_context(context))
    assert (check.status, check.detail) == (Status.FAIL, "no API key configured")


def test_run_preflight_in_mock_session(tmp_path):
    RunEngine({})  # Starts the Bluesky event loop the devices connect in
    with init_devices(mock=True):
        cam = _camera(tmp_path)
    _set_good_state(cam)

    with Context.from_app(build_app(in_memory(writable_storage=str(tmp_path)))) as ctx:
        report = run_preflight(
            {"cam": cam}, GOOD_MD, from_context(ctx), tmp_path / "backup", mock=True
        )

    assert report.ok
    assert {c.status for c in report.checks if c.section is Section.CONNECTIONS} == {
        Status.SKIP
    }
    assert str(report).splitlines()[-1] == report.summary

    set_mock_value(cam.driver.acquire, False)
    with Context.from_app(build_app(in_memory(writable_storage=str(tmp_path)))) as ctx:
        report = run_preflight(
            {"cam": cam}, {}, from_context(ctx), tmp_path / "backup", mock=True
        )
    assert [c.subject for c in report.failures] == ["cam cam1", "cycle", "data_session"]
