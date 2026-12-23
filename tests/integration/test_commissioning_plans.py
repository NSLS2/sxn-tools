import math

import pytest
from bluesky import RunEngine
from bluesky import plan_stubs as bps
from ophyd_async.core import (
    StaticFilenameProvider,
    StaticPathProvider,
    derived_signal_r,
    init_devices,
)
from ophyd_async.sim import SimBlobDetector, SimMotor

from sxn_tools.plans.commissioning import (
    align,
    knife_edge_scan,
    mirror_pitch_scan,
    snapshot,
)

PEAK = 1.3
EDGE = 0.4
SIGMA = 0.1


def gaussian(x: float) -> float:
    return math.exp(-((x - PEAK) ** 2) / (2 * SIGMA**2))


def knife_edge(x: float) -> float:
    """Gaussian beam transmitted past a blade that cuts it as x increases."""
    return 0.5 * math.erfc((x - EDGE) / (math.sqrt(2) * SIGMA))


def rising_edge(x: float) -> float:
    return 1 - knife_edge(x)


def flat(x: float) -> float:
    return 1.0


@pytest.fixture
def RE():
    RE = RunEngine(call_returns_result=True)
    yield RE
    if RE.state not in ("idle", "panicked"):
        RE.halt()


@pytest.fixture
def docs(RE):
    docs = []
    RE.subscribe(lambda name, doc: docs.append((name, doc)))
    return docs


def sim_devices(profile, position):
    """A sim motor at ``position`` and a detector reading ``profile`` of it."""
    with init_devices():
        motor = SimMotor(initial_value=position)
        det = derived_signal_r(profile, x=motor.user_readback)
    return motor, det


def position(RE, motor):
    return RE(bps.rd(motor)).plan_result


@pytest.mark.parametrize(
    ("profile", "target", "expected", "tolerance"),
    [
        (gaussian, "peak", PEAK, 0.03),
        (gaussian, "center", PEAK, 0.01),
        (knife_edge, "edge", EDGE, 0.01),
        (rising_edge, "edge", EDGE, 0.01),
    ],
)
def test_align_moves_to_target(RE, profile, target, expected, tolerance):
    motor, det = sim_devices(profile, 1.0)

    found = RE(align(det, motor, -1, 1, 41, target=target)).plan_result

    assert found == pytest.approx(expected, abs=tolerance)
    assert position(RE, motor) == pytest.approx(found)


@pytest.mark.parametrize(
    ("profile", "start_position", "target", "threshold"),
    [
        pytest.param(flat, 1.0, "center", 0.0, id="flat"),
        pytest.param(flat, 1.0, "edge", 0.0, id="flat-edge"),
        pytest.param(gaussian, 0.0, "center", 0.0, id="peak-beyond-range"),
        pytest.param(gaussian, 0.0, "peak", 0.0, id="peak-max-beyond-range"),
        pytest.param(knife_edge, -1.0, "edge", 0.0, id="edge-beyond-range"),
        pytest.param(gaussian, 1.0, "center", 2.0, id="below-threshold"),
    ],
)
def test_align_stays_at_start_without_target(
    RE, profile, start_position, target, threshold
):
    motor, det = sim_devices(profile, start_position)

    found = RE(
        align(det, motor, -1, 1, 41, target=target, threshold=threshold)
    ).plan_result

    assert found is None
    assert position(RE, motor) == pytest.approx(start_position)


def test_knife_edge_scan_measures_beam(RE):
    blade, det = sim_devices(knife_edge, 0.0)

    edge = RE(knife_edge_scan(det, blade, -1, 1, 81)).plan_result

    assert edge.position == pytest.approx(EDGE, abs=0.01)
    # FWHM of the Gaussian beam profile
    assert edge.width == pytest.approx(2 * math.sqrt(2 * math.log(2)) * SIGMA, rel=0.1)
    assert position(RE, blade) == pytest.approx(0.0)


def test_knife_edge_scan_without_edge(RE):
    blade, det = sim_devices(flat, 0.0)

    assert RE(knife_edge_scan(det, blade, -1, 1, 21)).plan_result is None
    assert position(RE, blade) == pytest.approx(0.0)


def test_snapshot_records_one_frame_with_metadata(RE, docs, tmp_path):
    with init_devices():
        camera = SimBlobDetector(
            StaticPathProvider(StaticFilenameProvider("snapshot"), tmp_path)
        )

    RE(snapshot(camera, md={"sample": "YAG"}))

    start = next(doc for name, doc in docs if name == "start")
    assert start["plan_name"] == "snapshot"
    assert start["sample"] == "YAG"
    assert [name for name, _ in docs].count("event") == 1


def test_mirror_pitch_scan_returns_to_start(RE, docs):
    pitch, det = sim_devices(gaussian, 2.0)

    RE(mirror_pitch_scan([det], pitch, -0.5, 0.5, 3))

    events = [doc["data"] for name, doc in docs if name == "event"]
    assert [data["motor"] for data in events] == pytest.approx([1.5, 2.0, 2.5])
    assert position(RE, pitch) == pytest.approx(2.0)
