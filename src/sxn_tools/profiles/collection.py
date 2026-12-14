"""sxn-tools bluesky collection profile."""

import argparse
import os
from datetime import datetime
from pathlib import PurePosixPath

import numpy as np
from bluesky import plan_stubs as bps
from bluesky import plans as bp
from bluesky import preprocessors as bpp
from bluesky.callbacks.best_effort import BestEffortCallback
from bluesky.callbacks.buffer import BufferingWrapper
from bluesky.magics import BlueskyMagics
from bluesky.run_engine import RunEngine, autoawait_in_bluesky_event_loop
from bluesky.utils import ProgressBarManager, ts_msg_hook
from bluesky_tiled_plugins import TiledWriter
from IPython.core.getipython import get_ipython
from IPython.terminal.interactiveshell import TerminalInteractiveShell
from nslsii import configure_bluesky_json_logging, configure_bluesky_tracing
from nslsii.ophyd_async.devices import (
    BeckhoffGPIO,
    ContAcqQuadEM,
    NSLS2StorageRing,
    PPSShutter,
    Slits,
)
from nslsii.ophyd_async.providers import NSLS2PathProvider
from nslsii.suspenders import BeamCurrentSuspender
from nslsii.utils import (
    ProposalIDPrompt,
    open_redis_client,
    print_proposal_info,
    print_version_info,
)
from ophyd_async.core import init_devices
from ophyd_async.epics.adcore import ADWriterFactory, ContAcqDetector
from ophyd_async.epics.advimba import VimbaDriverIO
from ophyd_async.epics.motor import Motor
from redis_json_dict.redis_json_dict import RedisJSONDict
from tiled.client import from_uri, simple

import sxn_tools
from sxn_tools.devices.motors import (
    DiagnosticScreen,
    ExitSlit,
    FivePointMirror,
    M3Diagnostic,
    SineBarMirror,
)
from sxn_tools.devices.vacuum import GateValveStatus
from sxn_tools.utils import ConnectionRecorder

# isort: split
# Plans offered by the queue server, which discovers plans only among objects bound
# by name in this namespace (the `bp`/`bps` modules are not searched). Add the plans
# the queue should offer to this block.
from bluesky.plan_stubs import mv, mvr
from bluesky.plans import count, list_scan, rel_scan, scan

from sxn_tools.plans import grid_scan

from sxn_tools.plans.commissioning import (
    align,
    knife_edge_scan,
    mirror_pitch_scan,
    snapshot,
)

# Have ophyd-async keep detector state constant when not explicitly overridden
os.environ["OPHYD_ASYNC_PRESERVE_DETECTOR_STATE"] = "YES"

# Attempt to extract beamline acronym from environment variables.
TLA = os.environ.get("ENDSTATION_ACRONYM") or os.environ.get("BEAMLINE_ACRONYM")
if not TLA:
    raise RuntimeError(
        "TLA could not be determined from ENDSTATION_ACRONYM or"
        " BEAMLINE_ACRONYM environment variables.",
    )
else:
    TLA = TLA.upper()

# Mechanism for passing arguments to the profile.
_parser = argparse.ArgumentParser("Collection profile for sxn-tools.")
_parser.add_argument(
    "--mock",
    action="store_true",
    help="Run the profile in mock mode with simulated devices and metadata.",
)
_parser.add_argument(
    "--local-tiled",
    action="store_true",
    help="Use a temporary local Tiled catalog while keeping devices and metadata live.",
)

_args, _ = _parser.parse_known_args()
_bs_mock = os.environ.get("BS_MOCK", "0")
if _bs_mock not in ("0", "1"):
    raise RuntimeError(f"BS_MOCK must be 0 or 1, not {_bs_mock!r}.")
MOCK = _args.mock or _bs_mock == "1"
LOCAL_TILED = MOCK or _args.local_tiled

# Where TiledWriter backs up documents it could not write to Tiled.
if LOCAL_TILED:
    TILED_BACKUP_ROOT = "/tmp/bluesky-docs"
else:
    TILED_BACKUP_ROOT = f"/nsls2/data/{TLA.lower()}/shared/config/bluesky/tiled_backup"

print_version_info(additional_packages=["sxn_tools"])

# Construct a RunEngine with either an in-process metadata dict,
# or a redis-backed metadata store.
# The Redis host comes from $REDIS_HOST, or nslsii derives it from the hostname.
if not MOCK:
    RE = RunEngine(RedisJSONDict(open_redis_client(redis_ssl=True), ""))  # type: ignore
else:
    RE = RunEngine(
        {
            "data_session": "pass-123456",
            "cycle": (
                f"{datetime.today().year}-{(datetime.today().month - 1) // 4 + 1}"
            ),
            "proposal": {
                "title": "Mock proposal",
                "type": "commissioning",
                "pi_name": os.getenv("USER", "Unknown"),
            },
        }
    )

# Display active proposal information in the console.
print_proposal_info(RE.md)

# Add tools package version alongside bluesky/ophyd/ophyd-async etc.
RE.md["versions"]["sxn_tools"] = sxn_tools.__version__

# Beamline and facility metadata
RE.md["facility"] = "NSLS-II"
RE.md["beamline_id"] = "29-ID-1"
RE.md["group"] = "SXN"

# Get the IPython shell and set up the custom prompt to show the current proposal ID.
ipython = get_ipython()
if ipython is not None and isinstance(ipython, TerminalInteractiveShell):
    ipython.prompts = ProposalIDPrompt(RE, ipython)

    # Enable bluesky magics
    BlueskyMagics.RE = RE
    ipython.register_magics(BlueskyMagics)
    autoawait_in_bluesky_event_loop()

    # Enable interactive mode for matplotlib
    import matplotlib.pyplot as plt

    plt.ion()

    # Make tracebacks minimal by default to reduce clutter.
    # Use %tb verbose to view full traceback.
    ipython.run_line_magic("xmode", "minimal")

# Write log records of bluesky, ophyd, ophyd-async, nslsii, this package, and IPython,
# plus a summary of every document RE emits, as JSON lines for log collectors such as
# Grafana Alloy/Loki. Files go to $BLUESKY_JSON_LOG_DIR (default /var/log/bluesky).
if MOCK or not os.access(
    os.environ.get("BLUESKY_JSON_LOG_DIR", "/var/log/bluesky"), os.W_OK
):
    os.environ["BLUESKY_JSON_LOG_DIR"] = "/tmp/bluesky-logs"
    os.makedirs(os.environ["BLUESKY_JSON_LOG_DIR"], exist_ok=True)
configure_bluesky_json_logging(
    ipython=ipython,
    RE=RE,
    extra_loggers=["sxn_tools"],
)

# Export OpenTelemetry spans of RunEngine runs, messages and ophyd Status objects.
# Configured by the standard OTEL_* environment variables, e.g.
# OTEL_EXPORTER_OTLP_ENDPOINT. In mock mode there is usually no collector, so
# tracing is off unless OTEL_SDK_DISABLED is set.
if MOCK:
    os.environ.setdefault("OTEL_SDK_DISABLED", "true")
configure_bluesky_tracing()

# Set up the Tiled clients for data acquisition and reading based on the environment.
if not LOCAL_TILED:
    # Typically $TLA/raw. Replace with beamline-specific catalog.
    daq_tiled_catalog = f"{TLA.lower()}/raw"

    tiled_writing_client = from_uri(
        "https://tiled.nsls2.bnl.gov",
        api_key=os.environ.get(f"TILED_BLUESKY_WRITING_API_KEY_{TLA}", ""),
    )[daq_tiled_catalog]

    # Use acquisition qos to prioritize this client's requests for data acquisition
    tiled_writing_client.context.http_client.headers["tiled-qos"] = "acquisition"

    if ipython is not None and isinstance(ipython, TerminalInteractiveShell):
        tiled_reading_client = c = from_uri("https://tiled.nsls2.bnl.gov")[
            daq_tiled_catalog
        ]
else:
    # Live cameras write under the proposals directory; allow Tiled to read it.
    tiled_writing_client = tiled_reading_client = c = simple(
        readable_storage=None if MOCK else f"/nsls2/data/{TLA.lower()}/proposals"
    )


# Subscribe the tiled writer to the RunEngine, buffered so slow writes don't block it
tiled_writer = TiledWriter(tiled_writing_client, backup_directory=TILED_BACKUP_ROOT)
RE.subscribe(BufferingWrapper(tiled_writer))

# Set up our default path provider
path_provider = NSLS2PathProvider(
    RE.md, base_data_dir=None if not MOCK else PurePosixPath("/tmp")
)

print("\nInitializing devices...\n")

# Initialize all async devices within this context manager, recording which connected
connections = ConnectionRecorder()
with init_devices(mock=MOCK, timeout=10.0, on_connect_hook=connections):
    # Storage ring device that provides ops mode and beam current information
    storage_ring = NSLS2StorageRing()

    # PPS shutters on the SXN (29-ID-1) branch, served by the shared 29-ID EPS IOC
    fe_shutter = PPSShutter("XF:29IDA-PPS{Sh:FE}")
    l1_s1_shutter = PPSShutter("XF:29ID1-PPS{L1-S1}")
    l1_s3_shutter = PPSShutter("XF:29ID1-PPS:2{L1-S3}")
    l1_s5_shutter = PPSShutter("XF:29ID1-PPS:1{L1-S5}")

    # Four-blade slits on MDrive steppers; :1 and :2 are the two SXN branches
    m1_slits = Slits("XF:29ID1-OP{Slt:M1-Ax:")
    m2_slits = Slits("XF:29ID1-OP{Slt:M2-Ax:")
    m3_slits_1 = Slits("XF:29ID1-OP:1{Slt:M3-Ax:")
    m3_slits_2 = Slits("XF:29ID1-OP:2{Slt:M3-Ax:")

    # Diagnostic screens on MDrive steppers
    diag_1 = DiagnosticScreen("XF:29ID1-OP{Diag:1")
    m1_diag = DiagnosticScreen("XF:29ID1-OP{Diag:M1")
    m2_diag = DiagnosticScreen("XF:29ID1-OP{Diag:M2")
    m3_diag_1 = M3Diagnostic("XF:29ID1-OP:1{Diag:")
    m3_diag_2 = M3Diagnostic("XF:29ID1-OP:2{Diag:")
    exit_slit_diag_2 = DiagnosticScreen("XF:29ID1-OP:2{Diag:Slt")

    # Single MDrive axes
    exit_slit_diag_1_yag = Motor("XF:29ID1-OP:1{Diag:Slt-Ax:YaG}Mtr")
    # Aliased "2-pa-rz" in the IOC, but its PV is on the OP:1 system
    pa_rz = Motor("XF:29ID1-OP:1{PA:1-Ax:Rz}Mtr")

    # ADVimba cameras
    cam_a_1 = ContAcqDetector[VimbaDriverIO](
        "XF:29ID1-BI{RG:A-Cam:1}",
        ADWriterFactory.hdf(path_provider),
        driver_cls=VimbaDriverIO,
    )
    cam_a_2 = ContAcqDetector[VimbaDriverIO](
        "XF:29ID1-BI{RG:A-Cam:2}",
        ADWriterFactory.hdf(path_provider),
        driver_cls=VimbaDriverIO,
    )
    cam_a_3 = ContAcqDetector[VimbaDriverIO](
        "XF:29ID1-BI{RG:A-Cam:3}",
        ADWriterFactory.hdf(path_provider),
        driver_cls=VimbaDriverIO,
    )
    cam_b_8 = ContAcqDetector[VimbaDriverIO](
        "XF:29ID1-BI{RG:B-Cam:8}",
        ADWriterFactory.hdf(path_provider),
        driver_cls=VimbaDriverIO,
    )

    # NSLS-II electrometers (nsls2em-ioc). Acquisition keeps running; each trigger
    # reads the channel means of one block gated by the IOC's CB1 circular buffer.
    # nsls2em-ioc publishes the all-channels block on NDArray address 14.
    em_a_1 = ContAcqQuadEM("XF:29ID1-BI{RG:A-EM:1}", all_channels_address=14)
    em_a_2 = ContAcqQuadEM("XF:29ID1-BI{RG:A-EM:2}", all_channels_address=14)
    em_a_3 = ContAcqQuadEM("XF:29ID1-BI{RG:A-EM:3}", all_channels_address=14)
    em_b_1 = ContAcqQuadEM("XF:29ID1-BI{RG:B-EM:1}", all_channels_address=14)
    em_b_2 = ContAcqQuadEM("XF:29ID1-BI{RG:B-EM:2}", all_channels_address=14)
    em_b_3 = ContAcqQuadEM("XF:29ID1-BI{RG:B-EM:3}", all_channels_address=14)
    em_b_4 = ContAcqQuadEM("XF:29ID1-BI{RG:B-EM:4}", all_channels_address=14)
    em_c_1 = ContAcqQuadEM("XF:29ID1-BI{RG:C-EM:1}", all_channels_address=14)

    # Mirrors, grating and exit slits on the Power PMAC IOCs (rga1-ppmac2,
    # rga3-ppmac4, rga3-ppmac5, rgb5-ppmac3). The piezo fine-pitch axes (Ryf, Rxf) are
    # served by the a-nfak IOCs; branch 2 has only its M3 piezo so far.
    m1 = FivePointMirror("XF:29ID1-OP:1{Mir:1")
    m2 = SineBarMirror("XF:29ID1-OP:1{Mir:2")
    grating = SineBarMirror("XF:29ID1-OP:1{Mir:Grt")
    m3_1 = FivePointMirror("XF:29ID1-OP:1{Mir:3")
    m3_2_ry_fine = Motor("XF:29ID1-OP:2{Mir:3-Ax:Ryf}Mtr")
    exit_slit_1 = ExitSlit("XF:29ID1-OP:1{Slt:1")
    exit_slit_2 = ExitSlit("XF:29ID1-OP:2{Slt:1")

    # GPIO couplers (ioc_host_vars gpio-a-1 and gpio-b-1): mirror and grating
    # thermocouples (EL3318), digital inputs (EL1808) and digital outputs (EL2808)
    gpio_a_1 = BeckhoffGPIO(
        "XF:29ID1-ES",
        "GPIO:1",
        {**dict.fromkeys(range(1, 7), "EL3318"), 7: "EL1808", 8: "EL2808"},
    )
    gpio_b_1 = BeckhoffGPIO(
        "XF:29ID1-ES", "GPIO:2", {1: "EL3318", 2: "EL1808", 3: "EL1808", 4: "EL2808"}
    )

    # Fast shutters and filter wheels (degrees) on MDrive steppers, per branch
    fast_shutter_1 = Motor("XF:29ID1-OP:1{Sh:Fast-Ax:E}Mtr")
    fast_shutter_2 = Motor("XF:29ID1-OP:2{Sh:Fast-Ax:E}Mtr")
    filter_wheel_1 = Motor("XF:29ID1-OP:1{Fltr:1-Ax:Rz}Mtr")
    filter_wheel_2 = Motor("XF:29ID1-OP:2{Fltr:1-Ax:Rz}Mtr")

    # Gate valves (status only), served by the shared 29-ID EPS IOC, in beam order
    gv_a_diag_1 = GateValveStatus("XF:29IDA-VA{Diag:1-GV:1}")
    gv_a_mir_1 = GateValveStatus("XF:29IDA-VA{Mir:1-GV:1}")
    gv_diag_m1 = GateValveStatus("XF:29ID1-VA{Diag:M1-GV:1}")
    gv_mir_2 = GateValveStatus("XF:29ID1-VA{Mir:2-GV:1}")
    gv_diag_m2 = GateValveStatus("XF:29ID1-VA{Diag:M2-GV:1}")
    gv_mir_3_1 = GateValveStatus("XF:29ID1-VA:1{Mir:3-GV:1}")
    gv_ps_1_1 = GateValveStatus("XF:29ID1-VA:1{PS:1-GV:1}")
    gv_slt_1_1 = GateValveStatus("XF:29ID1-VA:1{Slt:1-GV:1}")
    gv_gc_1_1 = GateValveStatus("XF:29ID1-VA:1{GC:1-GV:1}")
    gv_ps_2_1 = GateValveStatus("XF:29ID1-VA:1{PS:2-GV:1}")
    gv_mir_3_2 = GateValveStatus("XF:29ID1-VA:2{Mir:3-GV:1}")
    gv_ps_1_2 = GateValveStatus("XF:29ID1-VA:2{PS:1-GV:1}")
    gv_ps_2_2 = GateValveStatus("XF:29ID1-VA:2{PS:2-GV:1}")

# Subscribe the best effort callback
bec = BestEffortCallback()
RE.subscribe(bec)

# Disable bec printout of baseline readings
# since it is kind of noisy
bec.disable_baseline()

# Confiugre the default terminal progress bar manager
RE.waiting_hook = ProgressBarManager()  # type: ignore

# Optionally enable ts_msg_hook for debugging
# RE.msg_hook = ts_msg_hook

# Add a suspender that will pause the RunEngine if the beam current drops below 100 mA.
# It subscribes to the storage ring, which needs a connection to subscribe.
if "storage_ring" in connections.connected:
    RE.install_suspender(BeamCurrentSuspender(storage_ring, 100.0))
else:
    print("Beam current suspender not installed (storage_ring not connected)")

# Record the selected connected beamline devices in
# the baseline stream at the start and end of each run. Devices that failed to
# connect are left out, so a down IOC does not fail every run. Keys are the variable
# names that `connections` records.
baseline_devices = {
    "storage_ring": storage_ring,
    "fe_shutter": fe_shutter,
    "l1_s1_shutter": l1_s1_shutter,
    "l1_s3_shutter": l1_s3_shutter,
    "l1_s5_shutter": l1_s5_shutter,
    "m1_slits": m1_slits,
    "m2_slits": m2_slits,
    "m3_slits_1": m3_slits_1,
    "m3_slits_2": m3_slits_2,
    "diag_1": diag_1,
    "m1_diag": m1_diag,
    "m2_diag": m2_diag,
    "m3_diag_1": m3_diag_1,
    "m3_diag_2": m3_diag_2,
    "exit_slit_diag_1_yag": exit_slit_diag_1_yag,
    "exit_slit_diag_2": exit_slit_diag_2,
    "pa_rz": pa_rz,
    "m1": m1,
    "m2": m2,
    "grating": grating,
    "m3_1": m3_1,
    "m3_2_ry_fine": m3_2_ry_fine,
    "exit_slit_1": exit_slit_1,
    "exit_slit_2": exit_slit_2,
    "gpio_a_1": gpio_a_1,
    "gpio_b_1": gpio_b_1,
    "filter_wheel_1": filter_wheel_1,
    "filter_wheel_2": filter_wheel_2,
    "gv_a_diag_1": gv_a_diag_1,
    "gv_a_mir_1": gv_a_mir_1,
    "gv_diag_m1": gv_diag_m1,
    "gv_mir_2": gv_mir_2,
    "gv_diag_m2": gv_diag_m2,
    "gv_mir_3_1": gv_mir_3_1,
    "gv_ps_1_1": gv_ps_1_1,
    "gv_slt_1_1": gv_slt_1_1,
    "gv_gc_1_1": gv_gc_1_1,
    "gv_ps_2_1": gv_ps_2_1,
    "gv_mir_3_2": gv_mir_3_2,
    "gv_ps_1_2": gv_ps_1_2,
    "gv_ps_2_2": gv_ps_2_2,
}
left_out = [name for name in baseline_devices if name not in connections.connected]
if left_out:
    print(f"Left out of the baseline (not connected): {', '.join(left_out)}")
sd = bpp.SupplementalData(
    baseline=[
        device
        for name, device in baseline_devices.items()
        if name in connections.connected
    ]
)
RE.preprocessors.append(sd)
