# Simulations

Beamline simulations live in `simulations/`.

## XRT: SXN full-field, low energy (250 eV)

`simulations/XRT/SXN_FD_lowE_250eV_EPU_swapped_LH_noHeatBump_xrt.py` is a
[xrt](https://xrt.readthedocs.io) ray-tracing version of the SRW simulation in
`simulations/SRW/`. It follows the beam from the EPU50 undulator through the fixed
mask, M1, M2, the VLS grating, M3 (elliptical), the exit slit and the zone-plate
aperture to the focus, modelled as an ideal lens.

SRW works in the natural (beam) frame, while xrt uses a global frame. The script maps
SRW `z, y, x` to xrt `y, z, -x`, and derives the position and orientation of every
element by following the beam deflections along the path lengths from the SRW drifts.

![Beam at the watchpoint 56.503 m from the source, 249.98 eV](images/SXN_FD_lowE_250eV_xrt_watchpoint.png)

Run it with the `xrt` pixi environment (`xrt` 2.x on linux-64, 1.3.x on osx-arm64):

```bash
pixi run -e xrt python simulations/XRT/SXN_FD_lowE_250eV_EPU_swapped_LH_noHeatBump_xrt.py
```

The M1 deflection direction and the ideal-lens treatment of the zone plate are
assumptions; see the comments in the script.
