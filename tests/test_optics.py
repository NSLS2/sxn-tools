from ophyd_async.core import Device, init_devices
from ophyd_async.epics.motor import Motor

from sxn_tools.devices.optics import ScaledEncoder, SxnBranch, SxnFoe, SxnOptics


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


def test_axis_counts_match_controller_sheet():
    # FOE: M1 (11) + M2 (3) + grating (3) motors; 4 encoders
    assert _count(SxnFoe()) == (17, 4)
    # Branch: M3 (11) + future piezo (1) + 2 exit slits (6); 6 encoders
    assert _count(SxnBranch()) == (18, 6)
    # 20 steppers + 5 piezos + 10 virtual; 10 encoders
    assert _count(SxnOptics()) == (35, 10)


async def test_mock_connect_and_names():
    async with init_devices(mock=True):
        sxn = SxnOptics()
    assert sxn.foe.m1.x1.name == "sxn-foe-m1-x1"
    assert await sxn.foe.m1.x1.user_setpoint.get_value() == 0.0
