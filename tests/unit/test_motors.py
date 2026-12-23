import pytest
from nslsii.ophyd_async.devices import Encoder
from ophyd_async.core import init_devices

from sxn_tools.devices.motors import ExitSlit, FivePointMirror, SineBarMirror


def _record(source: str) -> str:
    """Record name of a signal source such as ``mock+ca://<record>.RBV``."""
    return source.split("://", 1)[1].removesuffix(".RBV")


@pytest.mark.parametrize(
    ("device_cls", "prefix", "motor_axes", "encoder_axes"),
    [
        (
            FivePointMirror,
            "XF:29ID1-OP:1{Mir:3",
            ["X1", "X2", "Y1", "Y2", "Y3", "X", "Y", "Rx", "Ry", "Rz", "Ryf"],
            [],
        ),
        (SineBarMirror, "XF:29ID1-OP:1{Mir:2", ["Rxsb", "Rxf", "X"], ["Rxe", "Xe"]),
        (
            ExitSlit,
            "XF:29ID1-OP:1{Slt:1",
            ["HX", "HGap", "VGap"],
            ["HXe", "HGape", "VGape"],
        ),
    ],
)
async def test_motor_and_encoder_records(device_cls, prefix, motor_axes, encoder_axes):
    async with init_devices(mock=True):
        device = device_cls(prefix)

    # Only motors are stage axes; encoders are read-only devices, never moved by set()
    motors = {_record(motor.user_readback.source) for motor in device.axes.values()}
    encoders = {
        _record(child.user_readback.source)
        for _, child in device.children()
        if isinstance(child, Encoder)
    }
    assert motors == {f"{prefix}-Ax:{axis}}}Mtr" for axis in motor_axes}
    assert encoders == {f"{prefix}-Ax:{axis}}}Mtr" for axis in encoder_axes}
