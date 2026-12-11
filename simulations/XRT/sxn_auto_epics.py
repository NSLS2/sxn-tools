# -*- coding: utf-8 -*-
r"""
Created with xrtQook (xrt 2.0.0)

SXN low-energy beamline at 249.98 eV (xrt ray tracing).

Run ``python SXN_xrt.py`` in an xrt environment with Qt to open xrtQook.
The original SRW 4.2.1 wavefront script is unchanged.

The SRW M1/M2 height maps specify the deflection planes and grazing angles,
but do not steer and give no signed normals. This physical reconstruction
assumes M1 bends toward -horizontal and M2 toward -vertical in their incoming
frames, opposite M3 and the grating, respectively. No coating, figure-error
maps, or diffraction-efficiency losses are applied. The final optic is the
same ideal thin-lens approximation as SRW, not a model of opaque zones.
The plotted ray distributions do not reproduce SRW diffraction or coherence.
"""

__author__ = "Konstantin Klementiev", "Roman Chernikov"
__date__ = "2026-12-10"

import numpy as np
import sys
sys.path.append(r"C:\GitHub\xrt")
import xrt.backends.raycing.sources as rsources
import xrt.backends.raycing.screens as rscreens
import xrt.backends.raycing.detectors as rdetectors
import xrt.backends.raycing.materials as rmats
import xrt.backends.raycing.materials.elemental as rmatsel
import xrt.backends.raycing.materials.compounds as rmatsco
import xrt.backends.raycing.materials.crystals as rmatscr
import xrt.backends.raycing.oes as roes
import xrt.backends.raycing.apertures as rapts
import xrt.backends.raycing.figure_error as rfe
import xrt.backends.raycing.stages as rstages
import xrt.backends.raycing.run as rrun
import xrt.backends.raycing as raycing
import xrt.plotter as xrtplot
import xrt.runner as xrtrun

Ideal_grating = rmats.material.Material(
    elements=[],
    quantities=[],
    kind='grating',
    efficiency=[(1, 1.0)],
    name='Ideal_grating')

Ideal_zone_plate = rmats.material.Material(
    elements=[],
    quantities=[],
    kind='FZP',
    efficiency=[(1, 1.0)],
    name='Ideal_zone_plate')


def build_beamline():
    bl = raycing.BeamLine(
        alignE=249.98,
        name='SXN_FD_lowE',
        description=None)

    bl.EPU_50 = rsources.synchr.Undulator(
        bl=bl,
        name='EPU_50',
        center=[0.0, -1123.7, 0.0],
        nrays=300000,
        eE=3.0,
        eI=0.5,
        eEspread=0.00089,
        eSigmaX=37.395186856064775,
        eSigmaZ=3.059411708155671,
        eEpsilonX=0.7599999999999998,
        eEpsilonZ=0.008,
        betaX=1.8400000000000005,
        betaZ=1.17,
        xPrimeMax=0.12,
        zPrimeMax=0.12,
        eMin=210.0,
        eMax=260.0,
        K=3.4169295176099106,
        Ky=3.4169295176099106,
        B0y=0.7318889800000001,
        n=38,
        targetOpenCL=None)

    bl.Fixed_Mask = rapts.RectangularAperture(
        bl=bl,
        name='Fixed_Mask',
        center=[0.0, 20000.0, 0.0],
        blades={'left': -2.0, 'right': 2.0, 'bottom': -2.0, 'top': 2.0},
        x=[1.0, 0.0, 0.0],
        z=[0.0, 0.0, 1.0])

    bl.M1_Aperture = rapts.RectangularAperture(
        bl=bl,
        name='M1_Aperture',
        center=[0.0, 27500.0, 0.0],
        blades={'left': -2.945, 'right': 2.945, 'bottom': -2.945, 'top': 2.945},
        x=[1.0, 0.0, 0.0],
        z=[0.0, 0.0, 1.0])

    bl.M1 = roes.base.OE(
        bl=bl,
        name='M1',
        center=[0.0, 27500.0, 0.0],
        pitch=0.019634953999999816,
        roll=-1.5707963267948966,
        rotationSequence='RyRzRx',
        limPhysX=[-6.0, 6.0],
        limPhysY=[-149.99725694203417, 149.99725694203417],
        order=1)

    bl.M2 = roes.base.OE(
        bl=bl,
        name='M2',
        center=[-247.3368382127611, 33795.14292835857, 0.0],
        pitch=0.04695326699999991,
        roll=3.141592653589793,
        yaw=-0.039269908000000076,
        rotationSequence='RyRzRx',
        limPhysX=[-6.0, 6.0],
        limPhysY=[-199.99566800228305, 199.99566800228305],
        order=1)

    bl.VLS_Grating = roes.base.OE(
        bl=bl,
        name='VLS_Grating',
        center=[-255.1542057435482, 33994.10821911514, -18.75371533962222],
        pitch=-0.05487685403478024,
        yaw=0.039269908000000076,
        rotationSequence='RyRzRx',
        material=Ideal_grating,
        limPhysX=[-15.0, 15.0],
        limPhysY=[-100.0, 100.0],
        gratingDensity=['y', -1.0, 150.0, 0.0217025, 8.653333333333333e-07, 6e-11, 0.0],
        order=1)

    bl.M3 = roes.parametric.EllipticalMirrorParam(
        pAxis=[-0.039259815589140296, 0.9992290362426361, 3.0853182411784837e-06],
        p=37623.73,
        q=15000.0,
        bl=bl,
        name='M3',
        center=[-353.3037447163989, 36492.180809721736, -18.746002044019274],
        pitch=-0.019634954000186666,
        roll=1.5707964479239216,
        yaw=3.082939572518484e-06,
        rotationSequence='RyRzRx',
        limPhysX=[-7.5, 7.5],
        limPhysY=[-200.0, 200.0],
        isParametric=True,
        order=1)

    bl.Exit_Slit = rapts.RectangularAperture(
        bl=bl,
        name='Exit_Slit',
        center=[-353.30374471359806, 51492.180809650454, -18.699757950429536],
        blades={'left': -0.0184, 'right': 0.0184, 'bottom': -0.00875, 'top': 0.00875},
        x=[0.9999999999999926, 1.867263625874468e-13, -1.2112902518209216e-07],
        z=[1.211290251824427e-07, -3.0829395726347277e-06, 0.9999999999952403])

    bl.Zone_Plate_Aperture = rapts.RoundAperture(
        bl=bl,
        name='Zone_Plate_Aperture',
        center=[-353.30374471266447, 56492.18080962669, -18.68434325256629],
        x=[0.9999999999999926, 1.867263625874468e-13, -1.2112902518209216e-07],
        z=[1.211290251824427e-07, -3.0829395726347277e-06, 0.9999999999952403],
        r=0.16)

    bl.After_ZP_Watchpoint = rscreens.Screen(
        bl=bl,
        name='After_ZP_Watchpoint',
        center=[-353.30374471266384, 56495.40779962668, -18.684333303951117],
        x=[0.9999999999999926, 1.867263625874468e-13, -1.2112902518209216e-07],
        z=[1.211290251824427e-07, -3.0829395726347277e-06, 0.9999999999952403],
        limPhysX=[0.0, 0.0],
        limPhysY=[0.0, 0.0])

    return bl


def run_process(bl):
    EPU_50_global = bl.EPU_50.shine()

    Fixed_Mask_local = bl.Fixed_Mask.propagate(
        beam=EPU_50_global)

    M1_Aperture_local = bl.M1_Aperture.propagate(
        beam=EPU_50_global)

    M1_global, M1_local = bl.M1.reflect(
        beam=EPU_50_global)

    M2_global, M2_local = bl.M2.reflect(
        beam=M1_global)

    VLS_Grating_global, VLS_Grating_local = bl.VLS_Grating.reflect(
        beam=M2_global)

    M3_global, M3_local = bl.M3.reflect(
        beam=VLS_Grating_global)

    Exit_Slit_local = bl.Exit_Slit.propagate(
        beam=M3_global)

    Zone_Plate_Aperture_local = bl.Zone_Plate_Aperture.propagate(
        beam=M3_global)

    outDict = {
        'EPU_50_global': EPU_50_global,
        'Fixed_Mask_local': Fixed_Mask_local,
        'M1_global': M1_global,
        'M1_local': M1_local,
        'M2_global': M2_global,
        'M2_local': M2_local,
        'VLS_Grating_global': VLS_Grating_global,
        'VLS_Grating_local': VLS_Grating_local,
        'M3_global': M3_global,
        'M3_local': M3_local,
        'Exit_Slit_local': Exit_Slit_local,
        'Zone_Plate_Aperture_local': Zone_Plate_Aperture_local,
        'M1_Aperture_local': M1_Aperture_local}
    return outDict


rrun.run_process = run_process


def define_plots(bl):
    plots = []

    zp_mask = xrtplot.XYCPlot(
        beam='Zone_Plate_Aperture_local',
        rayFlag=[1],
        xaxis=xrtplot.XYCAxis(
            label='x'),
        yaxis=xrtplot.XYCAxis(
            label='z'),
        caxis=xrtplot.XYCAxis(
            label='energy',
            unit='eV'),
        title='plot01',
        name='zp_mask')
    plots.append(zp_mask)
    return plots


def main():
    SXN_FD_lowE = build_beamline()
    SXN_FD_lowE.glow(epicsPrefix="SXNVRT")
#    E0 = 0.5 * (SXN_FD_lowE.EPU_50.eMin +
#                SXN_FD_lowE.EPU_50.eMax)
#    SXN_FD_lowE.alignE = E0
#    plots = define_plots(SXN_FD_lowE)
#    xrtrun.run_ray_tracing(
#        plots=plots,
#        backend='raycing',
#        beamLine=SXN_FD_lowE)


if __name__ == '__main__':
    main()
