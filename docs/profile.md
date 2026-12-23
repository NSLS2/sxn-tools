# Collection profile

Start a session with `BS_PROFILE=collection pixi run start`. Use `RE` to run
plans, `connections.connected` to see which devices connected, and `c[uid]` to
read a run.

## Startup modes

The default uses live hardware and writes to `sxn/raw`. `--mock`
simulates hardware; `--local-tiled` changes only the catalog and **keeps hardware live**.

## Acceptance checks

On the SXN workstation, set `BEAMLINE_ACRONYM=SXN` (or `ENDSTATION_ACRONYM=SXN`)
and use your normal Tiled reader credentials.

- `pixi run acceptance`: read one scalar sample from the newest eligible successful
  run in `sxn/raw`. No IOC access. Add `-s` to print the UID and field.
- `pixi run acceptance --hardware`: also acquire one dark frame from `cam_a_1`
  and read it back. Use only with the commissioning proposal active, the front-end
  shutter already closed, and exclusive use of the camera. This writes a run and a file.

Add `--collect-only` to preview either command without contacting the beamline.
