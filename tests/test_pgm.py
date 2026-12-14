import asyncio
import math
from dataclasses import replace

import pytest
from ophyd_async.core import (
    get_mock_put,
    init_devices,
    mock_puts_blocked,
    set_mock_value,
)
from ophyd_async.testing import wait_for_pending_wakeups

from sxn_tools.devices.motors import SineBarMirror
from sxn_tools.devices.pgm import (
    SXN_PGM,
    AngleMapping,
    PgmEnergy,
    SineBarCalibration,
)

# Distinct motor and encoder mappings, so a mix-up changes the energy
GRATING = SineBarCalibration(
    motor=AngleMapping(scale=1e3, offset=-5.0),
    encoder=AngleMapping(scale=-1e3, offset=60.0),
    limits=(0.0, 100.0),
)
M2 = SineBarCalibration(
    motor=AngleMapping(scale=math.degrees(1), offset=0.5),
    encoder=AngleMapping(scale=1e6, offset=0.0),
    limits=(0.0, 10.0),
)

# Across the SXN operating range, 250 eV to 2500 eV
ENERGIES = [250.0, 300.0, 500.0, 750.0, 1000.0, 1500.0, 2000.0, 2500.0]


def test_sxn_design_point():
    # SRW model of the SXN beamline at 249.98 eV: grating grazing angle
    # 0.039029680598 rad, and the grating deflects the beam into the direction
    # (0, 0.09377164993871596, 0.9955937312316561), which M2 must match.
    alpha, theta = SXN_PGM.angles(249.98)
    assert round(alpha, 7) == 0.0390297
    assert theta == pytest.approx(
        math.atan2(0.09377164993871596, 0.9955937312316561) / 2, abs=1e-9
    )


@pytest.mark.parametrize("energy", ENERGIES)
def test_energy_round_trip(energy):
    angles = SXN_PGM.angles(energy)
    assert math.sin(angles.beta) / math.sin(angles.alpha) == pytest.approx(SXN_PGM.cff)
    assert SXN_PGM.energy(*angles) == pytest.approx(energy, rel=1e-12)


async def _pgm(m2_calibration: SineBarCalibration = M2):
    async with init_devices(mock=True):
        grating = SineBarMirror("XF:29ID1-OP:1{Mir:Grt")
        m2 = SineBarMirror("XF:29ID1-OP:1{Mir:2")
        energy = PgmEnergy(grating, m2, GRATING, m2_calibration)
    return grating, m2, energy


async def test_set_moves_grating_and_m2_together():
    grating, m2, energy = await _pgm()
    alpha, theta = SXN_PGM.angles(500.0)
    setpoints = (grating.rx_sinebar.user_setpoint, m2.rx_sinebar.user_setpoint)

    with mock_puts_blocked(*setpoints):
        status = energy.set(500.0)
        await wait_for_pending_wakeups()
        # Both axes are commanded before either move has finished
        assert not status.done
        get_mock_put(setpoints[0]).assert_called_once_with(
            pytest.approx(GRATING.motor.position(alpha))
        )
        get_mock_put(setpoints[1]).assert_called_once_with(
            pytest.approx(M2.motor.position(theta))
        )
    await status

    assert await energy.user_setpoint.get_value() == pytest.approx(500.0)


async def test_set_outside_limits_moves_nothing():
    grating, m2, energy = await _pgm(replace(M2, limits=(0.0, 1.0)))

    with pytest.raises(ValueError, match="outside the limits"):
        await energy.set(250.0)

    get_mock_put(grating.rx_sinebar.user_setpoint).assert_not_called()
    get_mock_put(m2.rx_sinebar.user_setpoint).assert_not_called()


@pytest.mark.parametrize("expected", [250.0, 1000.0, 2500.0])
async def test_energy_reads_from_encoders(expected):
    grating, m2, energy = await _pgm()
    alpha, theta = SXN_PGM.angles(expected)
    set_mock_value(grating.rx_enc.user_readback, GRATING.encoder.position(alpha))
    set_mock_value(m2.rx_enc.user_readback, M2.encoder.position(theta))

    reading, location = await asyncio.gather(energy.read(), energy.locate())
    assert reading["energy"]["value"] == pytest.approx(expected)
    assert location["readback"] == pytest.approx(expected)
