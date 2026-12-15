"""Utility functions for the sxn_tools package."""

from collections.abc import Awaitable, Mapping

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
        """Connect the device created as variable ``name``; record it if it connects."""

        async def connect() -> None:
            await coro
            self.connected.add(name)

        await print_connection_status(name, connect())

    def baseline(self, candidates: Mapping[str, Device]) -> list[Device]:
        """Return the candidates that connected and print the ones left out.

        Parameters
        ----------
        candidates : Mapping[str, Device]
            Devices to record in the baseline stream if they connected, keyed by the
            variable name each was created under in `init_devices`. The hook records
            connections by that name, not by ``Device.name``.

        Returns
        -------
        list[Device]
            The connected candidates, in their given order.
        """
        left_out = [name for name in candidates if name not in self.connected]
        if left_out:
            print(f"Left out of the baseline (not connected): {', '.join(left_out)}")
        return [d for name, d in candidates.items() if name in self.connected]
