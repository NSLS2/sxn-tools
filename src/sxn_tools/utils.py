"""Utility functions for the sxn_tools package."""

from collections.abc import Awaitable, Iterable

from ophyd_async.core import Device, print_connection_status


class ConnectionRecorder:
    """`init_devices` ``on_connect_hook`` that records which devices connected.

    Prints the same status line per device as `print_connection_status` and, like
    it, does not raise when a device fails to connect.

    Attributes
    ----------
    connected : set[str]
        Variable names of the devices that connected.
    """

    def __init__(self) -> None:
        self.connected: set[str] = set()

    async def __call__(self, name: str, coro: Awaitable[None]) -> None:
        """Connect the device named ``name`` and record it if it connected."""

        async def connect() -> None:
            await coro
            self.connected.add(name)

        await print_connection_status(name, connect())

    def baseline(self, candidates: Iterable[Device]) -> list[Device]:
        """Return the candidates that connected and print the ones left out.

        Devices are matched by name, which `init_devices` sets to the variable name
        of a device created without one.

        Parameters
        ----------
        candidates : Iterable[Device]
            Devices to record in the baseline stream if they connected.

        Returns
        -------
        list[Device]
            The connected candidates, in their given order.
        """
        candidates = list(candidates)
        left_out = [d.name for d in candidates if d.name not in self.connected]
        if left_out:
            print(f"Left out of the baseline (not connected): {', '.join(left_out)}")
        return [d for d in candidates if d.name in self.connected]
