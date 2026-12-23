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


async def test_records_variable_names_of_connected_devices_only():
    connections = ConnectionRecorder()
    # Exiting init_devices without raising shows the hook suppresses the failure
    async with init_devices(mock=True, on_connect_hook=connections):
        # init_devices finds devices by their local variable names, so they are unused.
        # The motor is named differently from its variable, which is what is recorded.
        motor = Motor("XF:29ID1-OP:1{PA:1-Ax:Rz}Mtr", name="pitch")  # noqa: F841
        unreachable = Device(connector=UnreachableConnector())  # noqa: F841

    assert connections.connected == {"motor"}
