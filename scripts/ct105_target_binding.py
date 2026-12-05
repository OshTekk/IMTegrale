"""Read-only rehearsal binding for already authenticated CT105/edge observations.

This module does not run commands, read live paths, authenticate peers, or grant
admission. The caller must attest fresh independent observations, effective config
inventory, stable identity, exclusive action authority, and timer behavior separately.
"""

from dataclasses import dataclass
import hashlib
import json
from pathlib import PurePosixPath
import re
from typing import Mapping

OLD = "39b9e2e710c3e89f565c98ef60581f2b521bce44"
VHOST = "1203fa79e312f6da3906430eec75d89fa90d59e1bef7e7544c27a5c135ea325f"
WEB = "botnote-web.service"
SOCKET = "botnote-web.socket"
SCHED = "botnote-scheduler.service"
SYNC = "botnote-sync-worker.service"
CAL = "botnote-job-worker@calendar.service"
OUT = "botnote-job-worker@outbox.service"
BACKUP = "botnote-backup.timer"
OPS = "botnote-operations-check.timer"
BKP_JOB = "botnote-backup.service"
OPS_JOB = "botnote-operations-check.service"
LEGACY = "botnote-worker.service"
LEGACY_TIMER = "botnote-worker.timer"
RESTORE = (SYNC, CAL, OUT, SCHED, WEB)
TIMER_PAIRS = ((BACKUP, BKP_JOB), (OPS, OPS_JOB))
STOP = (BACKUP, OPS, WEB, SCHED, SYNC, CAL, OUT)
STATES = {
    **{name: "active" for name in (*RESTORE, BACKUP, OPS)},
    BKP_JOB: "failed",
    OPS_JOB: "failed",
    LEGACY: "inactive",
    LEGACY_TIMER: "inactive",
    SOCKET: "inactive",
}
PREFIXES = ("/etc/systemd/system/", "/usr/lib/systemd/system/", "/lib/systemd/system/", "/run/systemd/system/")
PROPS = frozenset({
    "Id", "LoadState", "ActiveState", "FragmentPath", "DropInPaths", "Requires", "Wants",
    "BindsTo", "Requisite", "Upholds", "Triggers", "TriggeredBy",
})


class BindingRefusal(ValueError):
    """Fixed diagnostic only; don't leak probe contents or paths."""


def need(ok, reason):
    if not ok:
        raise BindingRefusal(reason)


def sha(s):
    return type(s) is str and re.fullmatch(r"[a-f0-9]{64}", s) is not None


@dataclass(frozen=True)
class SystemUnit:
    load: str
    state: str
    fragments: tuple[str, ...]
    needs: tuple[str, ...]
    triggers: tuple[str, ...]


@dataclass(frozen=True)
class Source:
    target: str
    boot: str
    sha: str
    revision: str
    runtime: str
    code: str
    db: str
    units: Mapping[str, SystemUnit]
    dependencies: Mapping[str, str]


@dataclass(frozen=True)
class Edge:
    target: str
    boot: str
    site_bytes: str
    live_graph: str
    neighbor_bytes: str
    neighbor_ready: bool


@dataclass(frozen=True)
class Plan:
    source_identity: str
    edge_identity: str
    stop_order: tuple[str, ...]
    restore_order: tuple[str, ...]
    timer_trigger: tuple[tuple[str, str], ...]
    admission_authority: bool = False


def unit_name(value):
    return bool(re.fullmatch(r"[a-zA-Z0-9_:@.\\-]+\.(?:service|target|socket|timer|mount|slice|device|path|swap|scope|automount)", value))


def parse_show(unit, output, digest_path):
    """Parse exact properties. digest_path must hash authorised regular files safely."""
    need(unit in STATES and type(output) is str and len(output) <= 32768, "PROPERTIES")
    items = {}
    for line in output.splitlines():
        key, sep, value = line.partition("=")
        need(bool(sep) and key in PROPS and key not in items, "PROPERTIES")
        items[key] = value
    need(items.keys() == PROPS and items["Id"] == unit, "PROPERTIES")
    load, state = items["LoadState"], items["ActiveState"]
    need(load in {"loaded", "not-found"} and state in {"active", "inactive", "failed"}, "UNIT_TOPOLOGY")
    fragment = items["FragmentPath"]
    paths = ([fragment] if fragment else []) + items["DropInPaths"].split()
    if load=="loaded":
        need(bool(fragment), "FILE_SCOPE")
    else:
        need(not paths and state == "inactive", "UNIT_TOPOLOGY")
    need(len(paths) == len(set(paths)) and len(paths) < 30, "FILE_SCOPE")
    for path in paths:
        need(path.startswith(PREFIXES) and ".." not in PurePosixPath(path).parts
             and not any(c.isspace() or c=="\\" for c in path), "FILE_SCOPE")
    expected_activators = {BKP_JOB: (BACKUP,), OPS_JOB: (OPS,), LEGACY: (LEGACY_TIMER,)}
    activators = tuple(sorted(items["TriggeredBy"].split()))
    # Known optional reverse edges for these three jobs, which are never started here.
    need(not activators or activators == expected_activators.get(unit, ()), "UNAPPROVED_ACTIVATOR")
    needs = tuple(sorted({name for prop in ("Requires","Wants","BindsTo","Requisite","Upholds")
                          for name in items[prop].split()}))
    triggers = tuple(sorted(items["Triggers"].split()))
    need(all(unit_name(n) for n in (*needs,*triggers)), "UNIT_TOPOLOGY")
    fragments = tuple(digest_path(path) for path in paths)
    need(all(sha(d) for d in fragments), "UNIT_FINGERPRINT")
    return SystemUnit(load,state,fragments,needs,triggers)


def seal(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def bind(baseline, observed, front_baseline, front, *, front_target="front-fixture"):
    """Build a non-executable plan; an elapsed read-back cannot authorize mutations."""
    need(baseline == observed, "SOURCE_DRIFT")
    need(front_baseline == front, "FRONT_DRIFT")
    s = observed
    need(s.target == "CT105" and bool(s.boot) and s.sha == OLD and s.revision == "0029", "SOURCE_IDENTITY")
    need(all(sha(v) for v in (s.runtime,s.code,s.db)) and s.runtime != s.code, "SOURCE_IDENTITY")
    need(s.units.keys() == STATES.keys(), "SOURCE_INVENTORY")
    timer_targets = {**dict(TIMER_PAIRS), LEGACY_TIMER: LEGACY}
    for name,state in STATES.items():
        u=s.units[name]
        need(u.state == state, "UNIT_STATE")
        if name == SOCKET:
            need(u.load == "not-found" and not (u.fragments or u.needs or u.triggers), "UNIT_TOPOLOGY")
        else:
            need(u.load == "loaded", "UNIT_TOPOLOGY")
            need(0 < len(u.fragments) < 30 and all(sha(d) for d in u.fragments), "UNIT_FINGERPRINT")
        need(u.triggers == ((timer_targets[name],) if name in timer_targets else ()), "UNAPPROVED_TIMER_TRIGGER")
    restored = set()
    for name in RESTORE:
        for dep in s.units[name].needs:
            if dep in STATES:
                need(dep in restored, "UNPROVEN_DEPENDENCY")
            else:
                need(unit_name(dep) and not dep.startswith("botnote") and s.dependencies.get(dep) == "active",
                     "UNPROVEN_DEPENDENCY")
        restored.add(name)
    # Timer dependencies need the same check; their trigger is not a harmless dependency.
    for timer,_ in TIMER_PAIRS:
        for dep in s.units[timer].needs:
            need(dep in restored or (dep not in STATES and unit_name(dep) and not dep.startswith("botnote")
                and s.dependencies.get(dep) == "active"), "UNPROVEN_DEPENDENCY")
    need(front.target == front_target and bool(front.boot) and front.site_bytes == VHOST
         and sha(front.live_graph) and sha(front.neighbor_bytes) and front.neighbor_ready is True,
         "FRONT_UNPROVEN")
    scope = [[k,u.load,u.state,u.fragments,u.needs,u.triggers] for k,u in sorted(s.units.items())]
    return Plan(
        seal([s.target,s.boot,s.sha,s.revision,s.code,s.runtime,s.db,scope,sorted(s.dependencies.items())]),
        seal([front.target,front.boot,front.site_bytes,front.live_graph,front.neighbor_bytes]),
        STOP,RESTORE,TIMER_PAIRS,
    )
