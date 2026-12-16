"""Utility functions for the sxn_tools package."""

from collections.abc import Awaitable

from ophyd_async.core import print_connection_status


class ConnectionRecorder:
    """`init_devices` ``on_connect_hook`` that records which devices connected.

    Prints the same status line per device as `print_connection_status` and, like
    it, does not raise when a device fails to connect.

    Attributes
    ----------
    connected : set[str]
        Variable names of the devices that connected, as `init_devices` passes them
        to the hook; these can differ from ``Device.name``.
    """

    def __init__(self) -> None:
        self.connected: set[str] = set()

    async def __call__(self, name: str, coro: Awaitable[None]) -> None:
        """Connect the device created as variable ``name``; record it if it connects."""

        async def connect() -> None:
            await coro
            self.connected.add(name)

        await print_connection_status(name, connect())
