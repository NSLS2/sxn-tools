"""Read-only Ophyd-Async vacuum devices for the SXN (29-ID-1) beamline.

Gate valves are served by the shared 29-ID EPS IOC (``plc-va-gv.template``), with
records named ``<system>{<component>-GV:<n>}<signal>``, for example
``XF:29ID1-VA{Diag:M1-GV:1}Pos-Sts``. Actuating a valve needs vacuum-group approval, so
these devices only read.
"""

from ophyd_async.core import StandardReadable
from ophyd_async.core import StandardReadableFormat as Format
from ophyd_async.epics.core import epics_signal_r


class GateValveStatus(StandardReadable):
    """Position status of a gate valve, with no writable signal.

    The status (``Pos-Sts``) is read as the IOC's enum string, named after the device
    and hinted. It is not mapped to an enum or a bool because its strings are not yet
    confirmed on the IOC.

    Parameters
    ----------
    prefix : str
        Valve prefix, e.g. ``"XF:29ID1-VA{Diag:M1-GV:1}"``.
    name : str
        Name of the device.
    """

    def __init__(self, prefix: str, name: str = ""):
        with self.add_children_as_readables(Format.HINTED_SIGNAL):
            self.status = epics_signal_r(str, prefix + "Pos-Sts")
        super().__init__(name=name)

    def set_name(self, name: str, *, child_name_separator: str | None = None) -> None:
        """Name the status reading after the valve."""
        super().set_name(name, child_name_separator=child_name_separator)
        self.status.set_name(name)
