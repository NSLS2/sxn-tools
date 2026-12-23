from ophyd_async.core import SignalW, init_devices, set_mock_value

from sxn_tools.devices.vacuum import GateValveStatus


async def test_gate_valve_reads_status_and_has_no_write_signal():
    async with init_devices(mock=True):
        valve = GateValveStatus("XF:29ID1-VA{Diag:M1-GV:1}")
    set_mock_value(valve.status, "Closed")

    assert valve.status.source == "mock+ca://XF:29ID1-VA{Diag:M1-GV:1}Pos-Sts"
    assert (await valve.read())["valve"]["value"] == "Closed"
    assert not [child for _, child in valve.children() if isinstance(child, SignalW)]
