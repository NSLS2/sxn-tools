"""Read-only mirror and grating thermocouples on the SXN GPIO Beckhoff terminals.

The ``gpio-a-1`` (``GPIO:1``) and ``gpio-b-1`` (``GPIO:2``) elio IOCs serve each
channel of an EL3318 thermocouple terminal as an ``ai`` record in degrees C, named
``XF:29ID1-ES{<dev>_<pos>}T:Ch<chan>-I``, for example ``XF:29ID1-ES{GPIO:1_3}T:Ch5-I``
for channel 5 of the terminal at position 3 on the ``GPIO:1`` EK9000 coupler.
"""

from collections.abc import Mapping

from ophyd_async.core import SignalR, StandardReadable
from ophyd_async.epics.core import epics_signal_r

EL3318_TERMINALS: tuple[tuple[str, int], ...] = (
    *(("GPIO:1", pos) for pos in range(1, 7)),
    ("GPIO:2", 1),
)
"""``(DEV, POS)`` of every EL3318 terminal in the ``gpio-a-1`` and ``gpio-b-1`` IOCs."""

EL3318_CHANNELS = range(1, 9)
"""Channel numbers of an EL3318 terminal."""

SENSOR_NAMES: dict[str, str] = {}
"""Sensor name of each wired channel from the GPIO channel-to-sensor map, keyed by the
channel's neutral name, e.g. ``{"gpio1_pos3_ch5": "m2_upstream"}``. Channels not listed
keep their neutral name."""


class Thermocouples(StandardReadable):
    """Every EL3318 thermocouple channel as a read-only, unhinted reading.

    Each channel is an attribute named after its sensor in ``sensor_names``, or else
    after its position: ``gpio<n>_pos<pos>_ch<chan>`` for channel ``<chan>`` of the
    terminal at ``<pos>`` on ``GPIO:<n>``, e.g. ``gpio1_pos3_ch5``. ``channels`` maps
    the same names to the same signals, e.g. to add them all to
    ``SupplementalData.monitors``.

    Parameters
    ----------
    sensor_names : Mapping[str, str]
        Sensor name of each wired channel, keyed by neutral channel name.
    name : str
        Name of the device.
    """

    def __init__(self, sensor_names: Mapping[str, str] = SENSOR_NAMES, name: str = ""):
        self.channels: dict[str, SignalR[float]] = {}
        with self.add_children_as_readables():
            for dev, pos in EL3318_TERMINALS:
                for chan in EL3318_CHANNELS:
                    neutral = f"{dev.replace(':', '').lower()}_pos{pos}_ch{chan}"
                    attr = sensor_names.get(neutral, neutral)
                    pv = f"XF:29ID1-ES{{{dev}_{pos}}}T:Ch{chan}-I"
                    self.channels[attr] = epics_signal_r(float, pv)
                    setattr(self, attr, self.channels[attr])
        super().__init__(name=name)
