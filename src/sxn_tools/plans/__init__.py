"""Bluesky plans for sxn-tools."""

from bluesky.plans import grid_scan as _grid_scan

try:
    # Only the qs Pixi environment provides QueueServer.
    from bluesky_queueserver import (  # pyright: ignore[reportMissingImports]
        parameter_annotation_decorator,
    )
except ModuleNotFoundError as exc:
    if exc.name != "bluesky_queueserver":
        raise
    grid_scan = _grid_scan
else:
    # Bluesky compares the snaking axes with motor objects, not their names.
    grid_scan = parameter_annotation_decorator(
        {
            "parameters": {
                "snake_axes": {
                    "annotation": "typing.Union[list[__MOVABLE__], bool, None]",
                }
            }
        }
    )(_grid_scan)
