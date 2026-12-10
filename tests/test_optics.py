from ophyd_async.core import Device, init_devices
from ophyd_async.epics.motor import Motor

from sxn_tools.devices.optics import AriOptics, ScaledEncoder, SxnOptics


def _count(dev: Device) -> tuple[int, int]:
    motors = encoders = 0
    for _, child in dev.children():
        if isinstance(child, Motor):
            motors += 1
        elif isinstance(child, ScaledEncoder):
            encoders += 1
        else:
            m, e = _count(child)
            motors, encoders = motors + m, encoders + e
    return motors, encoders


def test_sxn_axis_counts_match_controller_sheet():
    # 20 steppers + 5 piezos + 10 virtual; 10 encoders
    assert _count(SxnOptics()) == (35, 10)


def test_ari_axis_counts_match_controller_sheet():
    # 21 steppers + 6 piezos + 11 virtual; 12 encoders
    assert _count(AriOptics()) == (38, 12)


async def test_mock_connect_and_names():
    async with init_devices(mock=True):
        sxn = SxnOptics()
        ari = AriOptics()
    assert sxn.m1.x1.name == "sxn-m1-x1"
    assert ari.m4_arpes.rx_fine.name == "ari-m4_arpes-rx_fine"
    assert await sxn.m1.x1.user_setpoint.get_value() == 0.0
