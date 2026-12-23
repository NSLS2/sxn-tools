# Collection profile

Start a session with `BS_PROFILE=collection pixi run start`. Use `RE` to run
plans, `connections.connected` to see which devices connected, and `c[uid]` to
read a run.

## Devices

Use the Python names directly at the collection prompt.

### Optics and slits

| Device | Python name |
| --- | --- |
| M1 mirror | `m1` |
| M2 sine-bar mirror | `m2` |
| Grating | `grating` |
| Branch 1 M3 mirror | `m3_1` |
| Branch 2 M3 mirror (fine pitch only) | `m3_2_ry_fine` |
| M1 four-blade slits | `m1_slits` |
| M2 four-blade slits | `m2_slits` |
| Branch 1 M3 slits | `m3_slits_1` |
| Branch 2 M3 slits | `m3_slits_2` |
| Branch 1 exit slit | `exit_slit_1` |
| Branch 2 exit slit | `exit_slit_2` |
| Branch 1 filter wheel | `filter_wheel_1` |
| Branch 2 filter wheel | `filter_wheel_2` |

### Diagnostics and detectors

| Device | Python name |
| --- | --- |
| Diagnostic 1 screens | `diag_1` |
| M1 diagnostic screens | `m1_diag` |
| M2 diagnostic screens | `m2_diag` |
| Branch 1 M3 screens and absorber | `m3_diag_1` |
| Branch 2 M3 screens and absorber | `m3_diag_2` |
| Branch 1 exit slit YAG screen | `exit_slit_diag_1_yag` |
| Branch 2 exit slit diagnostic screens | `exit_slit_diag_2` |
| PA rotation (Rz) | `pa_rz` |
| Rack A cameras 1–3 | `cam_a_1`, `cam_a_2`, `cam_a_3` |
| Rack B camera 8 | `cam_b_8` |
| Rack A electrometers 1–3 | `em_a_1`, `em_a_2`, `em_a_3` |
| Rack B electrometers 1–4 | `em_b_1`, `em_b_2`, `em_b_3`, `em_b_4` |
| Rack C electrometer 1 | `em_c_1` |

### Storage ring, shutters and I/O

| Device | Python name |
| --- | --- |
| Storage ring | `storage_ring` |
| Front-end PPS shutter | `fe_shutter` |
| L1-S1 PPS shutter | `l1_s1_shutter` |
| Branch 1 L1-S5 PPS shutter | `l1_s5_shutter` |
| Branch 2 L1-S3 PPS shutter | `l1_s3_shutter` |
| Branch 1 fast shutter | `fast_shutter_1` |
| Branch 2 fast shutter | `fast_shutter_2` |
| GPIO coupler A1 | `gpio_a_1` |
| GPIO coupler B1 | `gpio_b_1` |

### Gate valves (read-only status)

| Device | Python name |
| --- | --- |
| Shared diagnostic 1 gate valve | `gv_a_diag_1` |
| Shared M1 mirror gate valve | `gv_a_mir_1` |
| M1 diagnostic gate valve | `gv_diag_m1` |
| M2 mirror gate valve | `gv_mir_2` |
| M2 diagnostic gate valve | `gv_diag_m2` |
| Branch 1 M3 gate valve | `gv_mir_3_1` |
| Branch 1 PS1 gate valve | `gv_ps_1_1` |
| Branch 1 slit 1 gate valve | `gv_slt_1_1` |
| Branch 1 GC1 gate valve | `gv_gc_1_1` |
| Branch 1 PS2 gate valve | `gv_ps_2_1` |
| Branch 2 M3 gate valve | `gv_mir_3_2` |
| Branch 2 PS1 gate valve | `gv_ps_1_2` |
| Branch 2 PS2 gate valve | `gv_ps_2_2` |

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
