from bluesky import RunEngine
from bluesky import plans as bp
from bluesky.preprocessors import SupplementalData
from ophyd_async.core import (
    Device,
    DeviceConnector,
    DeviceMock,
    NotConnectedError,
    init_devices,
)
from ophyd_async.epics.motor import Motor

from sxn_tools.utils import ConnectionRecorder


class UnreachableConnector(DeviceConnector):
    async def connect_mock(self, device: Device, mock: DeviceMock):
        raise NotConnectedError("IOC is down")


def test_baseline_keeps_connected_devices_and_excludes_failed_ones(capsys):
    RE = RunEngine({})
    documents = []
    RE.subscribe(lambda name, doc: documents.append((name, doc)))
    connections = ConnectionRecorder()
    with init_devices(mock=True, on_connect_hook=connections):
        # Named differently from its variable, which is what the hook records
        motor = Motor("XF:29ID1-OP:1{PA:1-Ax:Rz}Mtr", name="pitch")
        unreachable = Device(connector=UnreachableConnector())

    baseline = connections.baseline({"motor": motor, "unreachable": unreachable})

    assert baseline == [motor]
    assert "Left out of the baseline (not connected): unreachable" in (
        capsys.readouterr().out
    )
    RE.preprocessors.append(SupplementalData(baseline=baseline))
    RE(bp.count([motor]))
    baseline_descriptor = next(
        doc
        for name, doc in documents
        if name == "descriptor" and doc["name"] == "baseline"
    )
    assert "pitch" in baseline_descriptor["data_keys"]
    stop = next(doc for name, doc in documents if name == "stop")
    assert stop["exit_status"] == "success"
