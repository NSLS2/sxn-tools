#!/usr/bin/env python
"""
xrt (ray tracing) version of the SRW simulation
``simulations/SRW/SXN_FD_lowE_250eV_EPU_swapped_LH_noHeatBump-Intensity-Watchpoint-56.50322699-m.py``

Run with ``pixi run -e xrt python simulations/XRT/SXN_FD_lowE_250eV_EPU_swapped_LH_noHeatBump_xrt.py``.

Simulation notes (inherited from the SRW script):
    EPU 50 upstream, 250 eV, linear horizontal polarization,
    exit slit 36.8 H x 17.5 V um, no heat bump / figure errors on any optics.

Coordinate frames
-----------------
SRW works in the *natural* (beam) frame: z along the optical axis, x
horizontal, y vertical. The SRW script never rotates the axis at M1, M2 or M3
(only the grating re-orients it), so the real layout is rebuilt here.

xrt works in the *global* frame: x horizontal (right looking downstream),
y along the initial beam, z up. Lengths in mm, angles in rad, energies in eV.

    SRW z (downstream)  ->  xrt y      (SRW z=0 is the global origin)
    SRW y (up)          ->  xrt z
    SRW x               ->  xrt X_SIGN * x

SRW's (x, y, z) is right-handed, so looking downstream with y up, +x points
left: X_SIGN = -1.

Deflection directions (assumptions, see constants below):
    * Grating: up (SRW normal nvy>0, output axis outoptvy>0).
    * M2: down; its 2*theta equals the grating deflection alpha+beta, so the
      beam leaves the monochromator horizontally (fixed-exit PGM).
    * M3: towards SRW +x (SRW normal nvx>0).
    * M1: towards SRW -x, opposite to M3. NOT determined by the SRW script;
      flip M1_DEFLECTION_SRW_X if the real layout differs.
"""

import inspect

import numpy as np

# xrt 1.3.x (the newest conda-forge build on osx-arm64) uses aliases removed
# in numpy 1.24; xrt 2.x does not need this.
for _name, _type in (
    ("int", int),
    ("float", float),
    ("bool", bool),
    ("complex", complex),
    ("object", object),
):
    if _name not in np.__dict__:
        setattr(np, _name, _type)

import xrt.backends.raycing as raycing
import xrt.backends.raycing.apertures as rapertures
import xrt.backends.raycing.materials as rmaterials
import xrt.backends.raycing.oes as roes
from xrt.backends.raycing.physconsts import CH
import xrt.backends.raycing.screens as rscreens
import xrt.backends.raycing.sources as rsources
from xrt import runner as xrtrun
import xrt.backends.raycing.run as rrun

X_SIGN = -1  # xrt x = X_SIGN * SRW x

M1_DEFLECTION_SRW_X = -1  # sign of the M1 deflection along SRW x (assumed)
M3_DEFLECTION_SRW_X = +1  # from the SRW M3 normal vector (nvx > 0)
M2_DEFLECTION_UP = -1  # +1 up, -1 down (the grating deflects up)

# xrt diffraction order sign equivalent to SRW m=+1; must be verified by
# tracing (the diffracted beam has to leave horizontally).
GRATING_ORDER = -1

M = 1e3  # m -> mm

ENERGY = 249.98  # eV
ENERGY_HALF_BAND = 0.05  # eV

# Electron beam
E_BEAM = 3.0  # GeV
I_BEAM = 0.5  # A
E_SPREAD = 0.00089
EMIT_X = 7.6e-10 * 1e9  # nm rad
EMIT_Y = 8e-12 * 1e9  # nm rad
BETA_X = 1.84  # m
BETA_Y = 1.17  # m

# Undulator (vertical field -> linear horizontal polarization)
UND_PERIOD = 50.0  # mm
UND_LENGTH = 1.92  # m
UND_N = int(round(UND_LENGTH / (UND_PERIOD / M)))  # 38 (SRW: 38.4)
UND_BY = 0.73188898  # T
UND_K = 93.3729 * UND_BY * (UND_PERIOD / M)
UND_ZC = -1.1237  # m

# Positions along the beam [m]
S_FIXED_MASK = 20.0
S_AP_M1 = 27.5
S_M1 = 27.5
S_M2 = 33.8
S_GRATING = 34.0
S_M3 = 36.5
S_EXIT_SLIT = 51.5
S_AP_ZP = 56.5
S_LENS = 56.5
S_WATCHPOINT = 56.5 + 0.003226990000001706

# Optics
M1_THETA = 0.019634954  # grazing angle [rad]
M2_THETA = 0.046953267
GRATING_ALPHA = 0.039029680598161594  # grazing incidence angle [rad]
GRATING_OUT_AXIS = (0.09377164993871596, 0.9955937312316561)  # (y, z), SRW
M3_THETA = 0.019634954
M3_P = 37.62373 * M
M3_Q = 15.0 * M
GRATING_RHO0 = 150.0  # lines/mm
GRATING_VLS = (0.043405, 2.596e-06, 2.4e-10)  # lines/mm^2, /mm^3, /mm^4
LENS_F = 3.2256  # mm

# Sizes [mm]
FIXED_MASK_SIZE = (4.0, 4.0)
AP_M1_SIZE = (5.89, 5.89)
EXIT_SLIT_SIZE = (36.8e-3, 17.5e-3)
AP_ZP_DIAMETER = 0.32

M1_LENGTH, M1_WIDTH = 300.0, 12.0  # 5.89 mm = 300 mm * sin(theta)
M2_LENGTH, M2_WIDTH = 400.0, 12.0  # 18.774 mm = 400 mm * sin(theta)
GRATING_LENGTH, GRATING_WIDTH = 200.0, 30.0
M3_LENGTH, M3_WIDTH = 400.0, 15.0

NRAYS = 100000
X_PRIME_MAX = 0.1  # mrad, covers the 4x4 mm mask at 21.1 m
Z_PRIME_MAX = 0.1


def direction(heading, elevation):
    """Unit vector in the global frame; *heading* from +y towards +x,
    *elevation* from the horizontal plane towards +z."""
    return np.array(
        [
            np.sin(heading) * np.cos(elevation),
            np.cos(heading) * np.cos(elevation),
            np.sin(elevation),
        ]
    )


def screen_axes(heading, elevation):
    """Global x and z unit vectors of a plane normal to the beam."""
    d = direction(heading, elevation)
    x = np.array([np.cos(heading), -np.sin(heading), 0.0])
    return x, np.cross(x, d)


def build_layout():
    """Element centres (mm) and beam heading/elevation before and after each
    element, following the beam axis through the deflecting optics."""
    m1_dpsi = X_SIGN * M1_DEFLECTION_SRW_X * 2 * M1_THETA
    m3_dpsi = X_SIGN * M3_DEFLECTION_SRW_X * 2 * M3_THETA
    m2_dphi = M2_DEFLECTION_UP * 2 * M2_THETA
    gr_dphi = np.arctan2(*GRATING_OUT_AXIS)

    psi1 = m1_dpsi
    phi2 = m2_dphi
    phi3 = phi2 + gr_dphi
    psi4 = psi1 + m3_dpsi

    stages = [  # (name, s [m], heading/elevation of the beam leaving it)
        ("source", UND_ZC, 0.0, 0.0),
        ("fixed_mask", S_FIXED_MASK, 0.0, 0.0),
        ("ap_m1", S_AP_M1, 0.0, 0.0),
        ("m1", S_M1, psi1, 0.0),
        ("m2", S_M2, psi1, phi2),
        ("grating", S_GRATING, psi1, phi3),
        ("m3", S_M3, psi4, phi3),
        ("exit_slit", S_EXIT_SLIT, psi4, phi3),
        ("ap_zp", S_AP_ZP, psi4, phi3),
        ("lens", S_LENS, psi4, phi3),
        ("watchpoint", S_WATCHPOINT, psi4, phi3),
    ]

    layout = {}
    pos = np.array([0.0, UND_ZC * M, 0.0])
    s_prev, psi_prev, phi_prev = UND_ZC, 0.0, 0.0
    for name, s, psi_out, phi_out in stages:
        if name != "source":
            pos = pos + (s - s_prev) * M * direction(psi_prev, phi_prev)
        layout[name] = dict(
            center=pos.copy(),
            psi_in=psi_prev,
            phi_in=phi_prev,
            psi_out=psi_out,
            phi_out=phi_out,
        )
        s_prev, psi_prev, phi_prev = s, psi_out, phi_out
    return layout


def centre(layout, name):
    return [float(c) for c in layout[name]["center"]]


def element_axes(layout, name):
    x, z = screen_axes(layout[name]["psi_in"], layout[name]["phi_in"])
    return [float(c) for c in x], [float(c) for c in z]


class EmptyMaterial(rmaterials.EmptyMaterial):
    """Reflectivity-free material that also exposes *name* in its signature,
    which the xrt 2.x layout export (bl.explore) requires."""

    def __init__(self, kind="grating", name="", **kwargs):
        super().__init__(kind=kind, **kwargs)
        self.name = name


class IdealLens(roes.NormalFZP):
    """Ideal thin lens (SRW SRWLOptL) as an FZP without opaque zones: the
    local grating vector gives the deflection -r/f for the 1st order."""

    def rays_good_gn(self, x, y, z):
        if "z" in inspect.signature(roes.OE.rays_good).parameters:
            locState = roes.OE.rays_good(self, x, y, z)  # newer xrt
        else:  # xrt 1.3.x
            locState = roes.OE.rays_good(self, x, y)
        lambdaE = CH / self.E * 1e-7  # mm
        good = locState == 1
        gx = -x[good] / (self.f * lambdaE)
        gy = -y[good] / (self.f * lambdaE)
        return locState, (gx, gy, np.zeros_like(gx))


# xrtQook (bl.explore) resolves classes by "module.Class" strings, so the
# script-local classes are published in the xrt modules they extend.
for _cls, _mod in ((EmptyMaterial, rmaterials), (IdealLens, roes)):
    _cls.__module__ = _mod.__name__
    setattr(_mod, _cls.__name__, _cls)


def build_beamline(nrays=NRAYS, source="undulator"):
    layout = build_layout()
    bl = raycing.BeamLine()

    if source == "undulator":
        bl.source = rsources.Undulator(
            bl,
            "EPU50",
            center=centre(layout, "source"),
            nrays=nrays,
            eE=E_BEAM,
            eI=I_BEAM,
            eEspread=E_SPREAD,
            eEpsilonX=EMIT_X,
            eEpsilonZ=EMIT_Y,
            betaX=BETA_X,
            betaZ=BETA_Y,
            period=UND_PERIOD,
            n=UND_N,
            K=UND_K,
            eMin=ENERGY - ENERGY_HALF_BAND,
            eMax=ENERGY + ENERGY_HALF_BAND,
            xPrimeMax=X_PRIME_MAX,
            zPrimeMax=Z_PRIME_MAX,
            targetOpenCL="CPU",
        )
    else:  # geometric source, for checking the geometry only
        bl.source = rsources.GeometricSource(
            bl,
            "Geometric",
            center=centre(layout, "source"),
            nrays=nrays,
            distx="flat",
            dx=1e-3,
            distz="flat",
            dz=1e-3,
            distxprime="flat",
            dxprime=X_PRIME_MAX * 1e-3,
            distzprime="flat",
            dzprime=Z_PRIME_MAX * 1e-3,
            distE="lines",
            energies=(ENERGY,),
            polarization="horizontal",
        )

    def aperture(name, size):
        x, z = element_axes(layout, name)
        return rapertures.RectangularAperture(
            bl,
            name,
            centre(layout, name),
            x=x,
            z=z,
            kind=["left", "right", "bottom", "top"],
            opening=[-size[0] / 2, size[0] / 2, -size[1] / 2, size[1] / 2],
        )

    bl.fixedMask = aperture("fixed_mask", FIXED_MASK_SIZE)
    bl.apM1 = aperture("ap_m1", AP_M1_SIZE)

    # Horizontal deflection: surface normal towards the deflection side
    # (positionRoll = +-pi/2); incident heading is a yaw about global z.
    lay = layout["m1"]
    side = np.sign(lay["psi_out"] - lay["psi_in"])
    bl.m1 = roes.OE(
        bl,
        "m1",
        center=centre(layout, "m1"),
        pitch=M1_THETA,
        positionRoll=side * np.pi / 2,
        yaw=-lay["psi_in"],
        limPhysX=[-M1_WIDTH / 2, M1_WIDTH / 2],
        limPhysY=[-M1_LENGTH / 2, M1_LENGTH / 2],
    )

    # Vertical deflection down: mirror above the beam (positionRoll = pi)
    lay = layout["m2"]
    bl.m2 = roes.OE(
        bl,
        "m2",
        center=centre(layout, "m2"),
        pitch=M2_THETA,
        positionRoll=np.pi if lay["phi_out"] < lay["phi_in"] else 0,
        yaw=-lay["psi_in"],
        limPhysX=[-M2_WIDTH / 2, M2_WIDTH / 2],
        limPhysY=[-M2_LENGTH / 2, M2_LENGTH / 2],
    )

    # xrt pitch is the absolute surface tilt = incident elevation + grazing
    # angle. SRW density: sum(grDen_n * y^n); xrt: rho0*(P0 + 2 P1 y + ...).
    lay = layout["grating"]
    density = ["y", GRATING_RHO0, 1.0] + [
        c / GRATING_RHO0 / (n + 2) for n, c in enumerate(GRATING_VLS)
    ]
    bl.grating = roes.OE(
        bl,
        "grating",
        center=centre(layout, "grating"),
        pitch=lay["phi_in"] + GRATING_ALPHA,
        yaw=-lay["psi_in"],
        material=EmptyMaterial(kind="grating"),
        gratingDensity=density,
        order=GRATING_ORDER,
        limPhysX=[-GRATING_WIDTH / 2, GRATING_WIDTH / 2],
        limPhysY=[-GRATING_LENGTH / 2, GRATING_LENGTH / 2],
    )

    # M3 ellipsoid, foci given in the global frame
    lay = layout["m3"]
    c = np.array(centre(layout, "m3"))
    f1 = c - M3_P * direction(lay["psi_in"], lay["phi_in"])
    f2 = c + M3_Q * direction(lay["psi_out"], lay["phi_out"])
    side = np.sign(lay["psi_out"] - lay["psi_in"])
    bl.m3 = roes.EllipticalMirrorParam(
        bl,
        "m3",
        center=list(c),
        pitch=M3_THETA,
        positionRoll=side * np.pi / 2,
        yaw=-lay["psi_in"],
        f1=[float(v) for v in f1],
        f2=[float(v) for v in f2],
        limPhysX=[-M3_WIDTH / 2, M3_WIDTH / 2],
        limPhysY=[-M3_LENGTH / 2, M3_LENGTH / 2],
    )

    bl.exitSlit = aperture("exit_slit", EXIT_SLIT_SIZE)

    x, z = element_axes(layout, "ap_zp")
    bl.apZP = rapertures.RoundAperture(
        bl, "ap_zp", centre(layout, "ap_zp"), r=AP_ZP_DIAMETER / 2, x=x, z=z
    )

    # xrt's FZP lies in the local xy plane: pitch pi/2 faces it to the beam
    lay = layout["lens"]
    bl.lens = IdealLens(
        bl,
        "lens",
        center=centre(layout, "lens"),
        pitch=np.pi / 2,
        yaw=-lay["psi_in"],
        material=EmptyMaterial(kind="FZP"),
        f=LENS_F,
        E=ENERGY,
        N=1600,
        order=1,
    )

    x, z = element_axes(layout, "watchpoint")
    bl.screen = rscreens.Screen(
        bl, "watchpoint", centre(layout, "watchpoint"), x=x, z=z
    )
    return bl


def run_process(bl):
    beam = bl.source.shine()
    out = {"source": beam}
    out["fixed_mask"] = bl.fixedMask.propagate(beam)
    out["ap_m1"] = bl.apM1.propagate(beam)
    beam, out["m1"] = bl.m1.reflect(beam)
    beam, out["m2"] = bl.m2.reflect(beam)
    beam, out["grating"] = bl.grating.reflect(beam)
    beam, out["m3"] = bl.m3.reflect(beam)
    out["exit_slit"] = bl.exitSlit.propagate(beam)
    out["ap_zp"] = bl.apZP.propagate(beam)
    beam, out["lens"] = bl.lens.reflect(beam)
    out["watchpoint"] = bl.screen.expose(beam)
    return out

rrun.run_process = run_process

def main(
    repeats=10, extent_um=1.0, nbins=200, fname="SXN_FD_lowE_250eV_xrt_watchpoint.png"
):
    """Accumulates the watchpoint intensity over *repeats* source shots and
    saves the 2D distribution (xrt's own plotter is avoided as it needs an old
    matplotlib in xrt 1.3.x)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    bl = build_beamline()
    bl.explore()
    edges = np.linspace(-extent_um, extent_um, nbins + 1)
    hist = np.zeros((nbins, nbins))
    for _ in range(repeats):
        beam = run_process(bl)["watchpoint"]
        good = (beam.state == 1) | (beam.state == 2)
        # screen local x (horizontal) and z (vertical), mm -> um
        h, _, _ = np.histogram2d(
            beam.z[good] * 1e3,
            beam.x[good] * 1e3,
            bins=[edges, edges],
            weights=(beam.Jss + beam.Jpp)[good],
        )
        hist += h
    print("rays reaching the watchpoint in the last shot:", good.sum())

    fig, ax = plt.subplots()
    im = ax.imshow(hist, origin="lower", extent=[-extent_um, extent_um] * 2)
    ax.set_xlabel("x [\u00b5m]")
    ax.set_ylabel("z [\u00b5m]")
    ax.set_title("SXN watchpoint at 56.50322699 m, %.2f eV" % ENERGY)
    fig.colorbar(im, label="intensity (a.u.)")
    fig.savefig(fname, dpi=150)
    print("saved", fname)
    return hist


if __name__ == "__main__":
    main()
