"""Acceptance workflow 03: a run's way to Tiled, Redis and the logs. Nothing moves.

Run in the collection profile started at the beamline::

    %run -i acceptance_tests/03-run-data-flow.py

Counts read-only detectors three times (``storage_ring`` unless the session defines
``acceptance_detectors``, a list of readable devices), then checks:

- Redis holds the run's scan ID, as another session would read it;
- Tiled has the run with its stop document, the proposal metadata in the start
  document, its baseline stream, and the same values the RunEngine emitted;
- the Tiled writer did not fall back to the backup directory;
- the run's documents reached this session's JSON log.

The run is written to the active proposal, marked ``purpose: acceptance test``.
"""
# pyright: reportUndefinedVariable=false

import os
import sys
from pathlib import Path

if (_here := str(Path(__file__).parent)) not in sys.path:
    sys.path.insert(0, _here)

from acceptance_helpers import (
    Checklist,
    acceptance_md,
    runs_can_proceed,
    wait_for_run,
)
from bluesky.plans import count
from nslsii.utils import open_redis_client
from redis_json_dict.redis_json_dict import RedisJSONDict

import sxn_tools


def workflow() -> None:
    """Run a count and follow its documents to every destination."""
    checks = Checklist("03 run data flow")
    if not runs_can_proceed(checks, RE):
        checks.finish()
        return
    detectors = globals().get("acceptance_detectors", [storage_ring])
    emitted = []
    token = RE.subscribe(lambda name, doc: emitted.append((name, doc)))
    try:
        ok, uids = checks.attempt(
            f"count of {', '.join(d.name for d in detectors)} completes",
            lambda: RE(count(detectors, num=3, delay=1.0, md=acceptance_md("03"))),
        )
    finally:
        RE.unsubscribe(token)
    if not ok or not uids:
        checks.finish()
        return
    (uid,) = uids
    start = next(doc for name, doc in emitted if name == "start")
    print(f"Run {uid}, scan ID {start['scan_id']}")

    checks.section("Redis")
    if MOCK:
        checks.skip("Redis holds the scan ID", "mock metadata is in memory")
    else:
        other = RedisJSONDict(open_redis_client(redis_ssl=True), "")
        checks.check(
            "A second Redis client reads the run's scan ID",
            other.get("scan_id") == start["scan_id"],
            f"Redis {other.get('scan_id')}, run {start['scan_id']}",
        )

    checks.section("Tiled")
    ok, run = checks.attempt(
        "Tiled has the run with its stop document", lambda: wait_for_run(c, uid)
    )
    if ok and run is not None:
        _check_run(checks, run, emitted)

    checks.section("Backup and logs")
    backup_file = Path(TILED_BACKUP_ROOT) / f"{uid.split('-')[0]}.jsonl"
    checks.check(
        "The Tiled writer did not fall back to a backup file",
        not backup_file.exists(),
        str(backup_file),
    )
    log_dir = Path(os.environ["BLUESKY_JSON_LOG_DIR"])
    logs = sorted(log_dir.glob(f"*-{os.getpid()}.documents.jsonl"))
    checks.check(
        "The JSON document log has the run",
        any(uid in log.read_text() for log in logs),
        ", ".join(str(log) for log in logs) or f"no document log in {log_dir}",
    )
    checks.finish()


def _check_run(checks: Checklist, run, emitted) -> None:
    start = run.metadata["start"]
    expected = {
        "beamline_id": "29-ID-1",
        "facility": "NSLS-II",
        "group": "SXN",
        "cycle": RE.md["cycle"],
        "data_session": RE.md["data_session"],
        "purpose": "acceptance test",
    }
    for key, value in expected.items():
        checks.check(
            f"Start document {key}", start.get(key) == value, str(start.get(key))
        )
    checks.check("Start document has the proposal", bool(start.get("proposal")))
    version = start.get("versions", {}).get("sxn_tools")
    checks.check(
        "Start document records the sxn_tools version",
        version == sxn_tools.__version__,
        str(version),
    )
    stop = run.metadata["stop"]
    checks.check(
        "Stop document reports success",
        stop.get("exit_status") == "success",
        str(stop.get("exit_status")),
    )
    checks.check("Run has a baseline stream", "baseline" in run, str(list(run)))

    names = {doc["uid"]: doc["name"] for name, doc in emitted if name == "descriptor"}
    sent = [
        doc["data"]
        for name, doc in emitted
        if name == "event" and names[doc["descriptor"]] == "primary"
    ]
    table = run["primary"].read()
    differing = [
        key for key in sent[0] if list(table[key].values) != [row[key] for row in sent]
    ]
    checks.check(
        f"Tiled returns the {len(sent)} emitted events unchanged",
        len(table["time"]) == len(sent) and not differing,
        f"differ: {', '.join(differing)}" if differing else ", ".join(sent[0]),
    )


workflow()
