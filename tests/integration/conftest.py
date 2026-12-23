import pytest
from bluesky import RunEngine
from bluesky.run_engine import get_bluesky_event_loop, set_bluesky_event_loop
from nslsii.ophyd_async.devices import Encoder
from ophyd_async.core import init_devices, set_mock_value


@pytest.fixture
def encoder_acquisition():
    previous_loop = get_bluesky_event_loop()
    RE = RunEngine({})
    try:
        with init_devices(mock=True):
            encoder = Encoder("TEST:ENC", name="encoder")
        set_mock_value(encoder.user_readback, 2.75)
        set_mock_value(encoder.motor_egu, "mm")
        yield RE, encoder
    finally:
        RE.loop.call_soon_threadsafe(RE.loop.stop)
        RE._th.join()
        RE.loop.close()
        set_bluesky_event_loop(previous_loop)
