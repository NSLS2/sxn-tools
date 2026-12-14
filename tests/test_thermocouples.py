from ophyd_async.core import SignalW, init_devices, set_mock_value

from sxn_tools.devices.thermocouples import Thermocouples

# EL3318 terminal positions in the gpio-a-1 (GPIO:1) and gpio-b-1 (GPIO:2) IOCs
TERMINALS = [("GPIO:1", pos) for pos in range(1, 7)] + [("GPIO:2", 1)]


def _record(source: str) -> str:
    """Record name of a signal source such as ``mock+ca://<record>``."""
    return source.split("://", 1)[1]


async def test_channels_are_read_only_el3318_records():
    async with init_devices(mock=True):
        thermocouples = Thermocouples()

    assert dict(thermocouples.children()) == thermocouples.channels
    assert {
        name: _record(signal.source) for name, signal in thermocouples.channels.items()
    } == {
        f"{dev.replace(':', '').lower()}_pos{pos}_ch{chan}": (
            f"XF:29ID1-ES{{{dev}_{pos}}}T:Ch{chan}-I"
        )
        for dev, pos in TERMINALS
        for chan in range(1, 9)
    }
    assert not any(isinstance(s, SignalW) for s in thermocouples.channels.values())


async def test_read_names_channels_by_sensor_or_position():
    async with init_devices(mock=True):
        thermocouples = Thermocouples(sensor_names={"gpio1_pos3_ch5": "m2_upstream"})

    m2_upstream = thermocouples.channels["m2_upstream"]
    set_mock_value(m2_upstream, 31.5)
    set_mock_value(thermocouples.channels["gpio2_pos1_ch8"], 22.25)

    reading = await thermocouples.read()
    assert len(reading) == 56
    assert "thermocouples-gpio1_pos3_ch5" not in reading
    assert reading["thermocouples-m2_upstream"]["value"] == 31.5
    assert reading["thermocouples-gpio2_pos1_ch8"]["value"] == 22.25
    assert _record(m2_upstream.source) == "XF:29ID1-ES{GPIO:1_3}T:Ch5-I"
